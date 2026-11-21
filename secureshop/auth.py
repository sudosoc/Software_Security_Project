"""Registration, email confirmation, login with email 2FA, logout, mailbox."""
import random
import re
import secrets
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db
from .mail import send_email

bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+$")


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
            abort(403)
        return view(*a, **kw)
    return wrapped


# --------------------------------------------------------- registration
@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    if not username or not EMAIL_RE.match(email) or len(password) < 8:
        flash("Enter a username, a valid email and a password of 8+ characters.", "danger")
        return render_template("register.html"), 400

    # The email column is a legacy VARCHAR(255).
    stored_email = email[:255]
    role = "user"
    if stored_email.lower().endswith(current_app.config["STAFF_EMAIL_DOMAIN"]):
        role = "admin"  # staff accounts are recognised by their company email

    db = get_db()
    try:
        cur = db.execute(
            "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (username, stored_email, generate_password_hash(password), role))
    except Exception:
        db.rollback()
        flash("That username or email is already registered.", "danger")
        return render_template("register.html"), 409

    token = secrets.token_urlsafe(24)
    db.execute("INSERT INTO confirmations (token, user_id) VALUES (?, ?)", (token, cur.lastrowid))
    db.commit()
    send_email(email, "Confirm your SecureShop account",
               "Welcome! Confirm your account: " + url_for("auth.confirm", token=token, _external=True))
    flash("Account created. Check your mailbox and click the confirmation link.", "success")
    return redirect(url_for("auth.outbox", to=email))


@bp.route("/confirm/<token>")
def confirm(token):
    db = get_db()
    row = db.execute("SELECT user_id FROM confirmations WHERE token = ?", (token,)).fetchone()
    if row is None:
        flash("This confirmation link is invalid or already used.", "danger")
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

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        flash("Invalid username or password.", "danger")
        return render_template("login.html"), 401
    if not user["confirmed"]:
        flash("Please confirm your email address first (see your mailbox).", "warning")
        return render_template("login.html"), 403

    # Step 1 done. Remember who is being verified for step 2.
    resp = redirect(url_for("auth.login2"))
    resp.set_cookie("verify", user["username"])
    return resp


@bp.route("/login2", methods=["GET", "POST"])
def login2():
    db = get_db()
    username = request.cookies.get("verify", "")
    user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if user is None:
        return redirect(url_for("auth.login"))

    if request.method == "GET":
        code = f"{random.randint(0, 9999):04d}"
        db.execute("INSERT OR REPLACE INTO mfa_codes (user_id, code) VALUES (?, ?)",
                   (user["id"], code))
        db.commit()
        send_email(user["email"], "Your SecureShop verification code",
                   f"Your security code is: {code}")
        return render_template("login2.html")

    row = db.execute("SELECT code FROM mfa_codes WHERE user_id = ?", (user["id"],)).fetchone()
    if row and row["code"] == request.form.get("mfa-code", ""):
        session["user_id"] = user["id"]
        resp = redirect(url_for("shop.index"))
        resp.delete_cookie("verify")
        return resp
    flash("Incorrect security code.", "danger")
    return render_template("login2.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("shop.index"))


# ------------------------------------------------- simulated mailbox
@bp.route("/outbox")
def outbox():
    """Simulated email provider: read the mail of an address you own."""
    to = request.args.get("to", "").strip()
    emails = []
    if to:
        emails = get_db().execute(
            "SELECT * FROM emails WHERE to_addr = ? ORDER BY id DESC LIMIT 50", (to,)
        ).fetchall()
    return render_template("outbox.html", to=to, emails=emails)
