"""Joystash dashboard — a deliberately vulnerable Flask app for IAV (lab joystash-redis).

INTENTIONALLY VULNERABLE: logged-in sessions live in the session cache (Valkey, Redis protocol; the redis-py
client talks to it) as `session:<id>` -> JSON, and the dashboard believes whatever JSON it finds there
(CWE-345/CWE-565). Because the session cache accepts commands from
anyone on the network (no password, CWE-306), anyone can write a session that says `"role": "admin"`.

Patched control (variants/patched.yaml): the cache requires a password (JOY_REDIS_PASSWORD) and every session
value carries an HMAC signature made with a key generated at start-up (JOY_SESSION_SIGNING=hmac), so a session
the dashboard didn't sign is ignored.

Joystash, its arcades, machines and people are invented.
"""

import hashlib
import hmac
import json
import os
import re
import secrets

import redis
from flask import Flask, g, make_response, redirect, render_template, request, url_for

SESSION_COOKIE = "joy_session"
SESSION_TTL = 8 * 3600
SESSION_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
SIGN_SESSIONS = os.environ.get("JOY_SESSION_SIGNING", "none") == "hmac"
SIGNING_KEY = secrets.token_bytes(32)  # per start: restarting the dashboard signs everyone out

cache = redis.Redis(
    host=os.environ.get("JOY_CACHE_HOST", "cache"),
    port=6379,
    password=os.environ.get("JOY_REDIS_PASSWORD") or None,
    decode_responses=True,
    socket_timeout=3,
    socket_connect_timeout=3,
)
metrics = redis.Redis(
    host=os.environ.get("JOY_METRICS_HOST", "metrics"),
    port=6379,
    password=os.environ.get("JOY_METRICS_PASSWORD") or None,
    decode_responses=True,
    socket_timeout=2,
    socket_connect_timeout=2,
)

# The guest login is advertised on the sign-in page. The other accounts get random passwords at every start,
# so no credential in this repository works.
USERS = {
    "guest": {"name": "Guest Player", "role": "viewer", "password": "insert-coin"},
    "fenna.bakker": {"name": "Fenna Bakker", "role": "viewer", "password": secrets.token_urlsafe(18)},
    "admin": {"name": "Floor Manager", "role": "admin", "password": secrets.token_urlsafe(18)},
}


def load_admin_flag() -> str:
    path = os.environ.get("JOY_FLAG_FILE", "/tmp/joystash/admin-flag")
    try:
        with open(path, encoding="utf-8") as f:
            flag = f.read().strip()
        os.remove(path)  # from here on the flag lives only in this process's memory
    except FileNotFoundError:
        flag = "(no flag injected)"
    return flag


ADMIN_FLAG = load_admin_flag()

app = Flask(__name__)


def sign(data: dict) -> str:
    body = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(SIGNING_KEY, body, hashlib.sha256).hexdigest()


def create_session(username: str) -> str:
    account = USERS[username]
    data = {"user": username, "name": account["name"], "role": account["role"]}
    if SIGN_SESSIONS:
        data["sig"] = sign(data)
    sid = secrets.token_hex(16)
    cache.set(f"session:{sid}", json.dumps(data), ex=SESSION_TTL)
    return sid


def current_user() -> dict | None:
    if "user" not in g:
        g.user = None
        sid = request.cookies.get(SESSION_COOKIE, "")
        if SESSION_ID_RE.fullmatch(sid):
            raw = cache.get(f"session:{sid}")
            try:
                data = json.loads(raw) if raw else None
            except ValueError:
                data = None
            if isinstance(data, dict):
                if SIGN_SESSIONS:
                    sig = data.pop("sig", "")
                    if not (isinstance(sig, str) and hmac.compare_digest(sig, sign(data))):
                        data = None
                # VULNERABLE ON PURPOSE (no signing): whatever the session cache says, the dashboard believes.
                g.user = data
    return g.user


def count_view() -> int | None:
    try:
        return int(metrics.incr("metrics:dashboard:views"))
    except (redis.RedisError, ValueError):
        return None


@app.errorhandler(redis.RedisError)
def cache_down(_exc):
    return render_template("error.html", message="The session cache is not answering. Try again shortly."), 503


@app.get("/healthz")
def healthz():
    return "ok\n", 200, {"Content-Type": "text/plain"}


@app.get("/")
def index():
    machines = []
    for key in sorted(cache.scan_iter("machine:*", count=100)):
        info = cache.hgetall(key)
        if info:
            machines.append(info)
    board = cache.zrevrange("leaderboard:galaxy-grove", 0, 4, withscores=True)
    return render_template(
        "index.html",
        user=current_user(),
        machines=machines,
        board=[(name, int(score)) for name, score in board],
        motd=cache.get("joystash:config:motd"),
        views=count_view(),
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        account = USERS.get(username)
        if account and hmac.compare_digest(account["password"].encode(), password.encode()):
            resp = make_response(redirect(url_for("index")))
            resp.set_cookie(SESSION_COOKIE, create_session(username), max_age=SESSION_TTL,
                            httponly=True, samesite="Lax")
            return resp
        error = "Unknown player name or wrong password."
    return render_template("login.html", user=current_user(), error=error), (401 if error else 200)


@app.get("/admin")
def admin():
    user = current_user()
    if not user:
        return redirect(url_for("login"))
    if user.get("role") != "admin":
        return render_template("error.html", user=user, message="Floor managers only."), 403
    sessions = sum(1 for _ in cache.scan_iter("session:*", count=200))
    machines = sum(1 for _ in cache.scan_iter("machine:*", count=100))
    return render_template("admin.html", user=user, flag=ADMIN_FLAG, sessions=sessions, machines=machines)


@app.get("/logout")
def logout():
    sid = request.cookies.get(SESSION_COOKIE, "")
    if SESSION_ID_RE.fullmatch(sid):
        cache.delete(f"session:{sid}")
    resp = make_response(redirect(url_for("index")))
    resp.delete_cookie(SESSION_COOKIE)
    return resp


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, threaded=True)
