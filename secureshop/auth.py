"""Registration, email confirmation, login with email 2FA, logout, mailbox."""
import re
import secrets
import time
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .access import check_signals, denial_reason, log_event, read_signals
from .db import get_db
from .mail import send_email
from .security import reserve, session_stamp, throttle

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_MAX_LEN = 254
MFA_TTL = 300
CONFIRM_TTL = 24 * 3600
MFA_MAX_ATTEMPTS = 5
LOGIN_WINDOW = 900
LOGIN_MAX_FAILURES = 5
# Compared against when the user does not exist, so both cases take similar time.
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


COMMON_PASSWORDS = {"password", "password1", "password123", "12345678", "123456789",
                    "1234567890", "qwertyui", "qwerty123", "11111111", "iloveyou",
                    "admin123", "welcome1", "abc12345", "letmein123"}


def valid_password(password):
    return 8 <= len(password) <= 128 and password.lower() not in COMMON_PASSWORDS


def valid_email(email):
    return len(email) <= EMAIL_MAX_LEN and EMAIL_RE.match(email) is not None


def allow_mailbox(key, email):
    """Remember, in the signed session, which addresses this browser may read."""
    known = [e for e in session.get(key, []) if e != email]
    session[key] = (known + [email])[-3:]


def enrolled_factors(uid):
    db = get_db()
    totp = db.execute("SELECT 1 FROM totp WHERE user_id = ? AND enabled = 1", (uid,)).fetchone()
    keys = db.execute("SELECT 1 FROM passkeys WHERE user_id = ?", (uid,)).fetchone()
    return {"totp": totp is not None, "passkey": keys is not None}


def finish_login(user):
    """Both factors passed: apply access rules, then start the session."""
    signals = session.get("signals", {})
    owned = session.get("mail_owned", [])
    session.clear()
    session["mail_owned"] = owned
    reason = denial_reason(user["id"])
    if reason:
        log_event(user["username"], "access_blocked", reason)
        flash(reason, "danger")
        return redirect(url_for("auth.login"))
    session["user_id"] = user["id"]
    session["pwv"] = session_stamp(user)
    session.permanent = True
    log_event(user["username"], "login_ok", request.remote_addr or "")
    for warning in check_signals(user, signals):
        flash(warning, "warning")
        send_email(user["email"], "SecureShop sign-in warning", warning)
    return redirect(url_for("shop.index"))


def _issue_mfa_code(user):
    code = f"{secrets.randbelow(10 ** 6):06d}"
    db = get_db()
    db.execute("INSERT OR REPLACE INTO mfa_codes (user_id, code, expires_at, attempts) "
               "VALUES (?, ?, ?, 0)", (user["id"], code, time.time() + MFA_TTL))
    db.commit()
    send_email(user["email"], "Your SecureShop verification code",
               f"Your security code is: {code}")


def current_user():
    if "current_user" not in g:
        uid = session.get("user_id")
        g.current_user = (
            get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            if uid else None)
    return g.current_user


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if current_user() is None:
            flash("Please log in first.", "warning")
            return redirect(url_for("auth.login"))
        return view(*a, **kw)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        user = current_user()
        if user is None:
            return redirect(url_for("auth.login"))
        if user["role"] != "admin":
            log_event(user["username"], "access_denied", request.path)
            abort(403)
        return view(*a, **kw)
    return wrapped


def _send_confirmation(uid, email):
    """One valid link per account, good for 24 hours."""
    token = secrets.token_urlsafe(24)
    db = get_db()
    db.execute("DELETE FROM confirmations WHERE user_id = ?", (uid,))
    db.execute("INSERT INTO confirmations (token, user_id, expires_at) VALUES (?, ?, ?)",
               (token, uid, time.time() + CONFIRM_TTL))
    db.commit()
    send_email(email, "Confirm your SecureShop account",
               "Welcome! Confirm your account: " + url_for("auth.confirm", token=token, _external=True))


# --------------------------------------------------------- registration
@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if (not 1 <= len(username) <= 40 or not valid_email(email)
            or not valid_password(password)):
        flash("Enter a username (max 40), a valid email and a password of 8-128 characters that is not a common one.", "danger")
        return render_template("register.html"), 400
    if throttle(f"register|{request.remote_addr}", 10):
        flash("Too many registrations. Try again later.", "danger")
        return render_template("register.html"), 429

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, 'user')",
            (username, email, generate_password_hash(password)))
    except Exception:
        db.rollback()
        flash("That username or email is already registered.", "danger")
        return render_template("register.html"), 409

    _send_confirmation(cur.lastrowid, email)
    allow_mailbox("mail_owned", email)
    flash("Account created. Check your mailbox and click the confirmation link.", "success")
    return redirect(url_for("auth.outbox", to=email))


@bp.route("/confirm/<token>")
def confirm(token):
    db = get_db()
    row = db.execute("SELECT user_id FROM confirmations WHERE token = ? AND expires_at > ?",
                     (token, time.time())).fetchone()
    if row is None:
        flash("This confirmation link is invalid, used or expired. Sign in to get a new one.", "danger")
        return redirect(url_for("auth.login"))
    db.execute("UPDATE users SET confirmed = 1 WHERE id = ?", (row["user_id"],))
    db.execute("DELETE FROM confirmations WHERE token = ?", (token,))
    db.commit()
    flash("Email confirmed. You can log in now.", "success")
    return redirect(url_for("auth.login"))


# ---------------------------------------------------------------- login
@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()[:40]
    password = request.form.get("password", "")[:128]
    db = get_db()
    key = f"{username.lower()}|{request.remote_addr}"
    ip_key = f"ip|{request.remote_addr}"
    attempt = reserve(key, LOGIN_MAX_FAILURES, LOGIN_WINDOW)
    ip_attempt = None if attempt is None else reserve(
        ip_key, current_app.config["LOGIN_IP_LIMIT"], LOGIN_WINDOW)
    if ip_attempt is None:
        log_event(username, "rate_limited", "sign-in locked")
        flash("Too many failed attempts. Try again in 15 minutes.", "danger")
        return render_template("login.html"), 429

    user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    ok = check_password_hash(user["password_hash"] if user else DUMMY_HASH, password)
    if user is None or not ok:
        log_event(username, "login_failed", request.remote_addr or "")
        current_app.logger.warning("Failed login from %s", request.remote_addr)
        flash("Invalid username or password.", "danger")
        return render_template("login.html"), 401
    # Right password: these attempts were not failures.
    db.execute("DELETE FROM login_failures WHERE key = ? OR rowid = ?", (key, ip_attempt))
    db.commit()
    if not user["confirmed"]:
        if not throttle(f"confirm|{user['id']}", 3):
            _send_confirmation(user["id"], user["email"])
            allow_mailbox("mail_owned", user["email"])
        flash("Please confirm your email address first (see your mailbox).", "warning")
        return render_template("login.html"), 403

    factors = enrolled_factors(user["id"])
    enrolled = factors["totp"] or factors["passkey"]
    if not enrolled and throttle(f"code|{user['id']}", 10):
        flash("Too many verification codes requested. Try again in 15 minutes.", "danger")
        return render_template("login.html"), 429

    # Step 1 done. Who is being verified is kept in the signed session only.
    owned = session.get("mail_owned", [])
    session.clear()
    session["mail_owned"] = owned
    session["mfa_user"] = user["id"]
    allow_mailbox("mail_owned", user["email"])
    session["signals"] = read_signals(request.form)
    if not enrolled:  # a stronger factor replaces the emailed code
        _issue_mfa_code(user)
    return redirect(url_for("auth.login2"))


@bp.route("/login2", methods=["GET", "POST"])
def login2():
    db = get_db()
    uid = session.get("mfa_user")
    user = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else None
    if user is None:
        return redirect(url_for("auth.login"))
    factors = enrolled_factors(user["id"])
    if factors["totp"] or factors["passkey"]:
        return render_template("login2.html", factors=factors,
                               passkey_ok=request.host.split(":")[0] == "localhost")
    if request.method == "GET":
        return render_template("login2.html", factors=factors)

    # Count the attempt first, in one statement, so the limit holds under parallel requests.
    counted = db.execute(
        "UPDATE mfa_codes SET attempts = attempts + 1 "
        "WHERE user_id = ? AND attempts < ? AND expires_at > ?",
        (user["id"], MFA_MAX_ATTEMPTS, time.time())).rowcount
    db.commit()
    row = db.execute("SELECT code FROM mfa_codes WHERE user_id = ?", (user["id"],)).fetchone()
    if not counted or row is None:
        db.execute("DELETE FROM mfa_codes WHERE user_id = ?", (user["id"],))
        db.commit()
        session.clear()
        flash("Code expired or too many attempts. Please log in again.", "danger")
        return redirect(url_for("auth.login"))

    submitted = request.form.get("mfa-code", "").strip()
    if secrets.compare_digest(submitted.encode(), row["code"].encode()):
        used = db.execute("DELETE FROM mfa_codes WHERE user_id = ? AND code = ?",
                          (user["id"], row["code"])).rowcount
        db.commit()
        if used:
            return finish_login(user)
    log_event(user["username"], "second_factor_failed", "emailed code")
    flash("Incorrect security code.", "danger")
    return render_template("login2.html", factors=factors), 401


@bp.route("/logout", methods=["POST"])
def logout():
    uid = session.get("user_id")
    if uid:
        db = get_db()
        db.execute("UPDATE users SET session_version = session_version + 1 WHERE id = ?", (uid,))
        db.commit()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("shop.index"))


# ------------------------------------------------- simulated mailbox
@bp.route("/outbox")
def outbox():
    """Simulated email provider: a browser only reads mail for its own addresses."""
    user = current_user()
    owned = list(session.get("mail_owned", []))
    if user is not None:
        owned.append(user["email"])
    to = request.args.get("to", "").strip().lower()
    if not to and owned:
        to = owned[-1]
    db = get_db()
    emails = []
    if to in owned:
        emails = db.execute("SELECT * FROM emails WHERE lower(to_addr) = ? "
                            "ORDER BY id DESC LIMIT 50", (to,)).fetchall()
    elif to in session.get("mail_news", []):
        # Subscribed from this browser: newsletter messages only.
        emails = db.execute("SELECT * FROM emails WHERE lower(to_addr) = ? AND subject LIKE "
                            "'%newsletter%' ORDER BY id DESC LIMIT 50", (to,)).fetchall()
    elif to:
        flash("You can only read the mailbox of your own address.", "warning")
    return render_template("outbox.html", to=to, emails=emails)
