"""The store loses nothing and never opens empty by mistake; sign-in gives nothing away."""

import sqlite3
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import access  # noqa: E402
from core.schema import NewerRecord, migrate  # noqa: E402
from core.store import FileStore, GitHubStore, Record, StoreConflict, StoreError, blob_sha  # noqa: E402


class Memory:
    """A store with the same rule as GitHub: a save must name the file it began from."""

    def __init__(self):
        self.files, self.down, self.lock = [], False, threading.Lock()

    def check(self):
        if self.down:
            raise StoreError("down")

    def fetch(self, ref=None):
        self.check()
        return self.files[int(ref)] if ref is not None else self.files[-1] if self.files else None

    def put(self, data, before, message):
        self.check()
        with self.lock:
            if (self.files[-1] if self.files else None) != before:
                raise StoreConflict("moved")
            self.files.append(data)

    def versions(self, limit=30):
        return []


def add(name):
    return lambda con: con.execute("INSERT INTO family (name) VALUES (?)", (name,)).lastrowid


def names(rec):
    return sorted(r["name"] for r in rec.con.execute("SELECT name FROM family"))


def opened(store):
    rec = Record(store, migrate)
    rec.open()
    return rec


def test_a_save_is_there_after_a_restart():
    store = Memory()
    opened(store).save(add("one"), "add")
    assert names(opened(store)) == ["one"]


def test_two_servers_saving_at_once_lose_nothing():
    store = Memory()
    one, two = opened(store), opened(store)
    threads = [threading.Thread(target=r.save, args=(add(f"{n}-{i}"), "add")) for n, r in (("a", one), ("b", two)) for i in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert names(opened(store)) == ["a-0", "a-1", "b-0", "b-1"]


def test_many_people_on_one_server():
    rec = opened(Memory())
    threads = [threading.Thread(target=rec.save, args=(add(str(i)), "add")) for i in range(25)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(names(rec)) == 25


def test_a_failed_save_did_not_happen():
    store = Memory()
    rec = opened(store)
    rec.save(add("one"), "add")
    store.down = True
    with pytest.raises(StoreError):
        rec.save(add("two"), "add")
    store.down = False
    assert names(rec) == ["one"] == names(opened(store))


def test_a_change_that_breaks_halfway_leaves_nothing():
    rec = opened(Memory())

    def half(con):
        add("one")(con)
        raise ValueError

    with pytest.raises(ValueError):
        rec.save(half, "half")
    assert names(rec) == []


def test_a_store_that_loses_its_file_does_not_empty_the_record():
    store = Memory()
    rec = opened(store)
    rec.save(add("one"), "add")
    store.files.append(b"another")
    store.fetch = lambda ref=None: None
    with pytest.raises(StoreError):
        rec.save(add("two"), "add")
    assert names(rec) == ["one"]


@pytest.mark.parametrize("spoil", [lambda d: d[:len(d) // 2], lambda d: b"<html>Too many requests</html>", lambda d: b"", lambda d: d[:-4096]])
def test_a_damaged_file_is_never_opened(spoil):
    store = Memory()
    rec = opened(store)
    rec.save(add("a"), "one")
    store.files.append(spoil(store.files[-1]))
    again = Record(store, migrate)
    with pytest.raises(StoreError, match="damaged"):
        again.open()
    with pytest.raises(StoreError, match="not open"):
        again.con
    with pytest.raises(StoreError, match="damaged"):        # one that is open already does not take it over either
        rec.save(add("b"), "two")
    store.files.pop()
    again.open()
    assert "a" in names(again)


def test_nothing_opens_when_the_store_is_down():
    store = Memory()
    store.down = True
    rec = Record(store, migrate)
    with pytest.raises(StoreError):
        rec.open()
    with pytest.raises(StoreError):
        rec.con


def test_reading_cannot_change_the_record():
    with pytest.raises(sqlite3.OperationalError):
        add("x")(opened(Memory()).con)


def test_an_earlier_version_comes_back_as_a_new_save():
    store = Memory()
    rec = opened(store)
    rec.save(add("one"), "add")
    rec.save(add("two"), "add")
    rec.restore("0", "restore", lambda con: None, lambda con, kept: None)
    assert names(rec) == ["one"] == names(opened(store)) and len(store.files) == 3
    rec.save(add("three"), "add")
    assert names(rec) == ["one", "three"]


def test_a_newer_record_is_not_opened():
    rec = opened(Memory())
    con = sqlite3.connect(":memory:")
    con.deserialize(rec.copy())
    con.execute("PRAGMA user_version=99")
    with pytest.raises(NewerRecord):
        migrate(con)


class Reply:
    def __init__(self, status, body=None, content=b""):
        self.status_code, self._body, self.content = status, body, content

    def json(self):
        return self._body


class Http:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_a_public_repository_is_refused():
    with pytest.raises(StoreError, match="public"):
        GitHubStore("o/r", "t", http=Http(Reply(200, {"private": False}))).check()


def test_github_is_told_which_file_the_save_began_from_and_a_lost_answer_is_checked():
    import requests
    http = Http(Reply(200), Reply(409), requests.Timeout(), Reply(200, content=b"new"))
    store = GitHubStore("o/r", "t", http=http)
    store.put(b"new", b"old", "m")
    assert http.calls[0][2]["json"]["sha"] == blob_sha(b"old")
    with pytest.raises(StoreConflict):
        store.put(b"new", b"old", "m")
    store.put(b"new", b"old", "m")          # timed out, but the file is there
    assert "token" not in repr(store)


def test_file_store(tmp_path):
    rec = opened(FileStore(tmp_path / "x" / "l.db"))
    rec.save(add("one"), "add")
    assert names(opened(FileStore(tmp_path / "x" / "l.db"))) == ["one"]


@pytest.fixture
def con():
    rec = opened(Memory())
    rec.save(lambda c: c.execute("INSERT INTO user (email,role,password,session_key) VALUES ('a@b.co','owner',?,'k1')",
                                 (access.hash_secret("correct horse"),)), "x")
    c = sqlite3.connect(":memory:")
    c.deserialize(rec.copy())
    c.row_factory = sqlite3.Row
    return c


def test_sign_in_and_the_limit_on_guessing(con):
    guard = access.Guard()
    assert access.sign_in(con, guard, " A@B.co ", "correct horse") == 1
    for _ in range(guard.PER_NAME):
        with pytest.raises(access.AccessError, match="not right"):
            access.sign_in(con, guard, "a@b.co", "wrong")
    with pytest.raises(access.AccessError, match="Too many"):
        access.sign_in(con, guard, "a@b.co", "correct horse")


def test_an_unknown_name_and_a_wrong_password_read_the_same(con):
    said = []
    for who in ("a@b.co", "nobody@b.co"):
        with pytest.raises(access.AccessError) as e:
            access.sign_in(con, access.Guard(), who, "wrong")
        said.append(str(e.value))
    assert said[0] == said[1]


def test_a_token_ends_with_time_with_the_key_and_when_altered(con):
    t = access.token(con, 1)
    assert access.user_of(con, t) == 1
    assert access.user_of(con, access.token(con, 1, days=-1)) is None
    assert 29.9 < access.days_left(t) <= 30 and access.days_left(access.token(con, 1, access.VISIT_DAYS)) <= .5
    assert access.user_of(con, "2" + t[1:]) is None and access.user_of(con, "x") is None and access.user_of(con, "1.2.\u00e9") is None
    con.execute("UPDATE user SET session_key='k2'")
    assert access.user_of(con, t) is None


def test_an_invitation(con):
    code, hashed, until = access.invite_fields()
    con.execute("UPDATE user SET invite=?, invite_until=?", (hashed, until))
    assert access.accept_invite(con, access.Guard(), "a@b.co", code.lower().replace("-", " ")) == 1
    con.execute("UPDATE user SET invite_until='2020-01-01T00:00:00+00:00'")
    with pytest.raises(access.AccessError):
        access.accept_invite(con, access.Guard(), "a@b.co", code)


def test_many_screens_read_at_once():
    """Two pages that asked the same thing at one moment each got a crash, or an empty answer that read as "signed out"."""
    from concurrent.futures import ThreadPoolExecutor
    rec = Record(Memory(), migrate)
    rec.open()
    rec.save(lambda con: con.executemany("INSERT INTO family (name) VALUES (?)", [(f"F{i}",) for i in range(200)]), "x")

    def read(n):
        for i in range(400):
            k = 1 + (n * 31 + i) % 200
            assert rec.con.execute("SELECT id FROM family WHERE id=?", (k,)).fetchone()["id"] == k
            if i % 40 == 0:
                assert len(rec.con.execute("SELECT * FROM family").fetchall()) == 200
        return True
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(read, range(8)))


def test_a_page_opens_while_another_saves():
    store, going, on = Memory(), threading.Event(), threading.Event()
    rec = Record(store, migrate)
    rec.open()
    put = store.put

    def slow(*a):
        going.set()
        assert on.wait(5)
        put(*a)
    store.put = slow
    t = threading.Thread(target=lambda: rec.save(lambda con: con.execute("INSERT INTO family (name) VALUES ('F')"), "x"))
    t.start()
    assert going.wait(5)
    seen = threading.Thread(target=rec.open)
    seen.start()
    seen.join(2)
    stuck = seen.is_alive()
    on.set()
    t.join(5)
    assert not stuck and rec.con.execute("SELECT count(*) FROM family").fetchone()[0] == 1


def test_after_an_update_the_old_record_takes_no_more_saves():
    """Two loadings of the app would each hold the record: what one saved, the other did not show."""
    store = Memory()
    old = Record(store, migrate)
    old.open()
    begun, go = threading.Event(), threading.Event()

    def slow(con):
        begun.set()
        go.wait(5)
        create = "INSERT INTO family (name) VALUES ('Under way')"
        con.execute(create)

    saving = threading.Thread(target=lambda: old.save(slow, "x"))
    saving.start()
    begun.wait(5)
    old.waiting.append(("a note",))
    left: list = []
    closing = threading.Thread(target=lambda: left.extend(old.close()))
    closing.start()
    go.set()
    saving.join(5), closing.join(5)
    new = Record(store, migrate)
    new.open()
    assert [r["name"] for r in new.con.execute("SELECT name FROM family")] == ["Under way"] and left == [("a note",)]
    with pytest.raises(StoreError, match="updated"):
        old.save(lambda con: None, "y")
