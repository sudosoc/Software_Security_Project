"""Admin panel: users, products, coupons."""
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from .access import DAY_NAMES, denial_reason, log_event, now
from .auth import admin_required, current_user
from .db import get_db
from .mail import notify_security

bp = Blueprint("admin", __name__, url_prefix="/admin")
PER_PAGE = 15


def _user_page():
    """One page of accounts, filtered by the search box. Returns (where, params, paging)."""
    q = request.args.get("q", "").strip()[:100]
    like = "%" + q.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    where = "(u.username LIKE ? ESCAPE '!' OR u.email LIKE ? ESCAPE '!')"
    total = get_db().execute(f"SELECT COUNT(*) AS n FROM users u WHERE {where}",
                             (like, like)).fetchone()["n"]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(max(_int(request.args.get("page"), 1), 1), pages)
    paging = {"q": q, "page": page, "pages": pages, "total": total}
    return where, (like, like, PER_PAGE, (page - 1) * PER_PAGE), paging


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
    revenue = db.execute("SELECT COALESCE(SUM(total), 0) AS n FROM orders "
                         "WHERE status = 'paid'").fetchone()["n"]
    recent = db.execute(
        "SELECT o.id, o.total, o.created_at, u.username FROM orders o JOIN users u ON u.id = o.user_id "
        "ORDER BY o.created_at DESC, o.id DESC LIMIT 8").fetchall()
    top = db.execute(
        "SELECT name, SUM(qty) AS sold FROM order_items GROUP BY product_id "
        "ORDER BY sold DESC, name LIMIT 5").fetchall()
    return render_template("admin/dashboard.html", stats=stats, revenue=revenue,
                           recent=recent, top=top)


@bp.route("/users")
@admin_required
def users():
    where, params, paging = _user_page()
    rows = get_db().execute(
        "SELECT u.id, u.username, u.email, u.role, u.credit, u.confirmed FROM users u "
        f"WHERE {where} ORDER BY u.id LIMIT ? OFFSET ?", params).fetchall()
    return render_template("admin/users.html", users=rows, **paging)


@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    if user_id == current_user()["id"]:
        flash("You cannot delete your own account.", "danger")
    else:
        db = get_db()
        target = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        if target:
            log_event(current_user()["username"], "admin_action", f"deleted user {target['username']}")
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
        target = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if target is None:
            abort(404)
        db.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        db.commit()
        log_event(current_user()["username"], "admin_action",
                  f"role of {target['username']} set to {role}")
        notify_security(target, f"Your account role is now {role}.")
        flash("Role updated.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/products", methods=["GET", "POST"])
@admin_required
def products():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        price = _int(request.form.get("price_cents"))
        if not name or price is None or not 0 <= price <= 100_000_00:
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
        if not code or len(code) > 32 or percent is None or not 1 <= percent <= 50:
            flash("Enter a code (max 32) and a percent from 1 to 50.", "danger")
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


# ------------------------------------------------------- access control
def _rule_from_form():
    start = _int(request.form.get("start_hour"))
    end = _int(request.form.get("end_hour"))
    days = "".join(sorted(set(d for d in request.form.getlist("days") if d in "0123456" and len(d) == 1)))
    if start is None or end is None or not 0 <= start <= 23 or not 1 <= end <= 24 or start == end:
        return None
    window_on = 1 if request.form.get("window_on") else 0
    if window_on and not days:
        return None
    return window_on, start, end, days or "0123456"


def _save_window(uid, rule):
    get_db().execute(
        "INSERT INTO access_rules (user_id, window_on, start_hour, end_hour, days) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET window_on = excluded.window_on, "
        "start_hour = excluded.start_hour, end_hour = excluded.end_hour, days = excluded.days",
        (uid, *rule))


@bp.route("/access")
@admin_required
def access():
    db = get_db()
    where, params, paging = _user_page()
    rows = db.execute(
        "SELECT u.id, u.username, u.role, COALESCE(a.disabled, 0) AS disabled, "
        "COALESCE(a.window_on, 0) AS window_on, COALESCE(a.start_hour, 8) AS start_hour, "
        "COALESCE(a.end_hour, 22) AS end_hour, COALESCE(a.days, '0123456') AS days, "
        "EXISTS(SELECT 1 FROM totp t WHERE t.user_id = u.id AND t.enabled = 1) AS has_totp, "
        "EXISTS(SELECT 1 FROM passkeys p WHERE p.user_id = u.id) AS has_passkey "
        "FROM users u LEFT JOIN access_rules a ON a.user_id = u.id "
        f"WHERE {where} ORDER BY u.id LIMIT ? OFFSET ?", params).fetchall()
    blocked = {r["id"] for r in rows if denial_reason(r["id"])}
    return render_template("admin/access.html", users=rows, blocked=blocked,
                           day_names=DAY_NAMES, now=now(), **paging)


@bp.route("/access/<int:user_id>", methods=["POST"])
@admin_required
def set_access(user_id):
    db = get_db()
    user = db.execute("SELECT id, username FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        abort(404)
    action = request.form.get("action")
    own = user_id == current_user()["id"]
    if action == "window" and own:
        flash("You cannot limit your own account. Ask another administrator.", "danger")
        return redirect(url_for("admin.access"))
    if action == "window":
        rule = _rule_from_form()
        if rule is None:
            flash("Choose two different hours and at least one day.", "danger")
            return redirect(url_for("admin.access"))
        _save_window(user_id, rule)
    elif action in ("disable", "enable") and not own:
        db.execute("INSERT INTO access_rules (user_id, disabled) VALUES (?, ?) "
                   "ON CONFLICT(user_id) DO UPDATE SET disabled = excluded.disabled",
                   (user_id, 1 if action == "disable" else 0))
    elif action == "reset_factors":
        notify_security(db.execute("SELECT email FROM users WHERE id = ?", (user_id,)).fetchone(),
                        "An administrator reset your second factors.")
        for table in ("totp", "passkeys", "home_locations", "typing_samples"):
            db.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
    elif action == "unlock":
        for prefix in ("code", "2fa", "stepup", "pwchange", "confirm"):
            db.execute("DELETE FROM login_failures WHERE key = ?", (f"{prefix}|{user_id}",))
        db.execute("DELETE FROM login_failures WHERE key LIKE ? ESCAPE '!'",
                   (user["username"].lower().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "|%",))
        db.execute("DELETE FROM login_failures WHERE key LIKE 'ip|%'")
    else:
        flash("Invalid action.", "danger")
        return redirect(url_for("admin.access"))
    db.commit()
    log_event(current_user()["username"], "admin_action", f"{action} on {user['username']}")
    flash(f"Updated {user['username']}.", "success")
    return redirect(url_for("admin.access"))


@bp.route("/access/bulk", methods=["POST"])
@admin_required
def bulk_access():
    rule = _rule_from_form()
    if rule is None:
        flash("Choose two different hours and at least one day.", "danger")
    else:
        db = get_db()
        for row in db.execute("SELECT id FROM users WHERE role = 'user'").fetchall():
            _save_window(row["id"], rule)
        db.commit()
        log_event(current_user()["username"], "admin_action", "access hours for all customers")
        flash("Access hours applied to all customers.", "success")
    return redirect(url_for("admin.access"))


@bp.route("/events")
@admin_required
def events():
    rows = get_db().execute("SELECT * FROM security_events ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("admin/events.html", events=rows)
