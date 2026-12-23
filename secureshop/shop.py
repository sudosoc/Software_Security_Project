"""Catalogue, cart, coupons, newsletter, checkout, order confirmation."""
import secrets
from urllib.parse import urlsplit

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from .access import log_event
from .auth import allow_mailbox, current_user, login_required, valid_email
from .community import has_bought
from .db import get_db
from .mail import send_email
from .security import throttle

bp = Blueprint("shop", __name__)

MAX_QTY = 99
MAX_DISCOUNT_PCT = 50
PER_PAGE = 12


def valid_qty(q):
    return q is not None and 1 <= q <= MAX_QTY


def _int(value, default=None):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


# -------------------------------------------------------------- catalogue
@bp.route("/")
def index():
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "").strip()
    sort = request.args.get("sort", "featured")
    order = {"name": "p.name ASC", "price_asc": "p.price ASC", "price_desc": "p.price DESC",
             "rating": "rating DESC, votes DESC"}.get(sort, "p.id ASC")

    where, params = "p.active = 1", []
    if q:
        where += " AND (p.name LIKE ? OR p.description LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    if category:
        where += " AND p.category = ?"
        params.append(category)
    db = get_db()
    total = db.execute(f"SELECT COUNT(*) AS n FROM products p WHERE {where}", params).fetchone()["n"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(max(_int(request.args.get("page"), 1), 1), pages)
    products = db.execute(
        "SELECT p.*, AVG(r.rating) AS rating, COUNT(r.id) AS votes FROM products p "
        f"LEFT JOIN reviews r ON r.product_id = p.id WHERE {where} GROUP BY p.id "
        f"ORDER BY {order} LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE]).fetchall()
    categories = db.execute("SELECT category, COUNT(*) AS n FROM products WHERE active = 1 "
                            "GROUP BY category ORDER BY category").fetchall()
    return render_template("index.html", products=products, categories=categories, q=q,
                           category=category, sort=sort, page=page, pages=pages, total=total)


@bp.route("/product/<int:product_id>")
def product(product_id):
    p = get_db().execute("SELECT * FROM products WHERE id = ? AND active = 1",
                         (product_id,)).fetchone()
    if p is None:
        abort(404)
    db = get_db()
    reviews = db.execute(
        "SELECT r.rating, r.comment, r.created_at, u.username FROM reviews r "
        "JOIN users u ON u.id = r.user_id WHERE r.product_id = ? ORDER BY r.id DESC LIMIT 50",
        (product_id,)).fetchall()
    stats = db.execute("SELECT COUNT(*) AS n, AVG(rating) AS avg FROM reviews WHERE product_id = ?",
                       (product_id,)).fetchone()
    user = current_user()
    can_review = user is not None and has_bought(user["id"], product_id)
    saved = user is not None and db.execute(
        "SELECT 1 FROM wishlist WHERE user_id = ? AND product_id = ?",
        (user["id"], product_id)).fetchone() is not None
    related = db.execute(
        "SELECT * FROM products WHERE category = ? AND id != ? AND active = 1 "
        "ORDER BY ABS(id - ?) LIMIT 4", (p["category"], product_id, product_id)).fetchall()
    return render_template("product.html", p=p, reviews=reviews, stats=stats,
                           can_review=can_review, saved=saved, related=related)


# ------------------------------------------------------------------- cart
def cart_lines(uid):
    rows = get_db().execute(
        "SELECT ci.product_id, ci.qty, p.price AS unit_price, p.name FROM cart_items ci "
        "JOIN products p ON p.id = ci.product_id "
        "WHERE ci.user_id = ? AND p.active = 1 ORDER BY p.name",
        (uid,)).fetchall()
    return [{"product_id": r["product_id"], "name": r["name"], "qty": r["qty"],
             "unit_price": r["unit_price"], "line_total": r["unit_price"] * r["qty"]}
            for r in rows]


def cart_totals(uid, lines=None):
    db = get_db()
    lines = cart_lines(uid) if lines is None else lines
    subtotal = sum(l["line_total"] for l in lines)
    applied = [r["code"] for r in db.execute(
        "SELECT code FROM cart_coupons WHERE user_id = ? AND code NOT IN "
        "(SELECT code FROM coupon_redemptions WHERE user_id = ?) ORDER BY id", (uid, uid))]
    pct = 0
    for code in applied:
        row = db.execute("SELECT percent FROM coupons WHERE code = ? AND active = 1",
                         (code,)).fetchone()
        if row:
            pct += row["percent"]
    pct = max(0, min(pct, MAX_DISCOUNT_PCT))
    discount = subtotal * pct // 100
    return {"subtotal": subtotal, "pct": pct, "discount": discount,
            "total": max(0, subtotal - discount), "applied": applied}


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
    if product is None:
        flash("That product could not be added.", "danger")
        return redirect(url_for("shop.index"))
    row = db.execute("SELECT qty FROM cart_items WHERE user_id = ? AND product_id = ?",
                     (uid, pid)).fetchone()
    new_qty = (row["qty"] if row else 0) + (qty or 0)
    if not valid_qty(qty) or not valid_qty(new_qty):
        flash(f"Quantity must be between 1 and {MAX_QTY}.", "danger")
        return redirect(url_for("shop.product", product_id=pid))
    # The price always comes from the catalogue, never from the request.
    db.execute(
        "INSERT INTO cart_items (user_id, product_id, qty, unit_price) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(user_id, product_id) DO UPDATE SET qty = excluded.qty, "
        "unit_price = excluded.unit_price", (uid, pid, new_qty, product["price"]))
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
    if pid is None or not valid_qty(qty):
        flash(f"Quantity must be between 1 and {MAX_QTY}.", "danger")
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
    owner = coupon["owner_email"]
    if owner and owner != current_user()["email"].lower():
        flash("That coupon code is not valid.", "danger")
        return redirect(url_for("shop.cart"))
    used = db.execute(
        "SELECT 1 FROM cart_coupons WHERE user_id = ? AND code = ? UNION ALL "
        "SELECT 1 FROM coupon_redemptions WHERE user_id = ? AND code = ?",
        (uid, code, uid, code)).fetchone()
    if used:
        flash("Coupon already applied or used.", "warning")
        return redirect(url_for("shop.cart"))
    db.execute("INSERT OR IGNORE INTO cart_coupons (user_id, code) VALUES (?, ?)", (uid, code))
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
    email = request.form.get("email", "").strip().lower()
    if not valid_email(email):
        flash("Please enter a valid email address.", "danger")
    elif throttle(f"news|{request.remote_addr}", 10):
        flash("Too many requests. Try again later.", "warning")
    else:
        db = get_db()
        if not db.execute("SELECT 1 FROM coupons WHERE owner_email = ?", (email,)).fetchone():
            code = "SIGNUP-" + secrets.token_hex(4).upper()
            db.execute("INSERT INTO coupons (code, percent, owner_email) VALUES (?, 30, ?)",
                       (code, email))
            send_email(email, "Welcome to the SecureShop newsletter",
                       f"Thanks for subscribing! Your one-time 30% coupon: {code}")
        allow_mailbox("mail_news", email)
        flash("Thanks for subscribing! Your coupon is in your mailbox.", "success")
    # Only return to a page of this site.
    back = urlsplit(request.referrer or "")
    if back.netloc == request.host and back.path.startswith("/"):
        return redirect("/" + back.path.lstrip("/"))
    return redirect(url_for("shop.index"))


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
    uid = current_user()["id"]
    db = get_db()
    if request.method == "POST":
        db.execute("BEGIN IMMEDIATE")  # lock first: cart, total and payment stay consistent
    lines = cart_lines(uid)
    if not lines or any(not valid_qty(l["qty"]) for l in lines):
        db.rollback()
        flash("Your cart is empty or has an invalid quantity.", "warning")
        return redirect(url_for("shop.cart"))
    t = cart_totals(uid, lines)

    if request.method == "GET":
        return render_template("checkout.html", lines=lines, t=t)

    paid = db.execute("UPDATE users SET credit = credit - ? WHERE id = ? AND credit >= ?",
                      (t["total"], uid, t["total"])).rowcount
    if paid != 1:
        db.rollback()
        flash("Not enough store credit to pay for this order.", "danger")
        return redirect(url_for("shop.cart"))
    order_id = _create_order(db, uid, lines, t["total"])
    db.executemany("INSERT OR IGNORE INTO coupon_redemptions (user_id, code) VALUES (?, ?)",
                   [(uid, code) for code in t["applied"]])
    db.commit()
    return redirect(url_for("shop.order_confirmation", order_id=order_id))


@bp.route("/orders/<int:order_id>/confirmation")
@login_required
def order_confirmation(order_id):
    """Display only: creates and changes nothing."""
    order, items = load_order(order_id, current_user()["id"])
    return render_template("order.html", order=order, items=items, confirmed=True)


def load_order(order_id, uid):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id = ? AND user_id = ? AND status = 'paid'",
                       (order_id, uid)).fetchone()
    if order is None:
        if db.execute("SELECT 1 FROM orders WHERE id = ? AND user_id != ?",
                      (order_id, uid)).fetchone():
            log_event(current_user()["username"], "access_denied", f"order {order_id}")
        abort(404)
    items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    return order, items
