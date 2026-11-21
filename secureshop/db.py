import os
import sqlite3

from flask import current_app, g
from werkzeug.security import generate_password_hash

# TEST accounts (also in README).
SEED_USERS = [
    ("admin", "admin@secureshop.com", "Admin#Demo-2026", "admin", 100000),
    ("alice", "alice@example.com", "alice-pass-2026", "user", 10000),
    ("carlos", "carlos@example.com", "carlos-pass-2026", "user", 10000),
]

SEED_PRODUCTS = [
    ("Lightweight l33t leather jacket", "Very rare, very expensive.", "clothing", 133700),
    ("Cotton T-shirt", "Plain and comfortable.", "clothing", 1999),
    ("Sticker pack", "Ten laptop stickers.", "accessories", 499),
    ("Mechanical keyboard", "Tactile switches.", "electronics", 7900),
    ("USB-C cable", "1 metre, braided.", "electronics", 899),
    ("Coffee mug", "Holds 350 ml of debugging fuel.", "home", 1299),
]

# NEWCUST5 is shown on the site; SIGNUP30 is emailed by the newsletter.
SEED_COUPONS = [("NEWCUST5", 5), ("SIGNUP30", 30)]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))
    for username, email, password, role, credit in SEED_USERS:
        db.execute(
            "INSERT INTO users (username, email, password_hash, role, credit, confirmed) "
            "VALUES (?, ?, ?, ?, ?, 1)",
            (username, email, generate_password_hash(password), role, credit))
    db.executemany(
        "INSERT INTO products (name, description, category, price) VALUES (?, ?, ?, ?)",
        SEED_PRODUCTS)
    db.executemany("INSERT INTO coupons (code, percent) VALUES (?, ?)", SEED_COUPONS)
    db.commit()


def ensure_db(app):
    path = app.config["DATABASE"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with app.app_context():
            init_db()
