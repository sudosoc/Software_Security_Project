"""Sample catalogue, customers, orders, reviews and tickets (all invented).

Applied once per database. The sample accounts get a random password that is never stored in
clear text, so nobody can sign in to them.
"""
import random
import secrets
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

# name, description, category, price in cents, picture shape
CATALOG = [
    ('Zero Day hoodie', 'Heavy cotton hoodie with a kangaroo pocket.', 'clothing', 4900, 'hoodie'),
    ('Red Team hoodie', 'Black hoodie for late engagements.', 'clothing', 5200, 'hoodie'),
    ('Blue Team hoodie', 'Warm, quiet and hard to get past.', 'clothing', 5200, 'hoodie'),
    ('Root Access tee', 'Soft tee, unisex fit.', 'clothing', 2200, 'tee'),
    ('Packet Capture tee', 'Printed with a three-way handshake.', 'clothing', 2400, 'tee'),
    ('404 Sleep Not Found tee', 'For the night shift.', 'clothing', 2100, 'tee'),
    ('SOC Night Shift tee', 'Breathable cotton.', 'clothing', 2300, 'tee'),
    ('Terminal cap', 'Curved brim, adjustable strap.', 'clothing', 1800, 'cap'),
    ('Firewall beanie cap', 'Keeps the cold on the outside.', 'clothing', 1600, 'cap'),
    ('Binary socks', 'Two pairs, one and zero.', 'clothing', 900, 'socks'),
    ('Kernel socks', 'Cushioned sole.', 'clothing', 1100, 'socks'),
    ('Field laptop backpack', 'Fits a 16 inch laptop and the charger.', 'clothing', 8900, 'bag'),
    ('Cable organiser pouch', 'Stops the knots.', 'clothing', 1900, 'bag'),
    ('Faraday pouch', 'Blocks radio signals to and from a phone.', 'clothing', 2600, 'bag'),
    ('FIDO2 security key', 'USB-A hardware key for two-step sign in.', 'electronics', 3500, 'key'),
    ('FIDO2 security key C', 'The same key with a USB-C plug.', 'electronics', 3900, 'key'),
    ('USB data blocker', 'Charge from any port without sharing data.', 'electronics', 1200, 'drive'),
    ('Encrypted flash drive 64 GB', 'Keypad protected storage.', 'electronics', 6400, 'drive'),
    ('Portable SSD 1 TB', 'Small, fast and shock resistant.', 'electronics', 10900, 'drive'),
    ('UART serial adapter', '3.3 V and 5 V, for board debugging.', 'electronics', 1400, 'board'),
    ('Logic analyser 8 channel', 'Decodes UART, SPI and I2C.', 'electronics', 2900, 'board'),
    ('Single board computer 8 GB', 'A small computer for the home lab.', 'electronics', 9500, 'board'),
    ('SPI flash programmer', 'Read and write firmware chips.', 'electronics', 2700, 'board'),
    ('Home lab router', 'Four ports and VLAN support.', 'electronics', 7400, 'router'),
    ('Travel router', 'A private network in your pocket.', 'electronics', 4600, 'router'),
    ('Managed switch 8 port', 'Port mirroring for traffic capture.', 'electronics', 5800, 'router'),
    ('Ethernet patch cable', 'Cat 6, 2 metres.', 'electronics', 700, 'cable'),
    ('HDMI 2.1 cable', 'Braided, 2 metres.', 'electronics', 1300, 'cable'),
    ('Console cable', 'USB to RJ45 for network gear.', 'electronics', 1500, 'cable'),
    ('Silent wireless mouse', 'Quiet clicks for the library.', 'electronics', 2500, 'mouse'),
    ('Precision wired mouse', 'Six buttons.', 'electronics', 3200, 'mouse'),
    ('Over-ear headphones', 'Closed back, long comfort.', 'electronics', 8400, 'headphones'),
    ('Noise cancelling headset', 'With a boom microphone.', 'electronics', 12900, 'headphones'),
    ('24 inch IPS monitor', '1080p with a slim frame.', 'electronics', 13900, 'monitor'),
    ('27 inch QHD monitor', 'More room for logs.', 'electronics', 24900, 'monitor'),
    ('Webcam cover, pack of 3', 'Thin sliding covers.', 'accessories', 500, 'cover'),
    ('Screen privacy filter 15 inch', 'Readable only from the front.', 'accessories', 2800, 'cover'),
    ('Laptop lock cable', 'Steel cable with a key lock.', 'accessories', 2000, 'cable'),
    ('Holographic sticker pack', 'Twenty stickers that catch the light.', 'accessories', 800, 'poster'),
    ('Hex dump poster', 'A2 print for the wall.', 'accessories', 1500, 'poster'),
    ('Network ports poster', 'Common ports at a glance.', 'accessories', 1500, 'poster'),
    ('Dot grid notebook', 'A5, 160 pages.', 'accessories', 1100, 'notebook'),
    ('Incident response notebook', 'Timeline pages for note taking.', 'accessories', 1400, 'notebook'),
    ('Waterproof field notebook', 'Writes in the rain.', 'accessories', 1600, 'notebook'),
    ('Tactical pen', 'Aluminium body, black ink.', 'accessories', 1700, 'pen'),
    ('Whiteboard marker set', 'Four colours.', 'accessories', 900, 'pen'),
    ('Desk lamp with USB', 'Warm and cool light.', 'home', 3400, 'lamp'),
    ('Monitor light bar', 'Lights the desk, not the screen.', 'home', 4200, 'lamp'),
    ('Insulated steel bottle', 'Keeps cold for 24 hours.', 'home', 2400, 'bottle'),
    ('Glass water bottle', 'With a silicone sleeve.', 'home', 1800, 'bottle'),
    ('Cold brew bottle', 'For the long capture-the-flag.', 'home', 2700, 'bottle'),
    ('Web Security Field Guide', 'A practical introduction to defending web apps.', 'books', 3900, 'book'),
    ('Network Defence Basics', 'Firewalls, segmentation and monitoring.', 'books', 3400, 'book'),
    ('Linux for Responders', 'Triage a live system step by step.', 'books', 4200, 'book'),
    ("The Log Reader's Handbook", 'From raw lines to a timeline.', 'books', 3600, 'book'),
    ('Cloud Detection Primer', 'Signals worth alerting on.', 'books', 4400, 'book'),
    ('Secure Coding in Python', 'Patterns that close common holes.', 'books', 4100, 'book'),
]

FIRST = ["Ahmed", "Mariam", "Youssef", "Salma", "Omar", "Nour", "Karim", "Habiba", "Mostafa",
         "Farida", "Hassan", "Jana", "Tarek", "Malak", "Sherif", "Rana", "Adam", "Laila",
         "Mahmoud", "Yasmin", "Ziad", "Aya", "Khaled", "Menna", "Amr", "Dina", "Daniel",
         "Sara", "Lucas", "Emma"]
LAST = ["Hassan", "Ibrahim", "Mahmoud", "Saleh", "Farouk", "Nabil", "Adel", "Samir", "Fathy",
        "Kamal", "Youssef", "Ashraf", "Gamal", "Sabry", "Haddad", "Mansour", "Lee", "Novak"]
CITIES = ["Cairo", "Giza", "Alexandria", "10th of Ramadan", "Mansoura", "Tanta", "Zagazig",
          "Ismailia", "Port Said", "Assiut"]
COMMENTS = {
    5: ["Exactly what I needed.", "Great quality, would buy again.", "Arrived fast and works well.",
        "Worth every cent."],
    4: ["Good, a little smaller than expected.", "Solid product for the price.",
        "Does the job. Packaging could be better."],
    3: ["It is fine, nothing special.", "Average. Works after some setup."],
    2: ["Not as described for me.", "Stopped feeling new very quickly."],
}
TICKETS = [
    ("Where is my order?", "My order has not arrived yet. Can you check it?",
     "It left the warehouse and should reach you within two days."),
    ("Wrong size", "I received a medium but ordered a large.",
     "Sorry about that. A replacement is on its way."),
    ("Invoice request", "Could you send me an invoice for my last order?",
     "The invoice has been sent to your email."),
    ("Coupon did not apply", "The coupon was refused at checkout.",
     "Coupons work once per account. This one was already used."),
    ("Question about warranty", "How long is the warranty on electronics?",
     "All electronics carry a one year warranty."),
]


def seed_demo(db, customers=60, orders=260):
    """Add the sample data if this database does not have it yet."""
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM seeds WHERE name = 'demo'").fetchone():
        db.rollback()
        return
    rng = random.Random(2026)
    now = datetime.now(timezone.utc).replace(microsecond=0)

    def past(days):
        when = now - timedelta(days=rng.random() * days, seconds=rng.randrange(3600))
        return when.strftime("%Y-%m-%d %H:%M:%S")

    have = {r[0] for r in db.execute("SELECT name FROM products")}
    db.executemany("INSERT INTO products (name, description, category, price) VALUES (?, ?, ?, ?)",
                   [item[:4] for item in CATALOG if item[0] not in have])
    products = db.execute("SELECT id, name, price FROM products WHERE active = 1").fetchall()

    password = generate_password_hash(secrets.token_urlsafe(32))
    people = []
    for first, last in rng.sample([(f, l) for f in FIRST for l in LAST], customers):
        username = f"{first}.{last}".lower()
        row = db.execute(
            "INSERT OR IGNORE INTO users (username, email, password_hash, role, credit, confirmed, "
            "full_name, address) VALUES (?, ?, ?, 'user', ?, ?, ?, ?)",
            (username, f"{username}@example.com", password, rng.randrange(0, 40000, 50),
             0 if rng.random() < 0.08 else 1, f"{first} {last}",
             f"{rng.randrange(1, 90)} Sample Street, {rng.choice(CITIES)}"))
        if row.rowcount:
            people.append(row.lastrowid)

    # The named test accounts get a short history too.
    named = [r[0] for r in db.execute("SELECT id FROM users WHERE username IN ('alice', 'carlos')")]
    buyers = named * 2 + [rng.choice(people) for _ in range(orders)] if people else []
    catalogue = [p for p in products if p[0] > 6]  # leave the first six for live demos
    bought = []
    for when, uid in sorted((past(120), uid) for uid in buyers):
        items = [(p, rng.choice((1, 1, 1, 2, 3))) for p in rng.sample(catalogue, rng.choice((1, 1, 2, 3)))]
        order_id = db.execute(
            "INSERT INTO orders (user_id, total, status, created_at) VALUES (?, ?, 'paid', ?)",
            (uid, sum(p[2] * qty for p, qty in items), when)).lastrowid
        db.executemany("INSERT INTO order_items (order_id, product_id, name, qty, unit_price) "
                       "VALUES (?, ?, ?, ?, ?)",
                       [(order_id, p[0], p[1], qty, p[2]) for p, qty in items])
        bought += [(uid, p[0], when) for p, _ in items]

    for uid, pid, when in bought:
        if uid not in named and rng.random() < 0.55:
            rating = rng.choices((5, 4, 3, 2), weights=(50, 30, 14, 6))[0]
            db.execute("INSERT OR IGNORE INTO reviews (product_id, user_id, rating, comment, created_at) "
                       "VALUES (?, ?, ?, ?, ?)", (pid, uid, rating, rng.choice(COMMENTS[rating]), when))

    for uid in people[:35]:
        for p in rng.sample(catalogue, rng.randrange(0, 4)):
            db.execute("INSERT OR IGNORE INTO wishlist (user_id, product_id) VALUES (?, ?)", (uid, p[0]))

    for index, uid in enumerate(people[:18]):
        subject, question, answer = TICKETS[index % len(TICKETS)]
        when, closed = past(30), index % 3 != 0
        ticket = db.execute("INSERT INTO tickets (user_id, subject, status, created_at) VALUES (?, ?, ?, ?)",
                            (uid, subject, "closed" if closed else "open", when)).lastrowid
        author = db.execute("SELECT username FROM users WHERE id = ?", (uid,)).fetchone()[0]
        replies = [(author, question)] + ([("admin", answer)] if closed else [])
        db.executemany("INSERT INTO ticket_messages (ticket_id, author, body, created_at) VALUES (?, ?, ?, ?)",
                       [(ticket, who, body, when) for who, body in replies])

    db.execute("INSERT INTO seeds (name) VALUES ('demo')")
    db.commit()
