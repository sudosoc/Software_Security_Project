"""Catalogue, cart, coupons, newsletter, checkout, order confirmation."""
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from .auth import EMAIL_RE, current_user, login_required
from .db import get_db
from .mail import send_email

bp = Blueprint("shop", __name__)


def _int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


# -------------------------------------------------------------- catalogue
@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    sort = request.args.get("sort", "name")
    order = {"price_asc": "price ASC", "price_desc": "price DESC"}.get(sort, "name ASC")

    sql, params = "SELECT * FROM products WHERE active = 1", []
    if q:
        sql += " AND (name LIKE ? OR description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        sql += " AND category = ?"
        params.append(category)
    db = get_db()
    products = db.execute(sql + " ORDER BY " + order, params).fetchall()
    categories = [r["category"] for r in db.execute(
        "SELECT DISTINCT category FROM products WHERE active = 1 ORDER BY category")]
    return render_template("index.html", products=products, categories=categories,
                           q=q, category=category, sort=sort)


@bp.route("/product/<int:product_id>")
def product(product_id):
    p = get_db().execute("SELECT * FROM products WHERE id = ? AND active = 1",
                         (product_id,)).fetchone()
    if p is None:
        abort(404)
    return render_template("product.html", p=p)


# ------------------------------------------------------------------- cart
def cart_lines(uid):
    rows = get_db().execute(
        "SELECT ci.product_id, ci.qty, ci.unit_price, p.name FROM cart_items ci "
        "JOIN products p ON p.id = ci.product_id WHERE ci.user_id = ? ORDER BY p.name",
        (uid,)).fetchall()
    return [{"product_id": r["product_id"], "name": r["name"], "qty": r["qty"],
             "unit_price": r["unit_price"], "line_total": r["unit_price"] * r["qty"]}
            for r in rows]


def cart_totals(uid, lines=None):
    db = get_db()
    lines = cart_lines(uid) if lines is None else lines
    subtotal = sum(l["line_total"] for l in lines)
    applied = [r["code"] for r in db.execute(
        "SELECT code FROM cart_coupons WHERE user_id = ? ORDER BY id", (uid,))]
    pct = 0
    for code in applied:
        row = db.execute("SELECT percent FROM coupons WHERE code = ? AND active = 1",
                         (code,)).fetchone()
        if row:
            pct += row["percent"]
    discount = subtotal * pct // 100
    return {"subtotal": subtotal, "pct": pct, "discount": discount,
            "total": subtotal - discount, "applied": applied}


@bp.route("/cart")
@login_required
def cart():
    uid = current_user()["id"]
    lines = cart_lines(uid)
    return render_template("cart.html", lines=lines, t=cart_totals(uid, lines))


@bp.route("/cart/add", methods=["POST"])
@login_required
def cart_add():
    uid = current_user()["id"]
    db = get_db()
    pid = _int(request.form.get("productId"))
    qty = _int(request.form.get("quantity"), 1)
    product = db.execute("SELECT * FROM products WHERE id = ? AND active = 1",
                         (pid,)).fetchone() if pid is not None else None
    if product is None or qty is None:
        flash("That product could not be added.", "danger")
        return redirect(url_for("shop.index"))
    price = _int(request.form.get("price"), product["price"])  # price sent by the page
    db.execute(
        "INSERT INTO cart_items (user_id, product_id, qty, unit_price) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id, product_id) DO UPDATE SET qty = qty + excluded.qty, "
        "unit_price = excluded.unit_price", (uid, pid, qty, price))
    db.commit()
    flash(f"Added {product['name']} to your cart.", "success")
    return redirect(url_for("shop.cart"))


@bp.route("/cart/update", methods=["POST"])
@login_required
def cart_update():
    uid = current_user()["id"]
    pid = _int(request.form.get("productId"))
    qty = _int(request.form.get("quantity"))
    db = get_db()
    if pid is None or qty is None:
        flash("Invalid quantity.", "danger")
    else:
        db.execute("UPDATE cart_items SET qty = ? WHERE user_id = ? AND product_id = ?",
                   (qty, uid, pid))
        db.commit()
    return redirect(url_for("shop.cart"))


@bp.route("/cart/remove", methods=["POST"])
@login_required
def cart_remove():
    db = get_db()
    db.execute("DELETE FROM cart_items WHERE user_id = ? AND product_id = ?",
               (current_user()["id"], _int(request.form.get("productId"), -1)))
    db.commit()
    return redirect(url_for("shop.cart"))


# ---------------------------------------------------------------- coupons
@bp.route("/cart/coupon", methods=["POST"])
@login_required
def apply_coupon():
    uid = current_user()["id"]
    db = get_db()
    code = request.form.get("code", "").strip().upper()
    coupon = db.execute("SELECT * FROM coupons WHERE code = ? AND active = 1", (code,)).fetchone()
    if coupon is None:
        flash("That coupon code is not valid.", "danger")
        return redirect(url_for("shop.cart"))
    last = db.execute("SELECT code FROM cart_coupons WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                      (uid,)).fetchone()
    if last and last["code"] == code:
        flash("Coupon already applied.", "warning")
        return redirect(url_for("shop.cart"))
    db.execute("INSERT INTO cart_coupons (user_id, code) VALUES (?, ?)", (uid, code))
    db.commit()
    flash(f"Coupon {code} applied.", "success")
    return redirect(url_for("shop.cart"))


@bp.route("/cart/coupons/clear", methods=["POST"])
@login_required
def clear_coupons():
    db = get_db()
    db.execute("DELETE FROM cart_coupons WHERE user_id = ?", (current_user()["id"],))
    db.commit()
    return redirect(url_for("shop.cart"))


@bp.route("/newsletter", methods=["POST"])
def newsletter():
    email = request.form.get("email", "").strip()
    if not EMAIL_RE.match(email):
        flash("Please enter a valid email address.", "danger")
    else:
        send_email(email, "Welcome to the SecureShop newsletter",
                   "Thanks for subscribing! Use coupon SIGNUP30 for 30% off.")
        flash("Thanks for subscribing! Your coupon is in your mailbox.", "success")
    return redirect(request.referrer or url_for("shop.index"))


# --------------------------------------------------------------- checkout
def _create_order(db, uid, lines, total):
    cur = db.execute("INSERT INTO orders (user_id, total, status) VALUES (?, ?, 'paid')",
                     (uid, total))
    db.executemany(
        "INSERT INTO order_items (order_id, product_id, name, qty, unit_price) "
        "VALUES (?, ?, ?, ?, ?)",
        [(cur.lastrowid, l["product_id"], l["name"], l["qty"], l["unit_price"]) for l in lines])
    db.execute("DELETE FROM cart_items WHERE user_id = ?", (uid,))
    db.execute("DELETE FROM cart_coupons WHERE user_id = ?", (uid,))
    return cur.lastrowid


@bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    user = current_user()
    uid = user["id"]
    db = get_db()
    lines = cart_lines(uid)
    if not lines:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("shop.cart"))
    t = cart_totals(uid, lines)

    if request.method == "GET":
        return render_template("checkout.html", lines=lines, t=t)

    if t["total"] > user["credit"]:
        flash("Not enough store credit to pay for this order.", "danger")
        return redirect(url_for("shop.cart"))
    db.execute("UPDATE users SET credit = credit - ? WHERE id = ?", (t["total"], uid))
    _create_order(db, uid, lines, t["total"])
    db.commit()
    return redirect(url_for("shop.order_confirmation", **{"order-confirmation": "true"}))


@bp.route("/cart/order-confirmation")
@login_required
def order_confirmation():
    uid = current_user()["id"]
    db = get_db()
    if request.args.get("order-confirmation") == "true":
        lines = cart_lines(uid)
        if lines:  # anything still in the cart is treated as part of this order
            _create_order(db, uid, lines, cart_totals(uid, lines)["total"])
            db.commit()
    order = db.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 1",
                       (uid,)).fetchone()
    if order is None:
        return redirect(url_for("shop.cart"))
    items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order["id"],)).fetchall()
    return render_template("order.html", order=order, items=items, confirmed=True)


def load_order(order_id, uid):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ? AND user_id = ?",
                       (order_id, uid)).fetchone()
    if order is None:
        abort(404)
    items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return order, items
