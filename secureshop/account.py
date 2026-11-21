"""User account page: profile + own orders."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .auth import current_user, login_required
from .db import get_db
from .shop import load_order

bp = Blueprint("account", __name__)


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    user = current_user()
    db = get_db()
    if request.method == "POST":
        db.execute("UPDATE users SET full_name = ?, address = ? WHERE id = ?",
                   (request.form.get("full_name", "").strip(),
                    request.form.get("address", "").strip(), user["id"]))
        db.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("account.account"))
    orders = db.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
                        (user["id"],)).fetchall()
    return render_template("account.html", user=user, orders=orders)


@bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order, items = load_order(order_id, current_user()["id"])
    return render_template("order.html", order=order, items=items, confirmed=False)
