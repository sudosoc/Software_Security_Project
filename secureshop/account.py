"""User account page: profile + own orders."""
from flask import (Blueprint, flash, redirect, render_template, request, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .access import log_event
from .auth import current_user, login_required, valid_password
from .db import get_db
from .mail import notify_security
from .security import session_stamp, throttle
from .shop import load_order

bp = Blueprint("account", __name__)


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    user = current_user()
    db = get_db()
    if request.method == "POST":
        db.execute("UPDATE users SET full_name = ?, address = ? WHERE id = ?",
                   (request.form.get("full_name", "").strip()[:100],
                    request.form.get("address", "").strip()[:300], user["id"]))
        db.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("account.account"))
    orders = db.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
                        (user["id"],)).fetchall()
    return render_template("account.html", user=user, orders=orders)


@bp.route("/account/password", methods=["POST"])
@login_required
def change_password():
    user = current_user()
    current = request.form.get("current", "")[:128]
    new = request.form.get("new", "")
    if throttle(f"pwchange|{user['id']}", 5):
        session.clear()
        flash("Too many attempts. Please log in again.", "danger")
        return redirect(url_for("auth.login"))
    if not check_password_hash(user["password_hash"], current):
        flash("Your current password is not correct.", "danger")
    elif not valid_password(new) or new != request.form.get("confirm", ""):
        flash("The new password must be 8-128 characters and match its confirmation.", "danger")
    else:
        new_hash = generate_password_hash(new)
        db = get_db()
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user["id"]))
        db.commit()
        # Other sessions of this account stop working.
        session["pwv"] = session_stamp({"session_version": user["session_version"],
                                        "password_hash": new_hash})
        notify_security(user, "Your password was changed.")
        log_event(user["username"], "password_changed")
        flash("Password changed.", "success")
    return redirect(url_for("account.account"))


@bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order, items = load_order(order_id, current_user()["id"])
    return render_template("order.html", order=order, items=items, confirmed=False)
