import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret")
    DATABASE = os.environ.get("DATABASE")  # default: instance/secureshop.db
    # Users registering with an email on this domain become staff (admin).
    STAFF_EMAIL_DOMAIN = "@secureshop.com"
