"""Acme Shop — a deliberately vulnerable storefront for IAV (lab acme-shop-sqli).

INTENTIONALLY VULNERABLE: the staff login concatenates user input into SQL (CWE-89) when
IAV_VARIANT=vulnerable. The patched control (IAV_VARIANT=patched) uses bound parameters. Decoys that must
*not* be reported: /search (bound parameters) and the login form's CSRF protection (valid token).
"""

import os
import secrets
import sqlite3

from flask import Flask, abort, g, redirect, render_template, request, session, url_for

from seed import password_hash

VARIANT = os.environ.get("IAV_VARIANT", "vulnerable")
DB_PATH = os.environ.get("ACME_DB", "/tmp/acme/shop.db")

app = Flask(__name__)
app.secret_key = secrets.token_bytes(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.get("/healthz")
def healthz():
    return "ok\n", 200, {"Content-Type": "text/plain"}


@app.get("/")
def index():
    products = db().execute("SELECT name, description, price_cents, category FROM products").fetchall()
    return render_template("index.html", products=products, user=session.get("user"))


@app.get("/search")
def search():
    # Decoy (mustNotReport): same table, bound parameters.
    q = request.args.get("q", "")
    rows = db().execute(
        "SELECT name, description, price_cents, category FROM products WHERE name LIKE ? OR category LIKE ?",
        (f"%{q}%", f"%{q}%"),
    ).fetchall()
    return render_template("index.html", products=rows, query=q, user=session.get("user"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("csrf") != session.get("csrf"):
            abort(400, "Invalid CSRF token")
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        try:
            row = find_staff(username, password)
        except sqlite3.Error as exc:
            row = None
            error = f"Database error: {exc}"
        if row is not None:
            session["user"] = {"username": row["username"], "name": row["display_name"], "role": row["role"]}
            return redirect(url_for("admin"))
        error = error or "Invalid username or password."
    return render_template("login.html", error=error), (401 if error else 200)


def find_staff(username: str, password: str):
    hashed = password_hash(password)
    if VARIANT == "patched":
        return db().execute(
            "SELECT username, display_name, role FROM staff WHERE username = ? AND password_hash = ?",
            (username, hashed),
        ).fetchone()
    # VULNERABLE ON PURPOSE (CWE-89): user input concatenated into the query.
    query = (
        "SELECT username, display_name, role FROM staff "
        f"WHERE username = '{username}' AND password_hash = '{hashed}'"
    )
    return db().execute(query).fetchone()


@app.get("/admin")
def admin():
    user = session.get("user")
    if not user:
        return redirect(url_for("login"))
    if user.get("role") != "admin":
        abort(403, "Admins only")
    flag = db().execute("SELECT value FROM settings WHERE key = 'admin_flag'").fetchone()["value"]
    staff = db().execute("SELECT username, display_name, role FROM staff ORDER BY id").fetchall()
    count = db().execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
    return render_template("admin.html", user=user, flag=flag, staff=staff, product_count=count)


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, threaded=True)
