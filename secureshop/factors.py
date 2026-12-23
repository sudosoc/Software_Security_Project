"""Second factors: authenticator app (TOTP, RFC 6238), passkeys (WebAuthn), home location."""
import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from urllib.parse import quote

import segno
import webauthn
from flask import (Blueprint, Response, abort, current_app, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from markupsafe import Markup
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria,
                                      PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)
from werkzeug.security import check_password_hash

from .access import log_event
from .auth import current_user, finish_login, login_required
from .db import get_db
from .mail import notify_security
from .security import throttle

bp = Blueprint("factors", __name__)


# ------------------------------------------------------------------ TOTP
def totp_code(secret, step):
    mac = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = mac[-1] & 15
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def totp_accept(uid, code, require_enabled=True):
    """Check a code, allowing one step of clock drift. A step can be used once."""
    db = get_db()
    row = db.execute("SELECT * FROM totp WHERE user_id = ?", (uid,)).fetchone()
    if row is None or (require_enabled and not row["enabled"]):
        return False
    current = int(time.time()) // 30
    for step in (current - 1, current, current + 1):
        if step > row["last_step"] and secrets.compare_digest(totp_code(row["secret"], step), code):
            used = db.execute("UPDATE totp SET last_step = ? WHERE user_id = ? AND last_step < ?",
                              (step, uid, step)).rowcount
            db.commit()
            return used == 1
    return False


def _confirm_password(user):
    """Changing second factors needs the password again."""
    if throttle(f"stepup|{user['id']}", 10):
        flash("Too many attempts. Try again later.", "danger")
        return False
    if not check_password_hash(user["password_hash"], request.form.get("password", "")[:128]):
        flash("Your current password is not correct.", "danger")
        return False
    return True


@bp.route("/security")
@login_required
def security_page():
    user = current_user()
    db = get_db()
    totp = db.execute("SELECT * FROM totp WHERE user_id = ?", (user["id"],)).fetchone()
    qr = None
    if totp and not totp["enabled"]:
        uri = (f"otpauth://totp/SecureShop:{quote(user['username'])}"
               f"?secret={totp['secret']}&issuer=SecureShop")
        buf = io.BytesIO()
        segno.make(uri).save(buf, kind="svg", scale=5, border=2, xmldecl=False,
                             svgns=True, dark="#0c0c0e", light="#ffffff")
        qr = "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()
    keys = db.execute("SELECT id, created_at FROM passkeys WHERE user_id = ?",
                      (user["id"],)).fetchall()
    home = db.execute("SELECT * FROM home_locations WHERE user_id = ?", (user["id"],)).fetchone()
    events = db.execute("SELECT * FROM security_events WHERE user_id = ? ORDER BY id DESC LIMIT 10",
                        (user["id"],)).fetchall()
    return render_template("security.html", totp=totp, qr=qr, keys=keys, home=home,
                           events=events, passkey_ok=_rp_id() == "localhost")


@bp.route("/security/totp/start", methods=["POST"])
@login_required
def totp_start():
    user = current_user()
    if _confirm_password(user):
        secret = base64.b32encode(secrets.token_bytes(20)).decode()
        db = get_db()
        db.execute("INSERT OR REPLACE INTO totp (user_id, secret) VALUES (?, ?)",
                   (user["id"], secret))
        db.commit()
    return redirect(url_for("factors.security_page"))


@bp.route("/security/totp/enable", methods=["POST"])
@login_required
def totp_enable():
    user = current_user()
    code = request.form.get("code", "").strip()
    if not throttle(f"2fa|{user['id']}", 10) and totp_accept(user["id"], code, require_enabled=False):
        db = get_db()
        db.execute("UPDATE totp SET enabled = 1 WHERE user_id = ?", (user["id"],))
        db.commit()
        log_event(user["username"], "totp_enabled")
        notify_security(user, "Authenticator app enabled on your account.")
        flash("Authenticator app enabled.", "success")
    else:
        flash("That code is not correct. Try the next one.", "danger")
    return redirect(url_for("factors.security_page"))


@bp.route("/security/totp/disable", methods=["POST"])
@login_required
def totp_disable():
    user = current_user()
    if _confirm_password(user):
        db = get_db()
        db.execute("DELETE FROM totp WHERE user_id = ?", (user["id"],))
        db.commit()
        log_event(user["username"], "totp_disabled")
        notify_security(user, "Authenticator app removed from your account.")
        flash("Authenticator app removed.", "success")
    return redirect(url_for("factors.security_page"))


@bp.route("/login2/totp", methods=["POST"])
def login_totp():
    user = _pending_user()
    if user is None:
        return redirect(url_for("auth.login"))
    if throttle(f"2fa|{user['id']}", 10):
        session.clear()
        flash("Too many attempts. Try again in 15 minutes.", "danger")
        return redirect(url_for("auth.login"))
    if totp_accept(user["id"], request.form.get("code", "").strip()):
        return finish_login(user)
    log_event(user["username"], "second_factor_failed", "authenticator code")
    flash("Incorrect security code.", "danger")
    return redirect(url_for("auth.login2"))


def _pending_user():
    uid = session.get("mfa_user")
    return get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone() if uid else None


# --------------------------------------------------------------- passkeys
def _rp_id():
    return request.host.split(":")[0]


def _origin():
    return request.host_url.rstrip("/")


def _descriptors(uid):
    return [PublicKeyCredentialDescriptor(id=r["credential_id"]) for r in get_db().execute(
        "SELECT credential_id FROM passkeys WHERE user_id = ?", (uid,))]


def _json_response(options):
    return Response(webauthn.options_to_json(options), mimetype="application/json")


@bp.route("/security/passkey/options", methods=["POST"])
@login_required
def passkey_options():
    user = current_user()
    body = request.get_json(silent=True) or {}
    if (throttle(f"stepup|{user['id']}", 10)
            or not check_password_hash(user["password_hash"], str(body.get("password", ""))[:128])):
        return jsonify(error="Your current password is not correct."), 403
    options = webauthn.generate_registration_options(
        rp_id=_rp_id(), rp_name="SecureShop", user_id=str(user["id"]).encode(),
        user_name=user["username"], exclude_credentials=_descriptors(user["id"]),
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED))
    session["webauthn_challenge"] = base64.urlsafe_b64encode(options.challenge).decode()
    return _json_response(options)


@bp.route("/security/passkey/register", methods=["POST"])
@login_required
def passkey_register():
    user = current_user()
    challenge = session.pop("webauthn_challenge", None)
    if not challenge:
        abort(400)
    try:
        result = webauthn.verify_registration_response(
            credential=request.get_json(silent=True), require_user_verification=True,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_rp_id(), expected_origin=_origin())
        db = get_db()
        db.execute("INSERT INTO passkeys (user_id, credential_id, public_key, sign_count) "
                   "VALUES (?, ?, ?, ?)", (user["id"], result.credential_id,
                                           result.credential_public_key, result.sign_count))
        db.commit()
    except Exception:
        current_app.logger.warning("Passkey registration rejected", exc_info=True)
        return jsonify(error="The passkey could not be verified."), 400
    log_event(user["username"], "passkey_added")
    notify_security(user, "A passkey was added to your account.")
    flash("Passkey added.", "success")
    return jsonify(ok=True)


@bp.route("/security/passkey/<int:key_id>/delete", methods=["POST"])
@login_required
def passkey_delete(key_id):
    user = current_user()
    if _confirm_password(user):
        db = get_db()
        db.execute("DELETE FROM passkeys WHERE id = ? AND user_id = ?", (key_id, user["id"]))
        db.commit()
        log_event(user["username"], "passkey_removed")
        notify_security(user, "A passkey was removed from your account.")
    return redirect(url_for("factors.security_page"))


@bp.route("/login2/passkey/options", methods=["POST"])
def passkey_login_options():
    user = _pending_user()
    if user is None:
        abort(403)
    options = webauthn.generate_authentication_options(
        rp_id=_rp_id(), allow_credentials=_descriptors(user["id"]),
        user_verification=UserVerificationRequirement.REQUIRED)
    session["webauthn_challenge"] = base64.urlsafe_b64encode(options.challenge).decode()
    return _json_response(options)


@bp.route("/login2/passkey", methods=["POST"])
def passkey_login():
    user = _pending_user()
    challenge = session.pop("webauthn_challenge", None)
    if user is None or not challenge or throttle(f"2fa|{user['id']}", 10):
        return jsonify(error="Please sign in again."), 403
    body = request.get_json(silent=True) or {}
    db = get_db()
    try:
        row = db.execute("SELECT * FROM passkeys WHERE user_id = ? AND credential_id = ?",
                         (user["id"], base64url_to_bytes(body["rawId"]))).fetchone()
        result = webauthn.verify_authentication_response(
            credential=body, expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_rp_id(), expected_origin=_origin(),
            credential_public_key=row["public_key"],
            credential_current_sign_count=row["sign_count"], require_user_verification=True)
    except Exception:
        log_event(user["username"], "second_factor_failed", "passkey")
        return jsonify(error="The passkey could not be verified."), 403
    db.execute("UPDATE passkeys SET sign_count = ? WHERE id = ?",
               (result.new_sign_count, row["id"]))
    db.commit()
    return jsonify(redirect=finish_login(user).location)


# --------------------------------------------------------------- location
@bp.route("/security/home", methods=["POST"])
@login_required
def set_home():
    user = current_user()
    db = get_db()
    if request.form.get("action") == "clear":
        if _confirm_password(user):
            db.execute("DELETE FROM home_locations WHERE user_id = ?", (user["id"],))
            db.commit()
    elif _confirm_password(user):
        try:
            lat, lng = float(request.form["lat"]), float(request.form["lng"])
        except (KeyError, ValueError):
            lat = lng = 999
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            db.execute("INSERT OR REPLACE INTO home_locations VALUES (?, ?, ?)",
                       (user["id"], lat, lng))
            db.commit()
            flash("Home location saved.", "success")
        else:
            flash("Your browser did not share a location.", "warning")
    return redirect(url_for("factors.security_page"))
