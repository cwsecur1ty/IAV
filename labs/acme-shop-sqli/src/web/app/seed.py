"""Fictional seed data for Acme Shop. Every name, product and person here is invented."""

import hashlib
import os
import secrets
import sqlite3

PRODUCTS = [
    ("Lumen desk lamp", "Warm LED lamp with a weighted brass base.", 4800, "Home"),
    ("Fernwood plant stand", "Three-tier stand in oiled ash.", 6200, "Home"),
    ("Pocket field notebook", "48 dot-grid pages, pack of three.", 900, "Stationery"),
    ("Granite pour-over kettle", "1 litre, gooseneck spout, stovetop.", 3900, "Kitchen"),
    ("Harbour wool beanie", "Merino blend, one size.", 2400, "Apparel"),
    ("Tidewater travel mug", "Double-walled steel, 350 ml.", 2100, "Kitchen"),
    ("Orchard seed sampler", "Six heirloom vegetable varieties.", 1500, "Garden"),
    ("Copperline cable ties", "Reusable ties, bag of twenty.", 700, "Stationery"),
]

# (username, display name, role). Passwords are random per start, so no credential works twice.
STAFF = [
    ("admin", "Store Administrator", "admin"),
    ("mara.quill", "Mara Quill", "staff"),
    ("theo.lindqvist", "Theo Lindqvist", "staff"),
    ("ines.okafor", "Ines Okafor", "staff"),
]


def password_hash(password: str) -> str:
    # Deliberately weak and unsalted: this is a training lab, and the vuln is the query, not the hash.
    return hashlib.sha256(password.encode()).hexdigest()


def build_database(path: str, flag: str | None) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, description TEXT,
                               price_cents INTEGER, category TEXT);
        CREATE TABLE staff (id INTEGER PRIMARY KEY, username TEXT UNIQUE, display_name TEXT,
                            role TEXT, password_hash TEXT);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        """
    )
    db.executemany(
        "INSERT INTO products (name, description, price_cents, category) VALUES (?, ?, ?, ?)", PRODUCTS
    )
    db.executemany(
        "INSERT INTO staff (username, display_name, role, password_hash) VALUES (?, ?, ?, ?)",
        [(u, d, r, password_hash(secrets.token_hex(24))) for u, d, r in STAFF],
    )
    db.execute(
        "INSERT INTO settings (key, value) VALUES ('admin_flag', ?)",
        (flag if flag else "(no flag injected - per-instance flags arrive in IAV slice 1B)",),
    )
    db.commit()
    db.close()
