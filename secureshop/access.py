"""Account access rules, security log, location check and typing rhythm."""
import math
import statistics
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app, request

from .db import get_db

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
TYPING_MIN_SAMPLES = 5
TYPING_THRESHOLD = 3.0


def now():
    return datetime.now(ZoneInfo(current_app.config["APP_TZ"]))


def log_event(username, kind, detail=""):
    db = get_db()
    db.execute("INSERT INTO security_events (user_id, username, kind, detail, at) "
               "VALUES ((SELECT id FROM users WHERE username = ?), ?, ?, ?, ?)",
               (username[:40], username[:40], kind, detail[:200], now().strftime("%Y-%m-%d %H:%M:%S")))
    db.execute("DELETE FROM security_events WHERE id <= (SELECT MAX(id) FROM security_events) - 2000")
    db.commit()


def window_allows(rule, moment):
    """True when `moment` is inside the rule's hours and days. 22 to 6 runs overnight."""
    start, end, hour = rule["start_hour"], rule["end_hour"], moment.hour
    inside = start <= hour < end if start < end else hour >= start or hour < end
    day = moment.weekday()
    if start >= end and hour < end:
        day = (day - 1) % 7  # the window opened yesterday
    return inside and str(day) in rule["days"]


def denial_reason(uid):
    rule = get_db().execute("SELECT * FROM access_rules WHERE user_id = ?", (uid,)).fetchone()
    if rule is None:
        return None
    if rule["disabled"]:
        return "This account has been disabled by an administrator."
    if rule["window_on"] and not window_allows(rule, now()):
        return (f"This account can only be used from {rule['start_hour']:02d}:00 "
                f"to {rule['end_hour']:02d}:00 on its allowed days.")
    return None


def _number(value, low, high):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and low <= x <= high else None


def read_signals(form):
    """Location and typing timings sent by the login page. All optional."""
    return {"lat": _number(form.get("lat"), -90, 90), "lng": _number(form.get("lng"), -180, 180),
            "gap": _number(form.get("gap"), 1, 5000), "dwell": _number(form.get("dwell"), 1, 2000)}


def distance_km(a_lat, a_lng, b_lat, b_lng):
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b_lng - a_lng) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


def typing_score(samples, gap, dwell):
    """Average z-score against earlier trusted logins, or None while still learning."""
    if len(samples) < TYPING_MIN_SAMPLES:
        return None
    scores = []
    for key, value in (("gap", gap), ("dwell", dwell)):
        past = [s[key] for s in samples]
        mean = statistics.fmean(past)
        std = max(statistics.pstdev(past), mean * 0.15, 10.0)
        scores.append(abs(value - mean) / std)
    return sum(scores) / len(scores)


def check_signals(user, signals):
    """Warnings only: they never block a sign-in."""
    db = get_db()
    warnings = []
    home = db.execute("SELECT lat, lng FROM home_locations WHERE user_id = ?",
                      (user["id"],)).fetchone()
    if home:
        if signals.get("lat") is None or signals.get("lng") is None:
            log_event(user["username"], "location_unknown", "location was not shared")
        else:
            km = distance_km(home["lat"], home["lng"], signals["lat"], signals["lng"])
            if km > current_app.config["HOME_RADIUS_KM"]:
                log_event(user["username"], "location_warning", f"{km:.0f} km from home")
                warnings.append(f"This sign-in is {km:.0f} km from your saved home location.")
    if signals.get("gap") is not None and signals.get("dwell") is not None:
        samples = db.execute("SELECT gap, dwell FROM typing_samples WHERE user_id = ? "
                             "ORDER BY id DESC LIMIT 20", (user["id"],)).fetchall()
        score = typing_score(samples, signals["gap"], signals["dwell"])
        if score is not None and score > TYPING_THRESHOLD:
            log_event(user["username"], "typing_warning",
                      f"score {score:.1f} from {request.remote_addr}")
        else:
            # Learn only from sign-ins that passed both factors and look usual.
            db.execute("INSERT INTO typing_samples (user_id, gap, dwell) VALUES (?, ?, ?)",
                       (user["id"], signals["gap"], signals["dwell"]))
            db.commit()
    return warnings
