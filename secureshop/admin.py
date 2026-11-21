"""Admin panel: users, products, coupons."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from .auth import admin_required, current_user
from .db import get_db

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


@bp.route("/")
@admin_required
def dashboard():
    db = get_db()
    stats = {t: db.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"]
             for t in ("users", "products", "coupons", "orders")}
    return render_template("admin/dashboard.html", stats=stats)


@bp.route("/users")
@admin_required
def users():
    rows = get_db().execute(
        "SELECT id, username, email, role, credit, confirmed FROM users ORDER BY id").fetchall()
    return render_template("admin/users.html", users=rows)


@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    if user_id == current_user()["id"]:
        flash("You cannot delete your own account.", "danger")
    else:
        db = get_db()
        target = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        if target:
            db.execute("DELETE FROM users WHERE id = ?", (user_id,))
            db.commit()
            flash(f"Deleted user {target['username']}.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def set_role(user_id):
    role = request.form.get("role")
    if role not in ("user", "admin") or user_id == current_user()["id"]:
        flash("Invalid role change.", "danger")
    else:
        db = get_db()
        db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        db.commit()
        flash("Role updated.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/products", methods=["GET", "POST"])
@admin_required
def products():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        price = _int(request.form.get("price_cents"))
        if not name or price is None:
            flash("Name and a valid price (in cents) are required.", "danger")
        else:
            db.execute("INSERT INTO products (name, description, category, price) "
                       "VALUES (?, ?, ?, ?)",
                       (name, request.form.get("description", "").strip(),
                        request.form.get("category", "").strip() or "general", price))
            db.commit()
            flash("Product saved.", "success")
        return redirect(url_for("admin.products"))
    rows = db.execute("SELECT * FROM products ORDER BY id").fetchall()
    return render_template("admin/products.html", products=rows)


@bp.route("/products/<int:product_id>/toggle", methods=["POST"])
@admin_required
def toggle_product(product_id):
    db = get_db()
    db.execute("UPDATE products SET active = 1 - active WHERE id = ?", (product_id,))
    db.commit()
    return redirect(url_for("admin.products"))


@bp.route("/coupons", methods=["GET", "POST"])
@admin_required
def coupons():
    db = get_db()
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        percent = _int(request.form.get("percent"))
        if not code or percent is None:
            flash("Code and percent are required.", "danger")
        else:
            try:
                db.execute("INSERT INTO coupons (code, percent) VALUES (?, ?)", (code, percent))
                db.commit()
                flash("Coupon created.", "success")
            except Exception:
                db.rollback()
                flash("That coupon code already exists.", "danger")
        return redirect(url_for("admin.coupons"))
    rows = db.execute("SELECT * FROM coupons ORDER BY code").fetchall()
    return render_template("admin/coupons.html", coupons=rows)


@bp.route("/coupons/<code>/toggle", methods=["POST"])
@admin_required
def toggle_coupon(code):
    db = get_db()
    db.execute("UPDATE coupons SET active = 1 - active WHERE code = ?", (code,))
    db.commit()
    return redirect(url_for("admin.coupons"))
