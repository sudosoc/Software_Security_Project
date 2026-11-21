import os

from flask import Flask, render_template, session

from .config import Config
from .db import close_db, ensure_db, get_db


def money(cents):
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    return f"{sign}${cents // 100:,}.{cents % 100:02d}"


def create_app(overrides=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    if not app.config.get("DATABASE"):
        app.config["DATABASE"] = os.path.join(app.instance_path, "secureshop.db")

    app.teardown_appcontext(close_db)
    ensure_db(app)

    from . import account, admin, auth, shop
    app.register_blueprint(auth.bp)
    app.register_blueprint(shop.bp)
    app.register_blueprint(account.bp)
    app.register_blueprint(admin.bp)

    @app.context_processor
    def inject_globals():
        user, cart_count = None, 0
        uid = session.get("user_id")
        if uid:
            db = get_db()
            user = db.execute(
                "SELECT id, username, role, credit FROM users WHERE id = ?", (uid,)
            ).fetchone()
            if user:
                cart_count = db.execute(
                    "SELECT COALESCE(SUM(qty), 0) AS n FROM cart_items WHERE user_id = ?",
                    (uid,)).fetchone()["n"]
        return {"current_user": user, "cart_count": cart_count, "money": money}

    for code, msg in ((403, "You are not allowed to do that."),
                      (404, "We could not find that page."),
                      (500, "Something went wrong on our side.")):
        app.register_error_handler(
            code, lambda e, code=code, msg=msg: (
                render_template("error.html", code=code, message=msg), code))
    return app
