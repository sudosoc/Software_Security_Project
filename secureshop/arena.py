"""Security Arena: a red team / blue team walk-through of defence self-tests shown as an animation, plus a live view of the log.

Every scenario runs against a throwaway copy of the shop with its own temporary database,
using the real routes. Verdicts come from what the copy actually did, never from a script.
There is no target or payload input: the scenarios are fixed.
"""
import re
import tempfile
import threading
from pathlib import Path

from flask import Blueprint, Flask, abort, jsonify, render_template, request

from .auth import admin_required, current_user
from .db import get_db
from .security import session_stamp, throttle

bp = Blueprint("arena", __name__, url_prefix="/admin/arena")

# The checks a request passes through, in order, with the question each one asks.
GATES = [("CSRF token", "Did this form really come from our site?"),
         ("Rate limit", "Has this been tried too many times?"),
         ("Login and 2FA", "Is this really the account owner?"),
         ("Access control", "Is this user allowed to touch this?"),
         ("Input and rules", "Are these values valid for the business?"),
         ("Output encoding", "Could this text run as code in a browser?"),
         ("Browser rules", "What may the browser do with our pages?")]
CSRF, RATE, AUTH, ACCESS, RULES, OUTPUT, BROWSER = range(7)


class Sandbox:
    def __init__(self, folder):
        from . import create_app
        self.app = create_app({"DATABASE": str(Path(folder) / "arena.db"),
                               "SECRET_KEY": "arena-sandbox", "TRUSTED_HOSTS": None, "DEMO_DATA": False})
        self.steps = []
        self.last = "GET /"

    def sql(self, query, *args):
        with self.app.app_context():
            db = get_db()
            rows = db.execute(query, args).fetchall()
            db.commit()
            return rows

    def client(self, username=None):
        """A browser in the copy, optionally already signed in."""
        c = self.app.test_client()
        with c.session_transaction() as s:
            s["csrf_token"] = "arena"
            if username:
                with self.app.app_context():
                    user = get_db().execute("SELECT * FROM users WHERE username = ?",
                                            (username,)).fetchone()
                    s["user_id"], s["pwv"] = user["id"], session_stamp(user)
        return c

    def get(self, c, path, **kw):
        self.last = f"GET {path}"
        return c.get(path, **kw)

    def post(self, c, path, headers=None, **data):
        with c.session_transaction() as s:
            s["csrf_token"] = "arena"  # signing in renews the session
        data.setdefault("csrf_token", "arena")
        self.last = f"POST {path}"
        return c.post(path, data=data, headers=headers)

    def step(self, action, layer, held, detail, kind="blocked"):
        self.steps.append({"action": action, "request": self.last, "layer": layer,
                           "detail": detail, "outcome": kind if held else "breach"})


# ------------------------------------------------------------------ scenarios
def password_guessing(box):
    c = box.client()
    for n in range(1, 8):
        status = box.post(c, "/login", username="alice", password=f"wrong-{n}").status_code
        if n <= 5:
            box.step(f"Try password number {n} for alice", AUTH, status == 401,
                     f"Wrong password, attempt {n} of 5 (HTTP {status})")
        else:
            box.step(f"Try password number {n} for alice", RATE, status == 429,
                     f"Account and address locked for 15 minutes (HTTP {status})")


def code_guessing(box):
    c = box.client()
    box.post(c, "/login", username="alice", password="alice-pass-2026")
    box.step("Sign in with a password stolen elsewhere", AUTH, True,
             "Password is correct, but a second factor is still required", "allowed")
    for n in range(1, 7):
        reply = box.post(c, "/login2", **{"mfa-code": "x"})
        if n <= 5:
            box.step(f"Guess the 6-digit code, try {n}", AUTH, reply.status_code == 401,
                     f"Wrong code, try {n} of 5")
        else:
            gone = not box.sql("SELECT 1 FROM mfa_codes")
            box.step("Guess the code once more", RATE, reply.status_code == 302 and gone,
                     "Code destroyed. The whole sign-in starts again")


def weak_password(box):
    c = box.client()
    status = box.post(c, "/register", username="newuser", email="new@example.com",
                      password="password123").status_code
    box.step("Register with a very common password", RULES,
             status == 400 and not box.sql("SELECT 1 FROM users WHERE username = 'newuser'"),
             f"Password is on the common list, account not created (HTTP {status})")


def forged_cookie(box):
    other = Flask("outsider")
    other.secret_key = "a-guessed-key"
    value = other.session_interface.get_signing_serializer(other).dumps(
        {"user_id": 1, "pwv": "0"})
    c = box.app.test_client()
    c.set_cookie(box.app.config["SESSION_COOKIE_NAME"], value)
    status = box.get(c, "/admin/").status_code
    box.step("Send a home-made cookie that says: I am the admin", AUTH, status == 302,
             f"Signature does not match the server key, cookie ignored (HTTP {status})")


def old_cookie(box):
    c = box.client("alice")
    name = box.app.config["SESSION_COOKIE_NAME"]
    copy = c.get_cookie(name).value
    status = box.get(c, "/account").status_code
    box.step("Use a copied cookie while the owner is signed in", ACCESS, status == 200,
             "The session is still active, so it works", "allowed")
    box.post(c, "/logout")
    thief = box.app.test_client()
    thief.set_cookie(name, copy)
    status = box.get(thief, "/account").status_code
    box.step("Use the same cookie after the owner logged out", ACCESS, status == 302,
             f"Logout ended every copy of that session (HTTP {status})")


def disabled_account(box):
    box.sql("INSERT INTO access_rules (user_id, disabled) VALUES (2, 1)")
    c = box.client()
    box.post(c, "/login", username="alice", password="alice-pass-2026")
    box.step("A former member signs in with the old password", AUTH, True,
             "Password is still correct", "allowed")
    code = box.sql("SELECT code FROM mfa_codes")[0]["code"]
    box.post(c, "/login2", **{"mfa-code": code})
    with c.session_transaction() as s:
        out = "user_id" not in s
    box.step("Enter the emailed code", ACCESS, out,
             "An administrator disabled this account, no session is created")


def forged_request(box):
    c = box.client("alice")
    box.last = "POST /account"
    status = c.post("/account", data={"address": "changed by another site"}).status_code
    unchanged = not box.sql("SELECT 1 FROM users WHERE address = 'changed by another site'")
    box.step("Another website submits a form as alice", CSRF, status == 400 and unchanged,
             f"No valid token (HTTP {status}), her address is unchanged")


def clickjacking(box):
    reply = box.get(box.client(), "/login")
    held = (reply.headers.get("X-Frame-Options") == "DENY"
            and "frame-ancestors 'none'" in reply.headers.get("Content-Security-Policy", ""))
    box.step("Load our login page inside a hidden frame on another site", BROWSER, held,
             "Headers tell the browser to refuse to show the page in a frame")


def open_redirect(box):
    c = box.client()
    reply = box.post(c, "/newsletter", headers={"Referer": "http://evil.example/fake-login"},
                     email="visitor@example.com")
    where = reply.headers.get("Location", "")
    box.step("Submit a form so the shop sends the visitor to another site", RULES,
             where.startswith("/") and "evil.example" not in where,
             f"Redirect stays on this site ({where})", "neutralised")


def sql_injection(box):
    c = box.client()
    trick = "' OR '1'='1"
    html = box.get(c, "/", query_string={"q": trick}).get_data(as_text=True)
    box.step("Type database syntax into the search box", RULES, "Lightweight l33t" not in html,
             "Treated as ordinary search words, nothing extra is returned", "neutralised")
    status = box.post(c, "/login", username=trick, password=trick).status_code
    box.step("Type the same syntax into the login form", AUTH, status == 401,
             f"No such user, sign-in refused (HTTP {status})")


def stored_script(box):
    box.sql("INSERT INTO orders (user_id, total, status) VALUES (2, 1, 'paid')")
    box.sql("INSERT INTO order_items (order_id, product_id, name, qty, unit_price) "
            "VALUES (1, 1, 'x', 1, 1)")
    c = box.client("alice")
    box.post(c, "/product/1/review", rating="5", comment="<script>alert(1)</script>")
    box.step("Post a review that contains a script tag", RULES, True,
             "The review is stored as text", "allowed")
    html = box.get(c, "/product/1").get_data(as_text=True)
    safe = "<script>alert(1)" not in html and "&lt;script&gt;" in html
    box.step("Another visitor opens the product page", OUTPUT, safe,
             "The tag is shown as plain text, and inline scripts are forbidden", "neutralised")


def other_order(box):
    box.sql("INSERT INTO orders (user_id, total, status) VALUES (3, 1, 'paid')")
    status = box.get(box.client("alice"), "/orders/1").status_code
    box.step("Change the order number in the address bar", ACCESS, status == 404,
             f"The order belongs to carlos, alice gets nothing (HTTP {status})")


def other_ticket(box):
    box.sql("INSERT INTO tickets (user_id, subject) VALUES (3, 'private')")
    status = box.get(box.client("alice"), "/support/1").status_code
    box.step("Open another customer's support ticket", ACCESS, status == 404,
             f"Only the owner or an admin may read it (HTTP {status})")


def admin_panel(box):
    c = box.client("alice")
    status = box.get(c, "/admin/").status_code
    box.step("A customer types /admin in the address bar", ACCESS, status == 403,
             f"Administrators only (HTTP {status})")
    status = box.post(c, "/admin/users/2/role", role="admin").status_code
    role = box.sql("SELECT role FROM users WHERE id = 2")[0]["role"]
    box.step("The customer sends the role change request directly", ACCESS,
             status == 403 and role == "user", f"Refused, still a customer (HTTP {status})")


def role_at_register(box):
    box.post(box.client(), "/register", username="mallory", email="m@example.com",
             password="long-pass-123", role="admin")
    rows = box.sql("SELECT role FROM users WHERE username = 'mallory'")
    box.step("Add role=admin to the registration form", RULES,
             bool(rows) and rows[0]["role"] == "user",
             "The extra field is ignored, the account is a normal user", "neutralised")


def mailbox_snooping(box):
    box.sql("INSERT INTO emails (to_addr, subject, body) "
            "VALUES ('alice@example.com', 'Code', 'PRIVATE-MARKER')")
    html = box.get(box.client(), "/outbox", query_string={"to": "alice@example.com"})
    box.step("Ask the mailbox for alice's address", ACCESS,
             "PRIVATE-MARKER" not in html.get_data(as_text=True),
             "This browser does not own that address, nothing is shown")


def price_tampering(box):
    c = box.client("alice")
    box.post(c, "/cart/add", productId="1", quantity="1", price="1", unit_price="1")
    real = box.sql("SELECT price FROM products WHERE id = 1")[0]["price"]
    got = box.sql("SELECT unit_price FROM cart_items")[0]["unit_price"]
    box.step("Add the jacket to the cart with a price of 1 cent", RULES, got == real,
             f"Price ignored, the cart uses the catalogue price ${real / 100:,.2f}", "neutralised")


def negative_quantity(box):
    c = box.client("alice")
    box.post(c, "/cart/add", productId="1", quantity="-5")
    box.step("Order minus five jackets", RULES, not box.sql("SELECT 1 FROM cart_items"),
             "Quantity must be 1 to 99, nothing added")


def coupon_stacking(box):
    clients = [box.client("alice") for _ in range(6)]
    box.last = "POST /cart/coupon (x6 at once)"
    threads = [threading.Thread(target=c.post, args=("/cart/coupon",),
                                kwargs={"data": {"code": "NEWCUST5", "csrf_token": "arena"}})
               for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    count = len(box.sql("SELECT 1 FROM cart_coupons"))
    for n in range(1, 7):
        box.step(f"Apply the coupon, parallel request {n}", RULES, count == 1,
                 f"The database holds the coupon {count} time(s)",
                 "allowed" if n == 1 else "blocked")


def double_spend(box):
    box.sql("UPDATE users SET credit = 2000 WHERE id = 2")
    box.post(box.client("alice"), "/cart/add", productId="2", quantity="1")
    clients = [box.client("alice") for _ in range(5)]
    box.last = "POST /checkout (x5 at once)"
    threads = [threading.Thread(target=c.post, args=("/checkout",),
                                kwargs={"data": {"csrf_token": "arena"}}) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    orders = len(box.sql("SELECT 1 FROM orders"))
    credit = box.sql("SELECT credit FROM users WHERE id = 2")[0]["credit"]
    held = orders == 1 and credit >= 0
    for n in range(1, 6):
        box.step(f"Pay with the same $20 credit, request {n}", RULES, held,
                 f"Orders created: {orders}. Credit left: ${credit / 100:.2f}",
                 "allowed" if n == 1 else "blocked")


def fake_review(box):
    status = box.post(box.client("alice"), "/product/1/review", rating="1",
                      comment="never bought it").status_code
    box.step("Review a product that was never bought", ACCESS,
             status == 403 and not box.sql("SELECT 1 FROM reviews"),
             f"Only buyers can review (HTTP {status})")


def scenario(func, name, group, severity, goal, what, unfixed, fixed, file, marker):
    return {"run": func, "name": name, "group": group, "severity": severity, "goal": goal,
            "what": what, "unfixed": unfixed, "fixed": fixed, "file": file, "marker": marker}


SCENARIOS = {
    "password": scenario(
        password_guessing, "Password guessing", "Sign-in", "High",
        "Get into alice's account by trying passwords.",
        "Brute force: a program tries password after password until one works.",
        ["Weak passwords fall in minutes", "The attacker shops with her credit",
         "Her name, address and orders leak"],
        ["Five tries, then a 15 minute lock", "Guessing a password this way takes years"],
        "auth.py", "attempt = reserve(key"),
    "code": scenario(
        code_guessing, "2FA code guessing", "Sign-in", "Critical",
        "The password is already stolen. Beat the second step.",
        "A 6-digit code has only a million values, so unlimited tries defeat it.",
        ["Two-step login becomes useless", "A stolen password is enough to take the account"],
        ["Five tries per code, then the code is destroyed", "The code also expires in 5 minutes"],
        "auth.py", "UPDATE mfa_codes SET attempts"),
    "weak": scenario(
        weak_password, "Common password", "Sign-in", "Medium",
        "Create accounts that will be easy to guess.",
        "People choose passwords that are on every attacker's list.",
        ["Accounts are guessed within the first few tries"],
        ["Common and short passwords are refused at registration"],
        "auth.py", "def valid_password"),
    "forge": scenario(
        forged_cookie, "Forged session cookie", "Sessions", "Critical",
        "Become admin without any password.",
        "The login state lives in a cookie. If the signing key is known, anyone can write one.",
        ["Full admin control: users, prices, coupons", "No login appears in any record"],
        ["The key is random and never stored in the code", "A wrong signature is ignored"],
        "config.py", "SECRET_KEY = os.environ"),
    "cookie": scenario(
        old_cookie, "Stolen old cookie", "Sessions", "High",
        "Keep using a session after its owner has left.",
        "A copied cookie stays useful unless the server can cancel it.",
        ["Logging out protects nobody", "The thief keeps access for as long as they like"],
        ["Logout and password change cancel every copy", "Idle sessions end after 30 minutes"],
        "security.py", "def session_stamp"),
    "disabled": scenario(
        disabled_account, "Disabled account", "Sessions", "High",
        "Return to an account that should be closed.",
        "Accounts of people who left are a quiet way back in.",
        ["Former members keep their access"],
        ["An administrator can disable it or limit its hours"],
        "auth.py", "reason = denial_reason(user"),
    "csrf": scenario(
        forged_request, "Forged request (CSRF)", "Browser", "High",
        "Make alice's own browser change her account.",
        "Browsers attach cookies automatically, even when another site sends the form.",
        ["Her delivery address is changed", "Orders are placed in her name"],
        ["Every form needs a secret token that other sites cannot read"],
        "security.py", "def check_csrf"),
    "frame": scenario(
        clickjacking, "Clickjacking", "Browser", "Medium",
        "Trick a visitor into clicking our buttons unknowingly.",
        "Our page is shown invisibly on top of a harmless looking one.",
        ["The victim clicks Buy or Delete without seeing it"],
        ["The browser refuses to put the shop in a frame"],
        "security.py", 'resp.headers["X-Frame-Options"]'),
    "redirect": scenario(
        open_redirect, "Open redirect", "Browser", "Medium",
        "Use our trusted address to send people to a fake site.",
        "A redirect that follows outside input can point anywhere.",
        ["Phishing links look like they come from the shop"],
        ["Redirects only lead to pages of this site"],
        "shop.py", "back = urlsplit"),
    "sqli": scenario(
        sql_injection, "SQL injection", "Injection", "Critical",
        "Make the database run the attacker's text.",
        "If input is glued into a query, it changes what the query does.",
        ["The whole database can be read or erased", "Login can be bypassed"],
        ["Queries use placeholders, so input stays data"],
        "shop.py", "if q:"),
    "script": scenario(
        stored_script, "Stored script (XSS)", "Injection", "High",
        "Run code in the browser of everyone who reads a review.",
        "Text from one user becomes part of the page another user loads.",
        ["Visitors are redirected or shown fake forms", "Actions happen in their name"],
        ["The page escapes all text", "The content security policy blocks inline scripts"],
        "security.py", "CSP = ("),
    "order": scenario(
        other_order, "Other people's orders (IDOR)", "Access", "High",
        "Read orders by counting through the numbers.",
        "The server trusts the ID in the address without asking who is asking.",
        ["Every customer's purchases are exposed"],
        ["The order must belong to the signed-in user"],
        "shop.py", "def load_order"),
    "ticket": scenario(
        other_ticket, "Private support tickets", "Access", "High",
        "Read what other customers told support.",
        "Same flaw as above, on messages that often hold personal details.",
        ["Private conversations leak"],
        ["Only the owner or an administrator may open a ticket"],
        "community.py", "def _ticket_or_404"),
    "admin": scenario(
        admin_panel, "Privilege escalation", "Access", "Critical",
        "A customer takes administrator powers.",
        "Hiding a link is not protection: the address can still be typed or sent.",
        ["The attacker controls the whole shop"],
        ["Every admin page checks the role on the server"],
        "auth.py", "def admin_required"),
    "role": scenario(
        role_at_register, "Extra form field", "Access", "Critical",
        "Be born an administrator.",
        "If the server saves every field it receives, the user chooses their own role.",
        ["Anyone can register as admin"],
        ["The role is set by the server, never read from the form"],
        "auth.py", "VALUES (?, ?, ?, 'user')"),
    "mail": scenario(
        mailbox_snooping, "Reading another mailbox", "Access", "Critical",
        "Collect alice's codes and links.",
        "Codes and confirmation links are keys to the account.",
        ["Two-step login and confirmation are bypassed"],
        ["A browser reads only the addresses it owns"],
        "auth.py", "def outbox"),
    "price": scenario(
        price_tampering, "Price tampering", "Business", "Critical",
        "Buy the $1,337 jacket for one cent.",
        "Anything sent by the browser can be changed by its user.",
        ["Goods leave the shop almost free"],
        ["The price is always read from the database"],
        "shop.py", "The price always comes from the catalogue"),
    "quantity": scenario(
        negative_quantity, "Negative quantity", "Business", "High",
        "Turn a purchase into a refund.",
        "A negative quantity makes a negative total.",
        ["Credit goes up instead of down"],
        ["Only 1 to 99 is accepted, checked again at checkout"],
        "shop.py", "def valid_qty"),
    "coupon": scenario(
        coupon_stacking, "Coupon stacking", "Business", "High",
        "Count one discount many times.",
        "Requests sent together can all pass a check before any of them saves.",
        ["The discount grows with every request"],
        ["The database itself refuses a second copy"],
        "extras.sql", "DELETE FROM cart_coupons"),
    "spend": scenario(
        double_spend, "Double spending", "Business", "Critical",
        "Pay for five orders with the money for one.",
        "A race: each request sees the credit before the others take it.",
        ["Credit goes negative, goods are lost"],
        ["One locked transaction: check and pay happen together"],
        "shop.py", "BEGIN IMMEDIATE"),
    "review": scenario(
        fake_review, "Fake reviews", "Business", "Low",
        "Damage a product rating without buying it.",
        "Anyone with an account could flood products with ratings.",
        ["Ratings stop meaning anything"],
        ["Only buyers can review, once per product"],
        "community.py", "if not has_bought(uid"),
}


OWASP = {"A01": "Broken Access Control", "A04": "Cryptographic Failures", "A05": "Injection",
         "A06": "Insecure Design", "A07": "Authentication Failures",
         "A08": "Software or Data Integrity Failures"}
# Second tag: the MITRE ATT&CK technique where one fits, otherwise the CWE weakness.
TAGS = {
    "password": ("A07", "ATT&CK T1110.001", "Password Guessing"),
    "code": ("A07", "ATT&CK T1110", "Brute Force"),
    "weak": ("A07", "CWE-521", "Weak Password Requirements"),
    "forge": ("A04", "ATT&CK T1606.001", "Forge Web Credentials: Web Cookies"),
    "cookie": ("A07", "ATT&CK T1550.004", "Use of a Web Session Cookie"),
    "disabled": ("A07", "ATT&CK T1078", "Valid Accounts"),
    "csrf": ("A01", "CWE-352", "Cross-Site Request Forgery"),
    "frame": ("A06", "CWE-1021", "Restriction of Rendered Frames"),
    "redirect": ("A01", "CWE-601", "Open Redirect"),
    "sqli": ("A05", "ATT&CK T1190", "Exploit Public-Facing Application"),
    "script": ("A05", "CWE-79", "Cross-site Scripting"),
    "order": ("A01", "CWE-639", "Authorization Bypass Through User-Controlled Key"),
    "ticket": ("A01", "CWE-639", "Authorization Bypass Through User-Controlled Key"),
    "admin": ("A01", "CWE-862", "Missing Authorization"),
    "role": ("A08", "CWE-915", "Mass Assignment"),
    "mail": ("A01", "CWE-862", "Missing Authorization"),
    "price": ("A06", "CWE-472", "External Control of Assumed-Immutable Parameter"),
    "quantity": ("A06", "CWE-1284", "Improper Validation of Quantity"),
    "coupon": ("A06", "CWE-362", "Race Condition"),
    "spend": ("A06", "CWE-362", "Race Condition"),
    "review": ("A01", "CWE-862", "Missing Authorization"),
}


def tags_for(key):
    code, ref, ref_name = TAGS[key]
    return [f"OWASP {code}:2025 {OWASP[code]}", f"{ref} {ref_name}"]


def excerpt(filename, marker, lines=7):
    """The real source lines of a defence, so the page never drifts from the code."""
    source = (Path(__file__).parent / filename).read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(source):
        if marker in line:
            chunk = source[i:i + lines]
            indent = min(len(x) - len(x.lstrip()) for x in chunk if x.strip())
            return "\n".join(x[indent:] for x in chunk)
    return ""


# Security log events shown in live mode: kind -> (layer, outcome)
LIVE = {
    "login_ok": (AUTH, "allowed"), "login_failed": (AUTH, "blocked"),
    "second_factor_failed": (AUTH, "blocked"), "rate_limited": (RATE, "blocked"),
    "csrf_blocked": (CSRF, "blocked"), "access_denied": (ACCESS, "blocked"),
    "access_blocked": (ACCESS, "blocked"), "location_warning": (AUTH, "neutralised"),
    "typing_warning": (AUTH, "neutralised"),
}


@bp.route("/")
@admin_required
def page():
    last = get_db().execute("SELECT COALESCE(MAX(id), 0) AS n FROM security_events").fetchone()["n"]
    groups = {}
    for key, s in SCENARIOS.items():
        groups.setdefault(s["group"], []).append((key, s))
    return render_template("admin/arena.html", groups=groups, gates=GATES, last=last,
                           total=len(SCENARIOS))


@bp.route("/run/<key>", methods=["POST"])
@admin_required
def run(key):
    if key not in SCENARIOS:
        abort(404)
    if throttle(f"arena|{current_user()['id']}", 150, 60):
        return jsonify(error="Too many runs. Wait a minute."), 429
    info = SCENARIOS[key]
    with tempfile.TemporaryDirectory() as folder:
        box = Sandbox(folder)
        info["run"](box)
    meta = {k: v for k, v in info.items() if k not in ("run", "marker")}
    return jsonify(steps=box.steps, tags=tags_for(key), code=excerpt(info["file"], info["marker"]), **meta)


@bp.route("/events")
@admin_required
def events():
    after = request.args.get("after", 0, type=int)
    rows = get_db().execute("SELECT * FROM security_events WHERE id > ? ORDER BY id LIMIT 30",
                            (after,)).fetchall()
    out = []
    for e in rows:
        layer, outcome = LIVE.get(e["kind"], (ACCESS, "info"))
        out.append({"id": e["id"], "action": f"{e['username'] or 'visitor'}: {e['kind'].replace('_', ' ')}",
                    "request": "live event",
                    "detail": f"{e['at']} {e['detail']}", "layer": layer, "outcome": outcome})
    return jsonify(out)
