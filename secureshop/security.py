"""CSRF protection and security response headers."""
import hashlib
import hmac
import secrets
import time

from flask import abort, current_app, flash, request, session

from .access import denial_reason, log_event
from .db import get_db

CSP = ("default-src 'self'; "
       "script-src 'self' https://cdn.jsdelivr.net; "
       "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
       "img-src 'self' data:; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def session_stamp(user):
    """Changes on password change and on logout, which ends older cookies."""
    value = f"{user['session_version']}:{user['password_hash']}"
    return hmac.new(current_app.config["SECRET_KEY"].encode(), value.encode(),
                    hashlib.sha256).hexdigest()


def reserve(key, limit, window=900):
    """Count one hit under a write lock. Returns its row id, or None at the limit."""
    db = get_db()
    now = time.time()
    db.commit()
    db.execute("BEGIN IMMEDIATE")  # parallel requests wait here, so the limit holds
    db.execute("DELETE FROM login_failures WHERE at < ?", (now - window,))
    n = db.execute("SELECT COUNT(*) AS n FROM login_failures WHERE key = ?", (key,)).fetchone()["n"]
    row_id = None
    if n < limit:
        row_id = db.execute("INSERT INTO login_failures (key, at) VALUES (?, ?)",
                            (key, now)).lastrowid
    db.commit()
    return row_id


def throttle(key, limit, window=900):
    """Server-side counter. True when `key` already had `limit` hits in the window."""
    return reserve(key, limit, window) is None


def init_security(app):
    @app.before_request
    def check_password_version():
        uid = session.get("user_id")
        if uid:
            row = get_db().execute("SELECT password_hash, session_version FROM users WHERE id = ?",
                                   (uid,)).fetchone()
            if row is None or session.get("pwv") != session_stamp(row):
                session.clear()
                return
            reason = denial_reason(uid)
            if reason and request.endpoint != "static":
                session.clear()
                flash(reason, "danger")

    @app.before_request
    def check_csrf():
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return
        expected = session.get("csrf_token", "")
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
            log_event("", "csrf_blocked", request.path)
            abort(400)

    @app.after_request
    def set_headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    app.jinja_env.globals["csrf_token"] = csrf_token
