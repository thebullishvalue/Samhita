"""Where the family's record lives: one SQLite file in a private GitHub repository.

Streamlit Community Cloud keeps no files, so the app holds the record in memory and the repository holds it for good.

A save is a function that changes a database. It is applied to a copy; the copy is sent to the repository; only when the
repository has taken it does the copy become the record. So a save is either stored or it did not happen, and the person
who made it is told which. If the stored file changed meanwhile (a second server during a redeploy), the newer file is
fetched and the same function applied to that: two saves at once lose nothing.
"""

from __future__ import annotations

import base64
import hashlib
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import requests

API = "https://api.github.com"
_TIMEOUT = 25
T = TypeVar("T")


class StoreError(Exception):
    """The store could not be read or written. The message is for the reader."""


class StoreConflict(StoreError):
    """The stored file is not the one this save began from."""


def blob_sha(data: bytes) -> str:
    """Git's own name for a file with this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


@dataclass
class GitHubStore:
    repo: str                           # "owner/name"; must be private
    token: str = field(repr=False)      # for this repository alone, Contents: read and write
    path: str = "ledger.db"
    http: Any = field(default=requests, repr=False)

    def _call(self, method: str, url: str, accept: str = "application/vnd.github+json", **kw) -> Any:
        try:
            return self.http.request(method, f"{API}/repos/{self.repo}{url}", timeout=_TIMEOUT, headers={
                "Authorization": f"Bearer {self.token}", "Accept": accept,
                "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "samhita"}, **kw)
        except requests.RequestException as e:
            raise StoreError("The private store could not be reached.") from e

    def check(self) -> None:
        """Refuse a store that is not private: the record holds a family's money."""
        r = self._call("GET", "")
        if r.status_code in (401, 403, 404):
            raise StoreError("The private store refused the key, or the key does not cover it. Keys run out: the owner makes a new one on GitHub and puts it in the app's secrets.")
        if r.status_code != 200:
            raise StoreError(f"The private store answered with an error ({r.status_code}). Try again in a minute.")
        if not r.json().get("private"):
            raise StoreError("The store's repository is public. Make it private, then start again.")

    def fetch(self, ref: str | None = None) -> bytes | None:
        """The stored file, or None when nothing has been stored yet."""
        r = self._call("GET", f"/contents/{self.path}", "application/vnd.github.raw", params={"ref": ref} if ref else None)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise StoreError(f"The private store answered with an error ({r.status_code}). Try again in a minute.")
        return r.content

    def put(self, data: bytes, before: bytes | None, message: str) -> None:
        body = {"message": message, "content": base64.b64encode(data).decode("ascii")}
        if before is not None:
            body["sha"] = blob_sha(before)
        try:
            r = self._call("PUT", f"/contents/{self.path}", json=body)
        except StoreError:
            if self.fetch() == data:            # it was stored, and only the answer was lost
                return
            raise
        if r.status_code in (409, 422):
            raise StoreConflict("The record changed elsewhere.")
        if r.status_code not in (200, 201):
            if r.status_code in (401, 403, 404):
                raise StoreError("The private store refused the key, so nothing was saved. Keys run out: the owner makes a new one on GitHub and puts it in the app's secrets.")
            raise StoreError(f"The private store answered with an error ({r.status_code}). Nothing was saved. Try again in a minute.")

    def versions(self, limit: int = 30) -> list[dict]:
        r = self._call("GET", "/commits", params={"path": self.path, "per_page": limit})
        if r.status_code != 200:
            return []
        return [{"ref": c["sha"], "at": c["commit"]["committer"]["date"], "what": c["commit"]["message"]} for c in r.json()]


@dataclass
class FileStore:
    """A file on this computer, for development and tests."""
    file: Path

    def check(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)

    def fetch(self, ref: str | None = None) -> bytes | None:
        return self.file.read_bytes() if self.file.exists() else None

    def put(self, data: bytes, before: bytes | None, message: str) -> None:
        if self.fetch() != before:
            raise StoreConflict("The record changed elsewhere.")
        self.file.write_bytes(data)

    def versions(self, limit: int = 30) -> list[dict]:
        return []


def _open(data: bytes | None) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
    if data:
        source = sqlite3.connect(":memory:")
        source.deserialize(data)
        source.backup(con)              # a copy this connection owns, free to grow
        source.close()
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _whole(data: bytes | None) -> bytes | None:
    """The stored file, looked through before it becomes the record: what is damaged would be written back by the next save."""
    if data is None:
        return None
    good = False
    if data:
        con = sqlite3.connect(":memory:")
        try:
            con.deserialize(data)
            good = con.execute("PRAGMA integrity_check(1)").fetchone()[0] == "ok"
        except sqlite3.Error:
            pass
        finally:
            con.close()
    if not good:
        raise StoreError("The stored record came damaged or incomplete, so it was not opened and nothing was changed. Try again in a minute. If it stays so, bring back an "
                         "earlier version of the file from the private repository's history.")
    return data


class _Answer:
    """The rows of a query, all read already. It is gone through once, as a cursor is."""

    def __init__(self, rows: list[sqlite3.Row]):
        self._left = iter(rows)

    def __iter__(self):
        return self._left

    def fetchone(self) -> sqlite3.Row | None:
        return next(self._left, None)

    def fetchall(self) -> list[sqlite3.Row]:
        return list(self._left)


class Reader:
    """The open record, for reading by many screens at once. SQLite gives two threads that ask one connection the same thing the same
    statement, and each spoils the other's answer; so a question is asked and its whole answer read before the next one's turn."""

    def __init__(self, con: sqlite3.Connection):
        self._con, self._turn = con, threading.Lock()

    def execute(self, sql: str, args: tuple | list = ()) -> _Answer:
        with self._turn:
            return _Answer(self._con.execute(sql, args).fetchall())

    def serialize(self) -> bytes:
        with self._turn:
            return self._con.serialize()


class Record:
    """The record in memory and its link to the store. One for the whole server."""

    def __init__(self, store: GitHubStore | FileStore, migrate: Callable[[sqlite3.Connection], None]):
        self.store = store
        self._migrate = migrate
        self.saving = threading.RLock()
        self._data: bytes | None = None
        self._con: Reader | None = None
        self.version = 0                # changes with every save; what was worked out from the record is kept by it
        self.memo: dict = {}
        self.waiting: list[tuple] = []          # small notes that go in with the next save
        self._closed = False

    def open(self) -> None:
        """Load the stored record. On failure nothing is opened, so an empty record can never replace the real one."""
        if self._con is not None:       # no page waits for another's save
            return
        with self.saving:
            if self._con is None:
                self.store.check()
                self._publish(_whole(self.store.fetch()))

    def close(self) -> list[tuple]:
        """No more saves here: the app was updated, and another opens the record. One under way is let end, so that what is opened next has it.
        Returns the notes that still wait."""
        with self.saving:
            self._closed = True
            return self.waiting

    def _publish(self, data: bytes | None) -> None:
        con = _open(data)
        self._migrate(con)              # on the copy in memory; stored with the next save
        con.execute("PRAGMA query_only=ON")
        self._data, self._con = data, Reader(con)
        self.version += 1
        self.memo = {}

    @property
    def con(self) -> Reader:
        """For reading only."""
        if self._con is None:
            raise StoreError("The record is not open.")
        return self._con

    def save(self, change: Callable[[sqlite3.Connection], T], message: str) -> T:
        """Apply ``change`` and store the result. If this raises, nothing was saved."""
        with self.saving:
            if self._closed:
                raise StoreError("Samhita was updated a moment ago. Nothing was saved. Reload the page and do it again.")
            for _ in range(4):
                con = _open(self._data)
                self._migrate(con)
                con.execute("BEGIN")
                try:
                    result = change(con)
                    con.execute("COMMIT")
                except BaseException:
                    con.close()
                    raise
                data = con.serialize()
                con.close()
                try:
                    self.store.put(data, self._data, message)
                except StoreConflict:
                    now = self.store.fetch()
                    if now is None and self._data is not None:      # never open an empty record in the place of a real one
                        raise StoreError("The stored record is no longer where it was. Nothing was saved. Check the private repository.") from None
                    self._publish(_whole(now))
                    continue
                self._publish(data)
                return result
            raise StoreError("The record is being changed elsewhere. Nothing was saved. Try again.")

    def restore(self, ref: str, message: str, keep: Callable[[sqlite3.Connection], T],
                after: Callable[[sqlite3.Connection, T], None]) -> None:
        """Bring back an earlier version, as a new save. The one it replaces stays in the history. ``keep`` reads from the present
        record what ``after`` puts into the earlier one."""
        old = _whole(self.store.fetch(ref))
        if not old:
            raise StoreError("That version could not be read.")

        def swap(con: sqlite3.Connection) -> None:
            kept = keep(con)
            con.execute("COMMIT")
            earlier = _open(old)
            earlier.backup(con)
            earlier.close()
            self._migrate(con)
            con.execute("BEGIN")
            after(con, kept)

        self.save(swap, message)

    def copy(self) -> bytes:
        return self.con.serialize()
