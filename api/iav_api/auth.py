"""Login without cookies (D0-4, architecture §9).

- First run: a one-time setup code is written to a 0600 file in the API's volume and shown by
  `iav setup-code`. It is never logged. Setting the password consumes it.
- Passwords: scrypt. Sessions: random 256-bit bearer tokens, stored as SHA-256, idle + absolute expiry.
- A global throttle slows password and setup-code guessing.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from datetime import timedelta

from .db import DB, iso, parse_iso, utcnow

USERNAME_RE = re.compile(r"^[a-z][a-z0-9._-]{1,31}$")
MIN_PASSWORD = 12
MAX_PASSWORD = 256
SESSION_IDLE = timedelta(hours=8)
SESSION_ABSOLUTE = timedelta(hours=24)
SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_LEN = 2**15, 8, 1, 32
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I


class AuthError(Exception):
    def __init__(self, status: int, detail: str, retry_after: int | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.retry_after = retry_after


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
                            dklen=SCRYPT_LEN, maxmem=64 * 1024 * 1024)
    b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${b64(salt)}${b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), n=int(n), r=int(r),
                                p=int(p), dklen=len(expected), maxmem=64 * 1024 * 1024)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalise_code(code: str) -> str:
    return re.sub(r"[\s-]", "", code).upper()


class Throttle:
    """After `free` consecutive failures, each attempt waits 2^(n-free) s (max 15 min)."""

    def __init__(self, free: int = 5, cap: int = 900, clock=time.monotonic) -> None:
        self.free, self.cap, self.clock = free, cap, clock
        self.failures = 0
        self.locked_until = 0.0
        self.lock = threading.Lock()

    def check(self) -> None:
        with self.lock:
            wait = self.locked_until - self.clock()
            if wait > 0:
                raise AuthError(429, "Too many attempts. Wait before trying again.", retry_after=int(wait) + 1)

    def failed(self) -> None:
        with self.lock:
            self.failures += 1
            if self.failures >= self.free:
                self.locked_until = self.clock() + min(2 ** (self.failures - self.free), self.cap)

    def succeeded(self) -> None:
        with self.lock:
            self.failures = 0
            self.locked_until = 0.0


class AuthService:
    def __init__(self, db: DB, code_path: str) -> None:
        self.db = db
        self.code_path = code_path
        self.throttle = Throttle()
        self._dummy_hash = hash_password(secrets.token_hex(16))  # for unknown usernames (equal timing)

    # --- first run -------------------------------------------------------------------------------------
    def setup_needed(self) -> bool:
        return self.db.one("SELECT 1 FROM users LIMIT 1") is None

    def ensure_setup_code(self) -> None:
        """Create a setup code if nobody has an account yet and no valid code file exists."""
        if not self.setup_needed():
            self._remove_code_file()
            self.db.set_setting("setup_code_sha256", None)
            return
        if self.db.get_setting("setup_code_sha256") and os.path.exists(self.code_path):
            return
        raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(16))
        pretty = "-".join(raw[i:i + 4] for i in range(0, 16, 4))
        tmp = self.code_path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(pretty + "\n")
        os.replace(tmp, self.code_path)
        self.db.set_setting("setup_code_sha256", _sha256(raw))

    def _remove_code_file(self) -> None:
        try:
            os.remove(self.code_path)
        except FileNotFoundError:
            pass

    def complete_setup(self, code: str, username: str, password: str) -> str:
        self.throttle.check()
        if not self.setup_needed():
            raise AuthError(409, "IAV is already set up. Sign in instead.")
        expected = self.db.get_setting("setup_code_sha256")
        if not expected or not hmac.compare_digest(_sha256(normalise_code(code)), expected):
            self.throttle.failed()
            self.db.audit(None, "setup.failed", "wrong setup code")
            raise AuthError(403, "That setup code isn't right. Run .\\iav.ps1 setup-code to show it.")
        self._check_new_credentials(username, password)
        with self.db.lock:
            if not self.setup_needed():
                raise AuthError(409, "IAV is already set up. Sign in instead.")
            self.db.execute("INSERT INTO users (username, pw_hash, created_at) VALUES (?, ?, ?)",
                            (username, hash_password(password), iso(utcnow())))
            self.db.set_setting("setup_code_sha256", None)
        self._remove_code_file()
        self.throttle.succeeded()
        self.db.audit(username, "setup.completed")
        return self._new_session(username)

    @staticmethod
    def _check_new_credentials(username: str, password: str) -> None:
        if not USERNAME_RE.fullmatch(username):
            raise AuthError(422, "Username: 2–32 characters, lowercase letters, digits, '.', '_' or '-', "
                                 "starting with a letter.")
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            raise AuthError(422, f"Password must be at least {MIN_PASSWORD} characters.")

    # --- sessions --------------------------------------------------------------------------------------
    def login(self, username: str, password: str) -> str:
        self.throttle.check()
        row = self.db.one("SELECT pw_hash FROM users WHERE username = ?", (username,))
        # One scrypt either way, so timing doesn't reveal which usernames exist.
        stored = row["pw_hash"] if row else self._dummy_hash
        if not verify_password(password, stored) or row is None:
            self.throttle.failed()
            self.db.audit(username if row else None, "login.failed")
            raise AuthError(401, "Wrong username or password.")
        self.throttle.succeeded()
        self.db.audit(username, "login")
        return self._new_session(username)

    def _new_session(self, username: str) -> str:
        user = self.db.one("SELECT id FROM users WHERE username = ?", (username,))
        token = secrets.token_urlsafe(32)
        now = utcnow()
        self.db.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, last_seen, expires_at) VALUES (?, ?, ?, ?, ?)",
            (_sha256(token), user["id"], iso(now), iso(now), iso(now + SESSION_ABSOLUTE)),
        )
        return token

    def session_user(self, token: str) -> str | None:
        if not token or len(token) > 128:
            return None
        return self.session_user_by_hash(_sha256(token))

    def session_user_by_hash(self, th: str, touch: bool = True) -> str | None:
        """The session's user if it is still valid. `touch=False` (event streams) doesn't extend idle expiry."""
        row = self.db.one(
            "SELECT s.last_seen, s.expires_at, u.username FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ?", (th,))
        if row is None:
            return None
        now = utcnow()
        if now >= parse_iso(row["expires_at"]) or now - parse_iso(row["last_seen"]) > SESSION_IDLE:
            self.db.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
            return None
        if touch:
            self.db.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?", (iso(now), th))
        return row["username"]

    def logout(self, token: str) -> None:
        self.db.execute("DELETE FROM sessions WHERE token_hash = ?", (_sha256(token),))
