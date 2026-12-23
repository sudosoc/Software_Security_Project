"""Simulated SMTP: outgoing emails are stored in the `emails` table and shown
at /outbox (there is no real mail server in the course environment)."""
from .db import get_db


def send_email(to_addr, subject, body):
    db = get_db()
    db.execute("INSERT INTO emails (to_addr, subject, body) VALUES (?, ?, ?)",
               (to_addr, subject, body))
    db.commit()


def notify_security(user, what):
    send_email(user["email"], "SecureShop security notice",
               f"{what} If this was not you, contact support.")
