"""Reviews, wishlist and support tickets."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .auth import current_user, login_required
from .db import get_db
from .security import throttle

bp = Blueprint("community", __name__)

MAX_OPEN_TICKETS = 5


def _product_or_404(product_id):
    p = get_db().execute("SELECT * FROM products WHERE id = ? AND active = 1",
                         (product_id,)).fetchone()
    if p is None:
        abort(404)
    return p


def has_bought(uid, product_id):
    return get_db().execute(
        "SELECT 1 FROM order_items i JOIN orders o ON o.id = i.order_id "
        "WHERE o.user_id = ? AND i.product_id = ? AND o.status = 'paid'",
        (uid, product_id)).fetchone() is not None


@bp.route("/product/<int:product_id>/review", methods=["POST"])
@login_required
def add_review(product_id):
    _product_or_404(product_id)
    uid = current_user()["id"]
    rating = request.form.get("rating", "")
    comment = request.form.get("comment", "").strip()[:500]
    if not has_bought(uid, product_id):
        abort(403)
    if rating not in ("1", "2", "3", "4", "5"):
        flash("Choose a rating from 1 to 5.", "danger")
    else:
        db = get_db()
        db.execute(
            "INSERT INTO reviews (product_id, user_id, rating, comment) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(product_id, user_id) DO UPDATE SET rating = excluded.rating, "
            "comment = excluded.comment", (product_id, uid, int(rating), comment))
        db.commit()
        flash("Your review was saved.", "success")
    return redirect(url_for("shop.product", product_id=product_id))


@bp.route("/wishlist")
@login_required
def wishlist():
    products = get_db().execute(
        "SELECT p.* FROM wishlist w JOIN products p ON p.id = w.product_id "
        "WHERE w.user_id = ? AND p.active = 1 ORDER BY p.name",
        (current_user()["id"],)).fetchall()
    return render_template("wishlist.html", products=products)


@bp.route("/wishlist/<int:product_id>/toggle", methods=["POST"])
@login_required
def toggle_wishlist(product_id):
    _product_or_404(product_id)
    uid = current_user()["id"]
    db = get_db()
    removed = db.execute("DELETE FROM wishlist WHERE user_id = ? AND product_id = ?",
                         (uid, product_id)).rowcount
    if not removed:
        db.execute("INSERT INTO wishlist (user_id, product_id) VALUES (?, ?)", (uid, product_id))
    db.commit()
    flash("Removed from your wishlist." if removed else "Saved to your wishlist.", "success")
    return redirect(url_for("shop.product", product_id=product_id))


@bp.route("/support", methods=["GET", "POST"])
@login_required
def support():
    user = current_user()
    db = get_db()
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()[:100]
        body = request.form.get("body", "").strip()[:2000]
        open_count = db.execute(
            "SELECT COUNT(*) AS n FROM tickets WHERE user_id = ? AND status = 'open'",
            (user["id"],)).fetchone()["n"]
        if not subject or not body:
            flash("Enter a subject and a message.", "danger")
        elif open_count >= MAX_OPEN_TICKETS:
            flash("You have too many open tickets.", "warning")
        else:
            tid = db.execute("INSERT INTO tickets (user_id, subject) VALUES (?, ?)",
                             (user["id"], subject)).lastrowid
            db.execute("INSERT INTO ticket_messages (ticket_id, author, body) VALUES (?, ?, ?)",
                       (tid, user["username"], body))
            db.commit()
            return redirect(url_for("community.ticket", ticket_id=tid))
        return redirect(url_for("community.support"))
    if user["role"] == "admin":
        rows = db.execute("SELECT t.*, u.username FROM tickets t JOIN users u ON u.id = t.user_id "
                          "ORDER BY t.status DESC, t.id DESC").fetchall()
    else:
        rows = db.execute("SELECT t.*, u.username FROM tickets t JOIN users u ON u.id = t.user_id "
                          "WHERE t.user_id = ? ORDER BY t.id DESC", (user["id"],)).fetchall()
    return render_template("support.html", tickets=rows)


def _ticket_or_404(ticket_id):
    """Only the owner or an admin may see a ticket."""
    user = current_user()
    t = get_db().execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
    if t is None or (t["user_id"] != user["id"] and user["role"] != "admin"):
        abort(404)
    return t


@bp.route("/support/<int:ticket_id>", methods=["GET", "POST"])
@login_required
def ticket(ticket_id):
    t = _ticket_or_404(ticket_id)
    db = get_db()
    if request.method == "POST":
        body = request.form.get("body", "").strip()[:2000]
        count = db.execute("SELECT COUNT(*) AS n FROM ticket_messages WHERE ticket_id = ?",
                           (ticket_id,)).fetchone()["n"]
        if (body and t["status"] == "open" and count < 100
                and not throttle(f"reply|{current_user()['id']}", 20)):
            db.execute("INSERT INTO ticket_messages (ticket_id, author, body) VALUES (?, ?, ?)",
                       (ticket_id, current_user()["username"], body))
            db.commit()
        return redirect(url_for("community.ticket", ticket_id=ticket_id))
    messages = db.execute("SELECT * FROM ticket_messages WHERE ticket_id = ? ORDER BY id",
                          (ticket_id,)).fetchall()
    return render_template("ticket.html", ticket=t, messages=messages)


@bp.route("/support/<int:ticket_id>/close", methods=["POST"])
@login_required
def close_ticket(ticket_id):
    _ticket_or_404(ticket_id)
    db = get_db()
    db.execute("UPDATE tickets SET status = 'closed' WHERE id = ?", (ticket_id,))
    db.commit()
    return redirect(url_for("community.ticket", ticket_id=ticket_id))
