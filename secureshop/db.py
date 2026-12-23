import os
import time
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

# NEWCUST5 is shown on the site; the newsletter creates one code per address.
SEED_COUPONS = [("NEWCUST5", 5)]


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


def migrate_db():
    """Upgrade a database created by the previous version, keeping its data."""
    db = get_db()
    cols = [r["name"] for r in db.execute("PRAGMA table_info(coupons)")]
    if "owner_email" not in cols:
        db.executescript("""
            ALTER TABLE coupons ADD COLUMN owner_email TEXT;
            UPDATE coupons SET active = 0 WHERE code = 'SIGNUP30';
            DELETE FROM cart_coupons;
            DELETE FROM cart_items;
            DROP TABLE mfa_codes;
            CREATE TABLE mfa_codes (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                code TEXT NOT NULL, expires_at REAL NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS coupon_redemptions (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                code TEXT NOT NULL, PRIMARY KEY (user_id, code));
            CREATE TABLE IF NOT EXISTS login_failures (key TEXT NOT NULL, at REAL NOT NULL);
        """)
        db.commit()


def add_extra_tables():
    with current_app.open_resource("extras.sql") as f:
        get_db().executescript(f.read().decode("utf-8"))


def add_session_version():
    db = get_db()
    if "session_version" not in [r["name"] for r in db.execute("PRAGMA table_info(users)")]:
        db.execute("ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0")
        db.commit()


def add_confirmation_expiry():
    db = get_db()
    if "expires_at" not in [r["name"] for r in db.execute("PRAGMA table_info(confirmations)")]:
        db.execute("ALTER TABLE confirmations ADD COLUMN expires_at REAL NOT NULL DEFAULT 0")
        db.execute("UPDATE confirmations SET expires_at = ?", (time.time() + 86400,))
        db.commit()


def ensure_db(app):
    path = app.config["DATABASE"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with app.app_context():
        if not os.path.exists(path):
            init_db()
        else:
            migrate_db()
        add_extra_tables()
        add_session_version()
        add_confirmation_expiry()
        if app.config["DEMO_DATA"]:
            from .demo_data import seed_demo
            seed_demo(get_db())
