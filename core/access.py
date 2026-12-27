"""Who may open the record, and how they prove it.

Passwords are kept as slow, salted hashes. Every user has a key of their own that signs the token their browser keeps;
changing the password, or signing out everywhere, changes the key and ends every token at once.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone

STAY_DAYS = 30
VISIT_DAYS = 0.5                     # not asked to stay: counted from the last use: long enough for a lost connection, a refresh or an update
INVITE_DAYS = 7
MIN_PASSWORD = 10
_N, _R, _P = 2 ** 14, 8, 1


class AccessError(Exception):
    """Refused. The message is for the reader."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_secret(text: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${hashlib.scrypt(text.encode(), salt=salt, n=_N, r=_R, p=_P).hex()}"


def check_secret(text: str, stored: str | None) -> bool:
    salt, _, want = (stored or "").partition("$")
    if not want:                            # spend the same time on a name that does not exist
        hashlib.scrypt(text.encode(), salt=b"0" * 16, n=_N, r=_R, p=_P)
        return False
    got = hashlib.scrypt(text.encode(), salt=bytes.fromhex(salt), n=_N, r=_R, p=_P).hex()
    return hmac.compare_digest(got, want)


def check_new_password(text: str) -> None:
    if len(text) < MIN_PASSWORD:
        raise AccessError(f"Use at least {MIN_PASSWORD} characters.")
    if len(set(text)) < 5:
        raise AccessError("That password is too simple.")


def clean_email(text: str) -> str:
    text = text.strip().lower()
    name, at, host = text.partition("@")
    if not (name and at and "." in host) or any(c.isspace() for c in text) or len(text) > 254:
        raise AccessError("Enter a full email address.")
    return text


class Guard:
    """Slows guessing. Counted for each name and for the whole server, whichever browser tries."""
    WINDOW, PER_NAME, OVERALL = 900, 6, 40

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._fails: list[tuple[float, str]] = []

    def allow(self, name: str) -> None:
        with self._lock:
            now = time.time()
            self._fails = [f for f in self._fails if now - f[0] < self.WINDOW]
            if sum(n == name for _, n in self._fails) >= self.PER_NAME or len(self._fails) >= self.OVERALL:
                raise AccessError("Too many wrong attempts. Try again in 15 minutes.")

    def failed(self, name: str) -> None:
        with self._lock:
            self._fails.append((time.time(), name))

    def passed(self, name: str) -> None:
        with self._lock:
            self._fails = [f for f in self._fails if f[1] != name]


def sign_in(con: sqlite3.Connection, guard: Guard, email: str, password: str) -> int:
    name = email.strip().lower()[:254]
    if not name or not password:
        raise AccessError("Enter your email and your password.")
    guard.allow(name)
    row = con.execute("SELECT id, password FROM user WHERE email=? AND active=1", (name,)).fetchone()
    if not check_secret(password, row["password"] if row else None):
        guard.failed(name)
        raise AccessError("The email or the password is not right.")
    guard.passed(name)
    return row["id"]


def _signature(con: sqlite3.Connection, user_id: int, until: int) -> str | None:
    row = con.execute("SELECT session_key FROM user WHERE id=? AND active=1", (user_id,)).fetchone()
    return hmac.new(row["session_key"].encode(), f"{user_id}.{until}".encode(), hashlib.sha256).hexdigest() if row else None


def session_mark(con: sqlite3.Connection, user_id: int) -> str | None:
    """What an open page remembers of a sign-in: it changes with the user's key, so ending every sign-in ends open pages too."""
    row = con.execute("SELECT session_key FROM user WHERE id=? AND active=1", (user_id,)).fetchone()
    return hashlib.sha256(row["session_key"].encode()).hexdigest() if row else None


def token(con: sqlite3.Connection, user_id: int, days: float = STAY_DAYS) -> str:
    until = int(time.time() + days * 86400)
    return f"{user_id}.{until}.{_signature(con, user_id, until)}"


def days_left(text: str) -> float:
    """Of a token that ``user_of`` found good."""
    return (int(text.split(".")[1]) - time.time()) / 86400


def user_of(con: sqlite3.Connection, text: str | None) -> int | None:
    """The user a browser's token belongs to, if it is genuine and still good."""
    parts = (text or "").split(".")
    if len(parts) != 3 or not all(p.isascii() and p.isdigit() and len(p) < 13 for p in parts[:2]):
        return None
    user_id, until = int(parts[0]), int(parts[1])
    want = _signature(con, user_id, until)
    good = want is not None and hmac.compare_digest(parts[2].encode(), want.encode())
    return user_id if good and time.time() < until else None


def new_code() -> str:
    """A one-time code that can be read out: no letters or digits that look alike."""
    letters = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(letters) for _ in range(4)) for _ in range(3))


def tidy_code(text: str) -> str:
    return "".join(c for c in text.upper() if c.isalnum())


def invite_fields() -> tuple[str, str, str]:
    """(the code to pass on, its hash, when it ends)"""
    code = new_code()
    return code, hash_secret(tidy_code(code)), (_now() + timedelta(days=INVITE_DAYS)).isoformat()


def accept_invite(con: sqlite3.Connection, guard: Guard, email: str, code: str) -> int:
    name = email.strip().lower()[:254]
    guard.allow(name)
    row = con.execute("SELECT id, invite, invite_until FROM user WHERE email=? AND active=1", (name,)).fetchone()
    good = check_secret(tidy_code(code), row["invite"] if row else None)
    if not good or datetime.fromisoformat(row["invite_until"]) < _now():
        guard.failed(name)
        raise AccessError("The email or the code is not right, or the code has ended.")
    guard.passed(name)
    return row["id"]
