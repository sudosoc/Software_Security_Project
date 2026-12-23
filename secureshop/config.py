import os
import secrets


class Config:
    # No default key in the code: use the environment, or a random key for this run.
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    DATABASE = os.environ.get("DATABASE")  # default: instance/secureshop.db

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # SESSION_COOKIE_SECURE = True  # enable when served over HTTPS
    # Sample catalogue and customers, so the shop looks lived in. SEED_DEMO=0 turns it off.
    DEMO_DATA = os.environ.get("SEED_DEMO", "1") != "0"
    APP_TZ = os.environ.get("APP_TZ", "Africa/Cairo")  # used by the access hours
    HOME_RADIUS_KM = 50
    # Behind Docker every client can share one address, so this is deliberately wide.
    LOGIN_IP_LIMIT = 100
    PERMANENT_SESSION_LIFETIME = 30 * 60  # idle timeout in seconds
    MAX_CONTENT_LENGTH = 64 * 1024
    TRUSTED_HOSTS = ["127.0.0.1", "localhost"]
