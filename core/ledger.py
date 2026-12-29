"""The record as one signed-in person may see and change it.

A ``Desk`` belongs to one user. Every read is filtered by that user's rights, and every write checks them again inside
the save, on the record as it stands at that moment. No screen reads the tables by any other way.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from itertools import combinations
from typing import Any

from core import access, corporate, engine, moves, tax
from core.access import AccessError
from core.engine import ZERO, Txn
from core.marks import EntryError, Marks, clean as _clean, still_there
from core.store import Record

#: What each kind of transaction is called on screen. The order is that of the form.
KINDS = {
    "BUY": "Buy", "SELL": "Sell", "IPO": "IPO allotment", "RIGHTS": "Rights", "OPENING": "Opening balance",
    "BONUS": "Bonus", "SPLIT": "Split", "DIVIDEND": "Dividend", "DISTRIBUTION": "Distribution", "REINVEST": "Dividend reinvested",
    "BUYBACK": "Buyback", "INSTALMENT": "Instalment paid", "CAPITAL_RETURN": "Return of capital",
    "DEMERGER": "Demerger", "DEMERGER_IN": "Demerger (new share)", "MERGER": "Merger", "MERGER_IN": "Merger (new share)",
    "TRANSFER_IN": "Transferred in", "TRANSFER_OUT": "Transferred out", "WRITE_OFF": "Written off",
}
_NEEDS_QTY = {"BUY", "SELL", "IPO", "RIGHTS", "OPENING", "BONUS", "REINVEST", "BUYBACK", "WRITE_OFF", "TRANSFER_IN",
              "TRANSFER_OUT", "DEMERGER_IN", "MERGER_IN"}
_NEEDS_AMOUNT = {"DIVIDEND", "DISTRIBUTION", "INSTALMENT", "CAPITAL_RETURN"}
#: Changing one side of these alone would lose or invent shares, so they are deleted whole and entered again.
_PAIRED = {"DEMERGER", "DEMERGER_IN", "MERGER", "MERGER_IN", "TRANSFER_IN", "TRANSFER_OUT"}
_HEADING = {"firm": "name", "address": "address", "contact": "email or phone"}
_RENAMED = "renamed here"              # the source of a share's own earlier names, among the aliases
Scope = tuple[str, int]


class NothingNew(EntryError):
    """A file whose every line is already here."""


def dec(value: Any) -> Decimal:
    """An exact number from a stored text, a typed one or a spreadsheet's cell."""
    if value is None or value == "":
        return ZERO
    if isinstance(value, Decimal):
        return value
    try:
        out = Decimal(str(value).replace(",", "").replace("₹", "").replace("\u2212", "-").strip() or "0")
    except InvalidOperation:
        raise EntryError(f"{value} is not a number.") from None
    if not out.is_finite() or out and not -12 <= out.adjusted() <= 15:
        raise EntryError(f"{value} is not a number.")
    return out


def text(value: Decimal) -> str:
    """How a number is stored: exactly, and without an exponent."""
    out = format(value, "f")
    return out.rstrip("0").rstrip(".") if "." in out else out


def firm(name: str) -> str:
    """A broker's name without its company's form: Religare Broking Ltd and Religare are one."""
    words = re.findall(r"[a-z0-9]+", name.casefold())
    return " ".join([w for w in words if w not in _FORMS] or words)


_FORMS = {"ltd", "limited", "pvt", "private", "broking", "brokers", "brokerage", "broker", "co", "company", "india", "securities", "stock", "stockbroking", "services", "financial"}


def today() -> date:
    """The day in India, wherever the server is: past midnight there it can still be yesterday."""
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Row:
    """One line read from a file, in the record's own terms."""
    line: int
    date: date
    kind: str
    asset: str
    qty: Decimal = ZERO
    price: Decimal = ZERO
    amount: Decimal = ZERO
    note: str = ""
    symbol: str = ""
    isin: str = ""
    acquired: date | None = None
    link: str = ""
    brokerage: Decimal = ZERO
    exchange: str = ""
    trade: str = ""                     # a fill from a broker's file: what tells it from every other
    marks: list[str] = field(default_factory=list)                  # the fills joined in this line
    fill: bool = False                  # one of an order's fills, numbered or not: a day's are joined
    sure: bool = True                   # its number is written as in this broker's files before, so that one not met yet is new
    called: str = ""                    # what the file says, when the share has since been renamed here
    ratio: Decimal | None = None        # a split's: worked out from what was held before it


@dataclass
class Aside:
    """A line that was not taken, and why."""
    line: int
    what: str
    why: str


@dataclass
class Plan:
    """What an import would do, before it does it."""
    fresh: list[tuple[Row, str]] = field(default_factory=list)
    already: int = 0
    alike: list[tuple[Row, str]] = field(default_factory=list)      # the same as one typed by hand, or from another kind of file
    differs: list[tuple[Row, str, Decimal]] = field(default_factory=list)      # that share and day is here, in another quantity
    odd: list[Row] = field(default_factory=list)
    new_assets: list[str] = field(default_factory=list)
    shorts: list[tuple[date, str, Decimal, Decimal]] = field(default_factory=list)
    aside: list[Aside] = field(default_factory=list)                # what cannot be made out against what is held here


@dataclass
class Holding:
    asset: int
    name: str
    symbol: str
    cls: str
    qty: Decimal
    cost: Decimal
    price: Decimal | None = None
    prev: Decimal | None = None
    source: str = "cost"                # market, hand or cost
    value: Decimal = ZERO
    today: Decimal = ZERO
    xirr: float | None = None
    parts: list["Holding"] = field(default_factory=list)            # the same share in each portfolio
    portfolio: int = 0

    @property
    def gain(self) -> Decimal:
        return self.value - self.cost

    @property
    def average(self) -> Decimal:
        return self.cost / self.qty if self.qty else ZERO


#: How shares went, where they were not sold.
_WENT = {"TRANSFER_OUT": "moved out", "WRITE_OFF": "written off", "BUYBACK": "given back"}


def _txn(r: sqlite3.Row) -> Txn:
    return Txn(r["id"], date.fromisoformat(r["date"]), r["kind"], r["asset_id"], Decimal(r["qty"]), Decimal(r["price"]),
               Decimal(r["amount"]), date.fromisoformat(r["acquired"]) if r["acquired"] else None, r["link"],
               Decimal(r["ratio"]) if r["ratio"] else None, Decimal(r["tds"]))


class Desk(Marks):
    def __init__(self, record: Record, user_id: int):
        self.record = record
        self.user_id = user_id
        row = self._user(record.con)
        self.email, self.name, self.role = row["email"], row["name"], row["role"]
        self._inside: sqlite3.Connection | None = None      # the save under way, when several changes make one

    # ── rights ───────────────────────────────────────────────────────────────────────────────────────────────────
    def _user(self, con: sqlite3.Connection) -> sqlite3.Row:
        row = con.execute("SELECT * FROM user WHERE id=? AND active=1", (self.user_id,)).fetchone()
        if row is None:
            raise AccessError("This sign-in has ended.")
        return row

    @property
    def is_admin(self) -> bool:
        return self.role in ("owner", "admin")

    def _rights(self, con: sqlite3.Connection) -> dict[int, set[str]]:
        """Portfolio → what this user may do with it."""
        if self._user(con)["role"] in ("owner", "admin"):
            return {r["id"]: {"read", "write", "import"} for r in con.execute("SELECT id FROM portfolio")}
        out: dict[int, set[str]] = defaultdict(set)
        for r in con.execute("""SELECT p.id, a.can_read r, a.can_write w, a.can_import i FROM access a JOIN portfolio p
                                ON p.id = a.portfolio_id OR p.family_id = a.family_id WHERE a.user_id=?""", (self.user_id,)):
            out[r["id"]] |= {k for k, on in (("read", r["r"] or r["w"] or r["i"]), ("write", r["w"]), ("import", r["i"])) if on}
        return {k: v for k, v in out.items() if v}

    def _family_right(self, con: sqlite3.Connection, family: int, right: str) -> bool:
        """A right over a whole family, which a new portfolio needs."""
        if self._user(con)["role"] in ("owner", "admin"):
            return con.execute("SELECT 1 FROM family WHERE id=?", (family,)).fetchone() is not None
        col = {"read": "can_read=1 OR can_write=1 OR can_import", "write": "can_write", "import": "can_import"}[right]
        return con.execute(f"SELECT 1 FROM access WHERE user_id=? AND family_id=? AND ({col}=1)",
                           (self.user_id, family)).fetchone() is not None

    def can(self, portfolio: int, right: str) -> bool:
        return right in self.rights().get(portfolio, ())

    def can_family(self, family: int, right: str) -> bool:
        return self._family_right(self.record.con, family, right)

    def rights(self) -> dict[int, set[str]]:
        return self._memo(("rights",), lambda: self._rights(self.record.con))

    def _need(self, con: sqlite3.Connection, portfolio: int, right: str) -> None:
        if right not in self._rights(con).get(portfolio, ()):
            raise AccessError("You do not have the right to do that.")
        there = con.execute("SELECT name, locked FROM portfolio WHERE id=?", (portfolio,)).fetchone()
        if right != "read" and there["locked"]:         # named: a move may be refused for its other end
            raise EntryError(f"{there['name']} is locked. Unlock it to change it.")

    def _need_admin(self, con: sqlite3.Connection, owner: bool = False) -> None:
        if self._user(con)["role"] not in (("owner",) if owner else ("owner", "admin")):
            raise AccessError("You do not have the right to do that.")

    def _memo(self, key: tuple, work: Callable[[], Any]) -> Any:
        memo, key = self.record.memo, (self.user_id, *key)
        if key not in memo:
            memo[key] = work()
        return memo[key]

    def together(self, message: str, work: Callable[[], Any]) -> Any:
        """Do several changes as one save: all of them or none, and one version of the record."""
        def change(con):
            self._inside = con
            try:
                return work()
            finally:
                self._inside = None
        return self._save(message, change)

    def _save(self, message: str, change: Callable[[sqlite3.Connection], Any]) -> Any:
        if self._inside is not None:
            return change(self._inside)

        def both(con):
            out = change(con)
            self._put_waiting(con, rows)
            return out
        try:
            with self.record.saving:            # what waits goes in once, whoever saves
                rows = list(self.record.waiting)
                got = self.record.save(both, message)
                del self.record.waiting[:len(rows)]
            return got
        except sqlite3.IntegrityError as e:
            if "UNIQUE" in str(e):
                raise EntryError("That name is already in use.") from e
            raise EntryError("That cannot be done while something else depends on it.") from e

    def _log(self, con, action: str, what: str = "", portfolio: int | None = None, before: Any = None, after: Any = None) -> None:
        def pack(x):
            return None if x is None else json.dumps(dict(x) if isinstance(x, sqlite3.Row) else x, default=str)
        con.execute("INSERT INTO audit (at,user_id,action,what,portfolio_id,before,after) VALUES (?,?,?,?,?,?,?)",
                    (_stamp(), self.user_id, action, what, portfolio, pack(before), pack(after)))

    # ── families, portfolios, entities, groups ───────────────────────────────────────────────────────────────────
    def families(self) -> list[dict]:
        mine = {p["family_id"] for p in self.portfolios()}
        return [dict(r) for r in self.record.con.execute("SELECT * FROM family ORDER BY name")
                if r["id"] in mine or self.can_family(r["id"], "read")]

    def portfolios(self, family: int | None = None) -> list[dict]:
        rows = self._memo(("portfolios",), lambda: [dict(r) for r in self.record.con.execute(
            """SELECT p.*, e.name entity, f.name family FROM portfolio p JOIN family f ON f.id=p.family_id
               LEFT JOIN entity e ON e.id=p.entity_id ORDER BY p.name""")
            if "read" in self.rights().get(r["id"], ())])
        return [p for p in rows if family is None or p["family_id"] == family]

    def portfolio(self, pid: int) -> dict:
        for p in self.portfolios():
            if p["id"] == pid:
                return p
            if pid < 0 and p["id"] == self.real(pid):       # what a strategy holds in it: read, never written to
                return {**p, "id": pid, "locked": 1}
        raise AccessError("That portfolio is not open to you.")

    def entities(self, family: int) -> list[dict]:
        mine = {p["entity_id"] for p in self.portfolios(family)}
        whole = self.can_family(family, "read")
        return [dict(r) for r in self.record.con.execute("SELECT * FROM entity WHERE family_id=? ORDER BY name", (family,))
                if whole or r["id"] in mine]

    def groups(self, family: int) -> list[dict]:
        """Groups are made of the family's portfolios, so they are for those who may see the family."""
        if not self.can_family(family, "read"):
            return []
        out = []
        for g in self.record.con.execute("SELECT * FROM grp WHERE family_id=? ORDER BY name", (family,)):
            members = [r["portfolio_id"] for r in self.record.con.execute(
                "SELECT portfolio_id FROM grp_member WHERE grp_id=?", (g["id"],))]
            out.append({**dict(g), "members": members})
        return out

    def brokers(self) -> list[str]:
        if self.is_admin:
            return [r["name"] for r in self.record.con.execute("SELECT name FROM broker ORDER BY name")]
        return sorted({c["broker"] for c in self.clients() if c["broker"]})

    def members(self, scope: Scope) -> list[int]:
        """The portfolios a choice in the header stands for, less any this user may not see."""
        kind, key = scope
        if kind == "portfolio":
            return [self.portfolio(key)["id"]]
        if kind == "family":
            return [p["id"] for p in self.portfolios(key) if not p["aside"]]
        if kind == "entity":
            return [p["id"] for p in self.portfolios() if p["entity_id"] == key]
        if kind == "group":
            mine = {p["id"] for p in self.portfolios()}
            for f in self.families():
                for g in self.groups(f["id"]):
                    if g["id"] == key:
                        return [m for m in g["members"] if m in mine]
        if kind == "strategy":
            return self.strategy_places(key)
        return []

    def add_family(self, name: str) -> int:
        name = _clean(name, "family")

        def change(con):
            self._need_admin(con)
            fid = con.execute("INSERT INTO family (name) VALUES (?)", (name,)).lastrowid
            self._log(con, "Family added", name)
            return fid
        return self._save("family added", change)

    def rename_family(self, fid: int, name: str) -> None:
        name = _clean(name, "family")

        def change(con):
            self._need_admin(con)
            old = con.execute("SELECT * FROM family WHERE id=?", (fid,)).fetchone()
            still_there(old)
            con.execute("UPDATE family SET name=? WHERE id=?", (name, fid))
            self._log(con, "Family renamed", name, before={"name": old["name"]}, after={"name": name})
        self._save("family renamed", change)

    def delete_family(self, fid: int) -> None:
        def change(con):
            self._need_admin(con)
            if con.execute("SELECT 1 FROM portfolio WHERE family_id=?", (fid,)).fetchone():
                raise EntryError("Move or delete its portfolios first.")
            old = still_there(con.execute("SELECT * FROM family WHERE id=?", (fid,)).fetchone())
            con.execute("DELETE FROM family WHERE id=?", (fid,))
            self._log(con, "Family deleted", old["name"], before=old)
        self._save("family deleted", change)

    def _broker(self, con, name: str | None) -> int | None:
        """The id of a broker, by its name or by one that only its company's form tells from it."""
        same = next((r["name"] for r in con.execute("SELECT name FROM broker ORDER BY id") if name and firm(r["name"]) == firm(name)), name)
        return self._named(con, "broker", same)

    @staticmethod
    def _named(con, table: str, name: str | None, **more) -> int | None:
        """The id of a broker or entity by its name, made if it is new."""
        name = " ".join(str(name or "").split())
        if not name:
            return None
        where = " AND ".join(["name=?", *(f"{k}=?" for k in more)])
        row = con.execute(f"SELECT id FROM {table} WHERE {where}", (name, *more.values())).fetchone()
        if row:
            return row["id"]
        cols = ",".join(["name", *more])
        return con.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' * (1 + len(more)))})",
                           (name, *more.values())).lastrowid

    def save_portfolio(self, family: int, name: str, *, pid: int | None = None, full_name: str = "", entity: str | None = None,
                       trading: bool = False, aside: bool = False) -> int:
        """Add a portfolio, or change one; with another family's id, move it there."""
        name = _clean(name, "portfolio")

        def change(con):
            if not self._family_right(con, family, "write"):
                raise AccessError("You do not have the right to add a portfolio to this family.")
            values = (family, self._named(con, "entity", entity, family_id=family), name, full_name.strip(), int(trading), int(aside))
            if pid is None:
                # Never the number of one that was deleted: the history would tell of that one under this one's name.
                new = con.execute("INSERT INTO portfolio (id,family_id,entity_id,name,full_name,trading,aside) VALUES ("
                                  "(SELECT 1 + max(ifnull((SELECT max(id) FROM portfolio), 0), ifnull((SELECT max(portfolio_id) FROM audit), 0))),?,?,?,?,?,?)", values).lastrowid
                self._log(con, "Portfolio added", name, new)
                return new
            self._need(con, pid, "write")
            old, was = con.execute("SELECT * FROM portfolio WHERE id=?", (pid,)).fetchone(), self._as_told(con, pid)
            con.execute("UPDATE portfolio SET family_id=?,entity_id=?,name=?,full_name=?,trading=?,aside=? WHERE id=?",
                        (*values, pid))
            if old["family_id"] != family:
                con.execute("DELETE FROM grp_member WHERE portfolio_id=?", (pid,))
                con.execute("DELETE FROM assignment WHERE txn_id IN (SELECT id FROM txn WHERE portfolio_id=?)", (pid,))
            if (now := self._as_told(con, pid)) != was:
                self._log(con, "Portfolio changed", name, pid, before=was, after=now)
            return pid
        return self._save("portfolio saved", change)

    @staticmethod
    def _as_told(con, pid: int) -> dict:
        """A portfolio in the words its form has, for the history."""
        return dict(con.execute("""SELECT p.name "name", p.full_name "full name", ifnull(e.name, '') "person", f.name "family",
            iif(p.trading, 'yes', 'no') "for trading", iif(p.aside, 'yes', 'no') "left out of the total" FROM portfolio p JOIN family f ON f.id=p.family_id
            LEFT JOIN entity e ON e.id=p.entity_id WHERE p.id=?""", (pid,)).fetchone())

    # ── the accounts a portfolio has with brokers ────────────────────────────────────────────────────────────────
    def clients(self, pid: int | None = None) -> list[dict]:
        """Broker accounts: ``id``, ``portfolio_id``, ``broker``, ``code``. A broker's name alone is left unsaid once its code is known."""
        rows = self._memo(("clients",), lambda: self._clients(self.record.con))
        mine = self.rights()
        return [c for c in rows if "read" in mine.get(c["portfolio_id"], ()) and (pid is None or c["portfolio_id"] == pid)]

    @staticmethod
    def _clients(con) -> list[dict]:
        rows = [dict(r) for r in con.execute("""SELECT c.id, c.portfolio_id, ifnull(b.name, '') broker, c.code FROM client c LEFT JOIN broker b ON b.id=c.broker_id
                                                ORDER BY b.name IS NULL, b.name, c.code""")]
        coded = {(c["portfolio_id"], c["broker"]) for c in rows if c["code"]}
        return [c for c in rows if c["code"] or (c["portfolio_id"], c["broker"]) not in coded]

    def account(self, broker: str, code: str) -> int | None:
        """The portfolio that a client's code belongs to. Without the broker's name, only when no two brokers use that code."""
        return self._told(self.clients(), broker, code)

    def closed(self, broker: str, code: str) -> bool:
        """Whether a client's code belongs to a portfolio that this user may not see."""
        return self._whose(self.record.con, broker, code) is not None and self.account(broker, code) is None

    @staticmethod
    def _told(clients: list[dict], broker: str, code: str) -> int | None:
        some = [c for c in clients if code and c["code"].casefold() == code.casefold()]
        same = [c for c in some if firm(c["broker"]) == firm(broker)]
        got = {c["portfolio_id"] for c in same or [c for c in some if not broker or not c["broker"]]}
        return got.pop() if len(got) == 1 else None

    def _whose(self, con, broker: str, code: str) -> int | None:
        """As ``account``, whether or not this user may see that portfolio."""
        return self._told(self._clients(con), broker, code)

    def set_clients(self, pid: int, accounts: list[tuple[str | None, str]]) -> None:
        """All of a portfolio's broker accounts, each a broker and the client's code there, which may not be known yet."""
        told: dict[tuple[str, str], tuple[str, str]] = {}
        for broker, code in accounts:
            broker, code = " ".join(str(broker or "").split()), "".join(str(code or "").split()).upper()
            if not broker and not code:
                continue
            if not broker and not any(c["code"].upper() == code and not c["broker"] for c in self.clients(pid)):
                raise EntryError(f"Say which broker {code} is with.")
            if code and not re.fullmatch(r"[A-Z0-9/\-]{2,20}", code):
                raise EntryError(f"{code[:30]} cannot be a client code: it has letters and digits only, 20 at most.")
            told[firm(broker), code] = (_clean(broker, "broker") if broker else "", code)

        def words(con) -> str:
            return ", ".join(f"{c['broker']} {c['code']}".strip() for c in self._clients(con) if c["portfolio_id"] == pid)

        def change(con):
            self._need(con, pid, "write")
            was = words(con)
            con.execute("DELETE FROM client WHERE portfolio_id=?", (pid,))
            for broker, code in told.values():
                self._add_client(con, pid, broker, code)
            if (now := words(con)) != was:
                self._log(con, "Broker accounts changed", now or "none", pid, before={"broker accounts": was}, after={"broker accounts": now})
        self._save("broker accounts changed", change)

    def add_client(self, pid: int, broker: str, code: str) -> None:
        """One more broker account of a portfolio."""
        self.set_clients(pid, [*((c["broker"], c["code"]) for c in self.clients(pid)), (broker, code)])

    def _add_client(self, con, pid: int, broker: str, code: str, import_id: int | None = None) -> None:
        bid = self._broker(con, broker)
        had = con.execute("SELECT portfolio_id FROM client WHERE ifnull(broker_id, 0)=ifnull(?, 0) AND code=?", (bid, code)).fetchone() if code else None
        if had and had["portfolio_id"] != pid:
            whose = con.execute("SELECT name FROM portfolio WHERE id=?", (had["portfolio_id"],)).fetchone()["name"]
            whose = f"{whose}'s" if "read" in self._rights(con).get(had["portfolio_id"], ()) else "another portfolio's"
            raise EntryError(f"{f'{broker} {code}'.strip()} is {whose} already. Take it out there first.")
        if not had:
            con.execute("INSERT INTO client (portfolio_id,broker_id,code,import_id) VALUES (?,?,?,?)", (pid, bid, code, import_id))

    def set_groups(self, pid: int, groups: Iterable[int]) -> None:
        """The groups a portfolio stands in, of its own family's."""
        groups = set(groups)

        def change(con):
            family = con.execute("SELECT family_id FROM portfolio WHERE id=?", (pid,)).fetchone()["family_id"]
            if not self._family_right(con, family, "write"):
                raise AccessError("You do not have the right to do that.")
            names = {r["id"]: r["name"] for r in con.execute("SELECT id, name FROM grp WHERE family_id=? ORDER BY name", (family,))}
            had = {r[0] for r in con.execute("SELECT grp_id FROM grp_member WHERE portfolio_id=?", (pid,))}
            con.execute("DELETE FROM grp_member WHERE portfolio_id=?", (pid,))
            con.executemany("INSERT INTO grp_member VALUES (?,?)", [(g, pid) for g in groups & set(names)])
            self._log(con, "Groups set", ", ".join(n for g, n in names.items() if g in groups) or "none", pid,
                      before={"groups": ", ".join(n for g, n in names.items() if g in had)}, after={"groups": ", ".join(n for g, n in names.items() if g in groups)})
        self._save("groups set", change)

    def lock_portfolio(self, pid: int, locked: bool) -> None:
        def change(con):
            if "write" not in self._rights(con).get(pid, ()):
                raise AccessError("You do not have the right to do that.")
            con.execute("UPDATE portfolio SET locked=? WHERE id=?", (int(locked), pid))
            self._log(con, "Portfolio locked" if locked else "Portfolio unlocked", "", pid)
        self._save("portfolio lock", change)

    def delete_portfolio(self, pid: int) -> None:
        def change(con):
            self._need_admin(con)
            self._need(con, pid, "write")
            old = con.execute("SELECT * FROM portfolio WHERE id=?", (pid,)).fetchone()
            n = con.execute("SELECT count(*) FROM txn WHERE portfolio_id=?", (pid,)).fetchone()[0]
            self._keep_cost(con, pid)
            con.execute("""UPDATE txn SET pair=NULL WHERE portfolio_id<>? AND pair IN (SELECT pair FROM txn WHERE portfolio_id=?)""", (pid, pid))
            con.execute("DELETE FROM txn WHERE portfolio_id=?", (pid,))
            con.execute("DELETE FROM portfolio WHERE id=?", (pid,))
            self._log(con, "Portfolio deleted", f"{old['name']}, {n} transactions", before=old)
        self._save("portfolio deleted", change)

    def _keep_cost(self, con, pid: int) -> None:
        """What came from a portfolio about to go is written down as it is known now: afterwards nothing can tell."""
        known = self._moves(con)
        for r in con.execute("""SELECT * FROM txn WHERE kind='TRANSFER_IN' AND portfolio_id<>? AND pair IN
                                (SELECT id FROM txn WHERE kind='TRANSFER_OUT' AND portfolio_id=?)""", (pid, pid)).fetchall():
            given = con.execute("SELECT * FROM assignment WHERE txn_id=?", (r["id"],)).fetchall()
            left = {a["strategy_id"]: dec(a["qty"]) if a["qty"] else None for a in given}
            con.execute("DELETE FROM assignment WHERE txn_id=?", (r["id"],))
            for n, t in enumerate(known.get(r["id"], [])):
                tid = r["id"]
                if n:
                    tid = self._insert(con, r["portfolio_id"], t.asset, t.date, t.kind, qty=t.qty, price=t.price, amount=t.amount, acquired=t.acquired, ratio=t.ratio, note=r["note"])
                else:
                    con.execute("UPDATE txn SET qty=?, price=?, amount=?, acquired=?, ratio=? WHERE id=?",
                                (text(t.qty), text(t.price), text(t.amount), t.acquired.isoformat() if t.acquired else None,
                                 text(t.ratio) if t.ratio is not None else None, tid))
                for sid, some in left.items():
                    q = t.qty if some is None else min(some, t.qty)
                    if q > 0:
                        con.execute("INSERT INTO assignment (strategy_id,txn_id,qty) VALUES (?,?,?)", (sid, tid, text(q) if q < t.qty else ""))
                    if some is not None:
                        left[sid] = some - q

    def save_group(self, family: int, name: str, members: list[int], gid: int | None = None) -> int:
        name = _clean(name, "group")

        def change(con):
            if not self._family_right(con, family, "write"):
                raise AccessError("You do not have the right to do that.")
            inside = {r["id"] for r in con.execute("SELECT id FROM portfolio WHERE family_id=?", (family,))}
            key = gid
            if key is None:
                key = con.execute("INSERT INTO grp (family_id,name) VALUES (?,?)", (family, name)).lastrowid
            else:
                still_there(con.execute("UPDATE grp SET name=? WHERE id=? AND family_id=?", (name, key, family)).rowcount)
                con.execute("DELETE FROM grp_member WHERE grp_id=?", (key,))
            con.executemany("INSERT INTO grp_member VALUES (?,?)", [(key, m) for m in set(members) & inside])
            self._log(con, "Group saved", name)
            return key
        return self._save("group saved", change)

    def delete_group(self, family: int, gid: int) -> None:
        def change(con):
            if not self._family_right(con, family, "write"):
                raise AccessError("You do not have the right to do that.")
            old = still_there(con.execute("SELECT name FROM grp WHERE id=? AND family_id=?", (gid, family)).fetchone())
            con.execute("DELETE FROM grp WHERE id=? AND family_id=?", (gid, family))
            self._log(con, "Group deleted", old["name"])
        self._save("group deleted", change)

    # ── shares ───────────────────────────────────────────────────────────────────────────────────────────────────
    def assets(self) -> dict[int, dict]:
        """The shares this user may know of: all for an admin, those in their portfolios for others."""
        def work():
            rows = {r["id"]: dict(r) for r in self.record.con.execute("SELECT * FROM asset ORDER BY name")}
            if self.is_admin:
                return rows
            marks = ",".join(map(str, self.rights())) or "0"
            seen = {r[0] for r in self.record.con.execute(f"SELECT DISTINCT asset_id FROM txn WHERE portfolio_id IN ({marks})")}
            return {k: v for k, v in rows.items() if k in seen}
        return self._memo(("assets",), work)

    @staticmethod
    def _asset(con, name: str, symbol: str = "", isin: str = "", import_id: int | None = None) -> int:
        name = _clean(name, "share")
        row = con.execute("SELECT id, symbol FROM asset WHERE name=?", (name,)).fetchone()
        if row:
            if symbol and not row["symbol"]:
                con.execute("UPDATE asset SET symbol=?, isin=? WHERE id=?", (symbol.strip().upper(), isin.strip().upper(), row["id"]))
            return row["id"]
        return con.execute("INSERT INTO asset (name,symbol,isin,import_id) VALUES (?,?,?,?)",
                           (name, symbol.strip().upper(), isin.strip().upper(), import_id)).lastrowid

    def _need_asset(self, con, aid: int) -> None:
        """A share is common to every portfolio: whoever may write in one that holds it may correct it."""
        mine = {p for p, r in self._rights(con).items() if "write" in r or "import" in r}
        users = {r[0] for r in con.execute("SELECT DISTINCT portfolio_id FROM txn WHERE asset_id=?", (aid,))}
        if self._user(con)["role"] == "user" and not mine & users:
            raise AccessError("You do not have the right to do that.")

    def set_symbols(self, found: dict[int, tuple[str, str]]) -> None:
        """Asset → its symbol and ISIN."""
        def change(con):
            for aid, (symbol, isin) in found.items():
                self._need_asset(con, aid)
                old = con.execute("SELECT * FROM asset WHERE id=?", (aid,)).fetchone()
                con.execute("UPDATE asset SET symbol=?, isin=? WHERE id=?", (symbol.strip().upper(), isin.strip().upper(), aid))
                if symbol and symbol.strip().upper() != old["symbol"]:      # what the company gave can be found now
                    self._unheard(con, aid)
                if len(found) < 4:
                    self._log(con, "Symbol set", f"{old['name']}: {symbol}", before=old)
            if len(found) >= 4:
                self._log(con, "Symbols set", f"{len(found)} shares, by name")
        self._save("symbols set", change)

    def rename_asset(self, aid: int, name: str) -> None:
        name = _clean(name, "share")

        def change(con):
            self._need_asset(con, aid)
            old = con.execute("SELECT * FROM asset WHERE id=?", (aid,)).fetchone()
            con.execute("UPDATE asset SET name=? WHERE id=?", (name, aid))
            if old["name"] != name:     # so that a file which still uses the old name finds it
                con.execute("DELETE FROM alias WHERE source=? AND name=?", (_RENAMED, name))
                con.execute("INSERT INTO alias VALUES (?,?,?) ON CONFLICT DO UPDATE SET asset_id=excluded.asset_id", (_RENAMED, old["name"], aid))
            self._log(con, "Share renamed", name, before={"name": old["name"]}, after={"name": name})
        self._save("share renamed", change)

    def twins(self, listed=None) -> list[tuple[dict, dict]]:
        """Shares written down twice: two names with one symbol or ISIN. The one with more transactions comes first.
        With the exchange's list, a share with no symbol is known by its name."""
        from core import listing
        blank = [a["name"] for a in self.assets().values() if not a["symbol"]]
        meant = listing.match(blank, listed) if blank and listed is not None and len(listed) else {}
        n = Counter(r[0] for r in self.record.con.execute("SELECT asset_id FROM txn"))
        first: dict[str, dict] = {}
        out = []
        for a in sorted(self.assets().values(), key=lambda a: -n[a["id"]]):
            keys = [k for k in (meant.get(a["name"]) or (a["symbol"], a["isin"])) if k]
            if b := next((first[k] for k in keys if k in first), None):
                out.append((b, a))
            else:
                first |= dict.fromkeys(keys, a)
        return out

    def join_assets(self, aid: int, into: int) -> None:
        """Two names for one share made one, under the second's name. A file that uses the first will find it."""
        def change(con):
            old, new = (con.execute("SELECT * FROM asset WHERE id=?", (a,)).fetchone() for a in (aid, into))
            if old is None or new is None or aid == into:
                raise EntryError("Choose another share.")
            for r in con.execute("SELECT DISTINCT portfolio_id FROM txn WHERE asset_id=? OR link=?", (aid, aid)).fetchall():
                self._need(con, r[0], "write")
            self._need_asset(con, into)
            if old["symbol"] and new["symbol"] and old["symbol"] != new["symbol"]:
                raise EntryError(f"Their symbols differ: {old['symbol']} and {new['symbol']}. If they are one share, correct the wrong symbol first.")
            if con.execute("SELECT 1 FROM txn WHERE (asset_id=? AND link=?) OR (asset_id=? AND link=?)", (aid, into, into, aid)).fetchone():
                raise EntryError("One of these came from the other in a demerger or merger, so they are two shares.")
            con.execute("UPDATE txn SET asset_id=? WHERE asset_id=?", (into, aid))
            self._unheard(con, into)
            con.execute("UPDATE txn SET link=? WHERE link=?", (into, aid))
            con.execute("UPDATE alias SET asset_id=? WHERE asset_id=?", (into, aid))
            con.execute("UPDATE OR IGNORE advised SET asset_id=? WHERE asset_id=?", (into, aid))
            con.execute("INSERT OR IGNORE INTO price SELECT ?, date, price FROM price WHERE asset_id=?", (into, aid))
            if not new["symbol"] and old["symbol"]:
                con.execute("UPDATE asset SET symbol=?, isin=? WHERE id=?", (old["symbol"], old["isin"], into))
            if not new["tax"] and old["tax"]:
                con.execute("UPDATE asset SET tax=? WHERE id=?", (old["tax"], into))
            con.execute("DELETE FROM asset WHERE id=?", (aid,))
            con.execute("INSERT INTO alias VALUES (?,?,?) ON CONFLICT DO UPDATE SET asset_id=excluded.asset_id", (_RENAMED, old["name"], into))
            self._log(con, "Two shares joined", f"{old['name']} into {new['name']}", before=old)
        self._save("shares joined", change)

    def set_price(self, aid: int, day: date, price: Any) -> None:
        price = dec(price)
        if price < 0:
            raise EntryError("A price cannot be below zero.")

        def change(con):
            self._need_asset(con, aid)
            con.execute("INSERT INTO price VALUES (?,?,?) ON CONFLICT DO UPDATE SET price=excluded.price",
                        (aid, day.isoformat(), text(price)))
            self._log(con, "Price set", f"{con.execute('SELECT name FROM asset WHERE id=?', (aid,)).fetchone()[0]}: "
                                        f"{text(price)} on {day:%d %b %Y}")
        self._save("price set", change)

    def clear_price(self, aid: int, day: date) -> None:
        def change(con):
            self._need_asset(con, aid)
            con.execute("DELETE FROM price WHERE asset_id=? AND date=?", (aid, day.isoformat()))
            self._log(con, "Price removed", f"{day:%d %b %Y}")
        self._save("price removed", change)

    def prices(self, aid: int) -> list[tuple[date, Decimal]]:
        if aid not in self.assets():
            return []
        return [(date.fromisoformat(r["date"]), Decimal(r["price"])) for r in self.record.con.execute(
            "SELECT * FROM price WHERE asset_id=? ORDER BY date DESC", (aid,))]

    # ── transactions ─────────────────────────────────────────────────────────────────────────────────────────────
    def _rows(self, con, pid: int) -> list[sqlite3.Row]:
        return con.execute("SELECT * FROM txn WHERE portfolio_id=? ORDER BY date, id", (pid,)).fetchall()

    def _moves(self, con) -> dict[int, list[Txn]]:
        """What the lines of moves carry, as the record stands, over all portfolios: whoever looks, a move costs what it cost."""
        if con is self.record.con:
            memo = self.record.memo
            if "moves" not in memo:
                memo["moves"] = self._moved(con)
            return memo["moves"]
        return self._moved(con)

    def _moved(self, con) -> dict[int, list[Txn]]:
        rows = con.execute("SELECT * FROM txn WHERE kind='TRANSFER_OUT' AND import_id IS NULL ORDER BY date, id").fetchall()
        if not rows:
            return {}
        came: dict[int, list] = defaultdict(list)
        for r in con.execute("SELECT * FROM txn WHERE kind='TRANSFER_IN' AND pair IS NOT NULL ORDER BY id"):
            came[r["pair"]].append((r["portfolio_id"], _txn(r)))
        found = [moves.Move(_txn(r), r["portfolio_id"], came.get(r["pair"], [])) for r in rows]
        places = {m.place for m in found}
        trading = {r["id"]: bool(r["trading"]) for r in con.execute("SELECT id, trading FROM portfolio")}
        return moves.known(found, {p: [_txn(r) for r in self._rows(con, p)] for p in places}, {p: not trading[p] for p in places})

    def _live(self, con, pid: int) -> list[Txn]:
        return moves.put([_txn(r) for r in self._rows(con, pid)], self._moves(con))

    def txns(self, pid: int) -> list[Txn]:
        self.portfolio(pid)
        return self._memo(("txns", pid), lambda: self.strategy_txns(pid) if pid < 0 else self._live(self.record.con, pid))

    def book(self, pid: int, upto: date | None = None) -> engine.Book:
        trading = self.portfolio(pid)["trading"]
        return self._memo(("book", pid, upto), lambda: engine.run(self.txns(pid), upto, not trading))

    def register(self, scope: Scope, asset: int | None = None) -> list[dict]:
        """Every transaction in the chosen portfolios, newest first."""
        names = {p["id"]: p["name"] for p in self.portfolios()}
        pids = [p for p in self.members(scope)]
        if not pids:
            return []
        if pids[0] < 0:                  # a strategy: the same lines, in the quantity that belongs to it
            part: dict[int, tuple[Txn, int]] = {}
            for p in pids:
                for t in self.txns(p):
                    had = part[t.id][0] if t.id in part else None
                    part[t.id] = (replace(had, qty=had.qty + t.qty, amount=had.amount + t.amount, tds=had.tds + t.tds) if had else t, p)
            out = []
            for r in self.register_of([self.real(p) for p in pids], names, asset):
                if r["id"] in part:
                    t, p = part[r["id"]]
                    share = t.qty / dec(r["qty"]) if dec(r["qty"]) else t.amount / dec(r["amount"]) if dec(r["amount"]) else 1
                    out.append({**r, "portfolio_id": p, "qty": text(t.qty), "amount": text(t.amount), "tds": text(t.tds), "levies": None,
                                **{k: text(dec(r[k]) * share) for k in ("brokerage", "charges")}})
            return out
        return self.register_of(pids, names, asset)

    def register_of(self, pids: list[int], names: dict[int, str], asset: int | None) -> list[dict]:
        marks = ",".join("?" * len(pids))
        known = self._moves(self.record.con)

        def now(r) -> dict:
            if r["id"] not in known:
                return dict(r)
            amount, first = moves.total(known[r["id"]])
            return {**dict(r), "amount": text(amount), "price": text(amount / dec(r["qty"])) if r["kind"] == "TRANSFER_IN" else r["price"],
                    "acquired": first.isoformat() if first else r["acquired"]}
        return [{**now(r), "portfolio": names[r["portfolio_id"]]} for r in self.record.con.execute(
            f"""SELECT t.*, a.name asset, b.name broker, x.name other FROM txn t JOIN asset a ON a.id=t.asset_id
                LEFT JOIN broker b ON b.id=t.broker_id LEFT JOIN asset x ON x.id=t.link
                WHERE t.portfolio_id IN ({marks}) {'AND t.asset_id=?' if asset else ''} ORDER BY t.date DESC, t.id DESC""",
            (*pids, *([asset] if asset else [])))]

    @staticmethod
    def _check(kind: str, day: date, qty: Decimal, amount: Decimal, ratio: Decimal | None) -> None:
        if kind not in KINDS:
            raise EntryError("Choose what kind of transaction it is.")
        if day > today() or day.year < 1950:
            raise EntryError("The date cannot be in the future." if day.year > 1950 else "Check the date.")
        if qty < 0 or amount < 0:
            raise EntryError("Quantities and amounts are entered without a minus sign.")
        if kind in _NEEDS_QTY and not qty:
            raise EntryError("Enter the quantity.")
        if kind in _NEEDS_AMOUNT and not amount:
            raise EntryError("Enter the amount.")
        if kind == "SPLIT" and not (ratio and ratio > 0):
            raise EntryError("Enter how many new shares replace how many old ones.")

    def _insert(self, con, pid: int, aid: int, day: date, kind: str, *, qty=ZERO, price=ZERO, brokerage=ZERO, charges=ZERO,
                amount=ZERO, acquired: date | None = None, link: int | None = None, ratio: Decimal | None = None,
                broker: int | None = None, contract: str = "", note: str = "", pair: int | None = None, fp: str | None = None,
                import_id: int | None = None, exchange: str = "", settlement: str = "", levies: dict | None = None,
                tds: Decimal = ZERO, task: int | None = None) -> int:
        if task is None and kind not in engine.INCOME:
            self._unlook(con, pid, day)
        return con.execute(
            """INSERT INTO txn (portfolio_id,asset_id,date,kind,qty,price,brokerage,charges,amount,acquired,link,ratio,broker_id,
               contract,note,pair,fp,import_id,exchange,settlement,levies,tds,task_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pid, aid, day.isoformat(), kind, text(qty), text(price), text(brokerage), text(charges), text(amount),
             acquired.isoformat() if acquired else None, link, text(ratio) if ratio is not None else None, broker, contract,
             note, pair, fp, import_id, exchange, settlement, json.dumps(levies) if levies else None, text(tds), task)).lastrowid

    def add_note(self, pid: int, day: date, lines: list[dict], *, broker: str | None = None, contract: str = "", settlement: str = "",
                 charges: Any = 0, stt: Any = 0, count_stt: bool = False, stamp: Any = 0, gst: Any = 0, turnover: Any = 0,
                 spread: bool = True) -> int:
        """A contract note: a day's purchases and sales, with its charges shared among them by value.

        Each line: ``side`` BUY or SELL, ``asset`` (a name), ``qty``, ``price``, ``brokerage``. Charges raise what a
        purchase cost and lower what a sale brought. STT is not allowed as a cost by tax law, so it joins them only when asked.
        Each charge is kept beside its line whatever is chosen; with ``spread`` off they change no cost until asked (``spread_charges``).
        """
        rows = []
        for x in lines:
            qty, price, brokerage = dec(x.get("qty")), dec(x.get("price")), dec(x.get("brokerage"))
            if not str(x.get("asset") or "").strip() and not qty:
                continue
            if x["side"] not in ("BUY", "SELL"):
                raise EntryError("A contract note holds purchases and sales.")
            if price < 0 or brokerage < 0:
                raise EntryError("Prices and brokerage are entered without a minus sign.")
            self._check(x["side"], day, qty, ZERO, None)
            rows.append({**x, "asset": _clean(x["asset"], "share"), "qty": qty, "price": price, "brokerage": brokerage,
                         "gross": qty * price})
        if not rows:
            raise EntryError("Enter at least one purchase or sale.")
        given = {"stt": dec(stt), "stamp": dec(stamp), "gst": dec(gst), "turnover": dec(turnover), "other": dec(charges)}
        if min(given.values()) < 0:
            raise EntryError("Charges are entered without a minus sign.")
        split = {k: engine.share_out(v, [r["gross"] for r in rows]) for k, v in given.items() if v}
        levies = [{k: text(v[i]) for k, v in split.items()} | ({"stt_in": 1} if count_stt else {}) if split else None for i in range(len(rows))]
        parts = [self.levied(x) if spread else ZERO for x in levies]

        def change(con):
            self._need(con, pid, "write")
            bid = self._broker(con, broker)
            for r, part, levy in zip(rows, parts, levies):
                cost = r["brokerage"] + part
                amount = r["gross"] + cost if r["side"] == "BUY" else max(ZERO, r["gross"] - cost)
                self._insert(con, pid, self._asset(con, r["asset"]), day, r["side"], qty=r["qty"], price=r["price"],
                             brokerage=r["brokerage"], charges=part, amount=amount, broker=bid, contract=contract.strip(),
                             settlement=settlement.strip(), levies=levy)
            self._log(con, "Contract note added", f"{day:%d %b %Y}, {len(rows)} lines", pid)
            return len(rows)
        return self._save(f"{len(rows)} transactions added", self._step(change))

    @staticmethod
    def levied(levies: dict | None) -> Decimal:
        """The part of a line's charges that counts in its cost."""
        return sum((Decimal(v) for k, v in (levies or {}).items() if k != "stt_in" and (k != "stt" or levies.get("stt_in"))), ZERO)

    def spread_charges(self, tids: Iterable[int], on: bool) -> int:
        """Count the charges of these contract notes' lines in what each cost or brought, or take them out again. Returns the lines changed."""
        def change(con):
            n = 0
            rows = [r for tid in tids for r in con.execute("SELECT * FROM txn WHERE id=? AND levies IS NOT NULL", (tid,))]
            if not rows:
                raise EntryError("None of these lines has charges of its own.")
            for r in rows:
                self._need(con, r["portfolio_id"], "write")
                part = self.levied(json.loads(r["levies"])) if on else ZERO
                more = part - Decimal(r["charges"])
                if not more:
                    continue
                amount = Decimal(r["amount"]) + (more if r["kind"] == "BUY" else -more)
                con.execute("UPDATE txn SET charges=?, amount=? WHERE id=?", (text(part), text(max(ZERO, amount)), r["id"]))
                n += 1
            if n:
                self._log(con, "Charges counted in cost" if on else "Charges taken out of cost", f"{n} lines")
            return n
        return self._save("charges", self._step(change))

    def add(self, pid: int, kind: str, asset: str, day: date, *, qty: Any = 0, amount: Any = 0, price: Any = None,
            ratio: Any = None, note: str = "", other: str = "", other_qty: Any = 0, kept: Any = None, to: int | None = None,
            tds: Any = 0) -> None:
        """Any single transaction. ``other`` is the new share of a merger or demerger; ``kept`` the percentage of cost the
        old share keeps; ``to`` the portfolio that shares move to."""
        qty, amount, ratio = dec(qty), dec(amount), dec(ratio) if ratio is not None else None
        if isinstance(price, str) and not price.strip() and not amount and qty > 0:
            raise EntryError("Enter the price for each. If they cost nothing, enter 0.")
        if price is not None and not amount:
            amount = qty * dec(price)
        self._check(kind, day, qty, amount, ratio)
        tds = self._taken(kind, amount, tds)
        each = dec(price) if price is not None else (amount / qty if qty else ZERO)

        def change(con):
            self._need(con, pid, "write")
            aid = self._asset(con, asset)
            record = self._live(con, pid)
            held = engine.run(record, day)
            have = held.held(aid)[0]
            if kind in ("DEMERGER", "MERGER"):
                bought, have = have, engine.began(record, day).held(aid)[0]
                if not have:
                    raise EntryError("It was bought on that day itself, and only what was held before counts. Check the dates." if bought else
                                     "This portfolio did not hold that share on that day.")
                more = dec(other_qty)
                if more <= 0:
                    raise EntryError("Enter how many of the new share were received.")
                new = self._asset(con, other)
                if new == aid:
                    raise EntryError("The new share must be a different one.")
                keep = dec(kept) / 100 if kind == "DEMERGER" else None
                if keep is not None and not 0 < keep <= 1:
                    raise EntryError("The part of the cost that stays is between 0 and 100 percent.")
                self._two(con, pid, aid, new, day, kind, have, more, keep, note)
            elif kind == "TRANSFER_OUT":
                if qty > have:
                    raise EntryError(f"Only {text(have)} were held on that day." if have else "None were held on that day.")
                pieces, _ = engine._take(held.lots[aid], qty)
                first = self._insert(con, pid, aid, day, kind, qty=qty, amount=sum((p.cost for p in pieces), ZERO), note=note)
                if to is not None:
                    self._need(con, to, "write")
                    if to == pid:
                        raise EntryError("Choose another portfolio.")
                    con.execute("UPDATE txn SET pair=id WHERE id=?", (first,))
                    for p in pieces:
                        self._insert(con, to, aid, day, "TRANSFER_IN", qty=p.qty, price=p.cost / p.qty, amount=p.cost,
                                     acquired=p.acquired, note=note, pair=first, ratio=(p.base if p.root == aid else ZERO))
            else:
                if kind == "WRITE_OFF" and qty > have:      # a slip of the finger: no missing purchase stands behind it, as behind a sale
                    raise EntryError(f"Only {text(have)} were held on that day." if have else "None were held on that day.")
                if kind == "TRANSFER_IN":
                    raise EntryError("Record the transfer in the portfolio the shares leave.")
                self._insert(con, pid, aid, day, kind, qty=qty, price=each, amount=amount, ratio=ratio, note=note, tds=tds)
            self._log(con, f"{KINDS[kind]} added", f"{asset}, {day:%d %b %Y}", pid)
        self._save("transaction added", self._step(change))

    @staticmethod
    def _taken(kind: str, amount: Decimal, tds: Any) -> Decimal:
        tds = dec(tds)
        if tds and kind not in engine.INCOME or not 0 <= tds <= amount and tds:
            raise EntryError("The tax deducted is a part of the amount received.")
        return tds

    def _two(self, con, pid: int, aid: int, new: int, day: date, kind: str, have: Decimal, more: Decimal, keep: Decimal | None, note: str,
             task: int | None = None) -> None:
        """Both rows of a demerger or merger."""
        first = self._insert(con, pid, aid, day, kind, qty=have if kind == "MERGER" else ZERO, ratio=keep, link=new, note=note, task=task)
        con.execute("UPDATE txn SET pair=id WHERE id=?", (first,))
        self._insert(con, pid, new, day, f"{kind}_IN", qty=more, link=aid, note=note, pair=first, task=task)

    # ── corporate actions ────────────────────────────────────────────────────────────────────────────────────────
    def _due(self, con, pids: Iterable[int], found: list, symbols: dict[int, str], skip: Callable[[tuple], bool]) -> list[corporate.Due]:
        mine = self._rights(con)
        rows = {r["id"]: r for r in con.execute("SELECT * FROM portfolio") if r["id"] in mine}
        person = {p: ("person", r["entity_id"]) if r["entity_id"] else p for p, r in rows.items()}
        out: list[corporate.Due] = []
        record: dict[int, list[Txn]] = {}
        rules = {p: corporate.Deduction(dec(r["tds_rate"]) if r["tds_rate"] else None, dec(r["tds_floor"]) if r["tds_floor"] else None)
                 for p, r in rows.items() if r["tds"]}
        for pid in pids:
            record[pid] = self._live(con, pid)
            out += corporate.due(record[pid], found, symbols, pid, skip)
        if {d.portfolio for d in out} & set(rules):
            people = {person[p] for p in record}
            record |= {p: self._live(con, p) for p in rows if p not in record and person[p] in people}
            out = corporate.deduct(out, record, rules, person, skip)
        return out

    def due(self, pids: Iterable[int], found: list, symbols: dict[int, str], out: Iterable[tuple] = ()) -> list[corporate.Due]:
        """What these corporate actions mean for the portfolios that held the shares. ``symbols``: asset → the symbol its actions come under.
        ``out``: the keys of those to be left out, which then do not count for the ones after them."""
        left, pids = set(out), list(pids)
        for pid in pids:
            self.portfolio(pid)
        return sorted(self._due(self.record.con, pids, found, symbols, left.__contains__), key=lambda d: (d.day, d.asset, d.portfolio))

    def apply_actions(self, chosen: list[corporate.Due], found: list, symbols: dict[int, str], what: str) -> int:
        """Record the chosen ones, as one task that can be undone. Each is worked out again on the record as it stands now."""
        want = {d.key for d in chosen}

        def change(con):
            tid = con.execute("INSERT INTO task (what,added,at,user_id) VALUES (?,0,?,?)", (what[:200], _stamp(), self.user_id)).lastrowid
            n = 0
            pids = sorted({d.portfolio for d in chosen})
            for pid in pids:
                self._need(con, pid, "write")
            for d in self._due(con, pids, found, symbols, lambda key: key not in want):
                if d.state != "new" or d.key not in want:
                    continue
                if d.kind in ("DEMERGER", "MERGER"):
                    new = self._asset(con, d.other)
                    if new == d.asset:
                        raise EntryError("The new share must be a different one.")
                    self._two(con, d.portfolio, d.asset, new, d.day, d.kind, d.held, d.qty, d.ratio, d.note, tid)
                else:
                    self._insert(con, d.portfolio, d.asset, d.day, d.kind, qty=d.qty, amount=d.amount, ratio=d.ratio, tds=d.tds, note=d.note, task=tid)
                n += 1
            if not n:
                raise NothingNew("All of these are already here.")
            con.execute("UPDATE task SET added=? WHERE id=?", (n, tid))
            self._log(con, "Corporate actions added", f"{n} · {what}"[:200])
            return tid
        return self._save("corporate actions", change)

    def tasks(self) -> list[dict]:
        """What was added together, latest first: only those that touched this user's portfolios."""
        mine = ",".join(map(str, self.rights())) or "0"
        return [dict(r) for r in self.record.con.execute(
            f"""SELECT k.*, u.email FROM task k LEFT JOIN user u ON u.id=k.user_id WHERE undone_at IS NULL
                AND EXISTS (SELECT 1 FROM txn WHERE task_id=k.id AND portfolio_id IN ({mine})) ORDER BY k.id DESC""")]

    def undo_task(self, tid: int) -> int:
        def change(con):
            row = con.execute("SELECT * FROM task WHERE id=?", (tid,)).fetchone()
            if row is None or row["undone_at"]:
                raise EntryError("That was already undone.")
            for r in con.execute("SELECT DISTINCT portfolio_id FROM txn WHERE task_id=?", (tid,)).fetchall():
                self._need(con, r[0], "write")
            for r in con.execute("SELECT portfolio_id, min(date) FROM txn WHERE task_id=? GROUP BY portfolio_id", (tid,)).fetchall():
                self._unlook(con, r[0], date.fromisoformat(r[1]))
            made = [r[0] for r in con.execute("SELECT DISTINCT asset_id FROM txn WHERE task_id=? AND kind LIKE '%_IN'", (tid,))]
            n = con.execute("DELETE FROM txn WHERE task_id=?", (tid,)).rowcount
            for aid in made:            # a new share that came with the task, and has nothing else
                con.execute("""DELETE FROM asset WHERE id=? AND symbol='' AND NOT EXISTS (SELECT 1 FROM txn WHERE asset_id=asset.id OR link=asset.id)
                               AND NOT EXISTS (SELECT 1 FROM price WHERE asset_id=asset.id) AND NOT EXISTS (SELECT 1 FROM alias WHERE asset_id=asset.id)""",
                            (aid,))
            con.execute("UPDATE task SET undone_at=? WHERE id=?", (_stamp(), tid))
            self._log(con, "Corporate actions undone", f"{row['what']}: {n} removed")
            return n
        return self._save("corporate actions undone", change)

    # ── what has been looked at ──────────────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _unlook(con, pid: int, day: date) -> None:
        """Something changed in the past: what companies gave since that day must be looked at again."""
        con.execute("UPDATE looked SET day=min(day,?) WHERE portfolio_id=?", (day.isoformat(), pid))

    def _unheard(self, con, aid: int) -> None:
        for r in con.execute("SELECT portfolio_id, min(date) FROM txn WHERE asset_id=? GROUP BY portfolio_id", (aid,)).fetchall():
            self._unlook(con, r[0], date.fromisoformat(r[1]))

    def looked(self) -> dict[int, date]:
        """Up to which day the corporate actions of each portfolio have all been dealt with."""
        return {r["portfolio_id"]: date.fromisoformat(r["day"]) for r in self.record.con.execute("SELECT * FROM looked")}

    def set_looked(self, pids: Iterable[int], day: date) -> None:
        def change(con):
            for pid in pids:
                self._need(con, pid, "write")
                con.execute("INSERT INTO looked VALUES (?,?) ON CONFLICT DO UPDATE SET day=excluded.day", (pid, day.isoformat()))
        self._save("corporate actions looked at", change)

    def let_be(self, what: str) -> set[tuple[int, str]]:
        """(portfolio, mark) of what someone has said is to be left as it is."""
        mine = self.rights()
        return {(r["portfolio_id"], r["mark"]) for r in self.record.con.execute("SELECT * FROM let_be WHERE what=?", (what,)) if r["portfolio_id"] in mine}

    def set_let_be(self, what: str, marks: Iterable[tuple[int, str]], on: bool = True) -> None:
        """Leave these as they are; or, with ``on`` false, ask about them again."""
        marks = list(marks)

        def change(con):
            for pid, mark in marks:
                self._need(con, pid, "write")
                if on:
                    con.execute("INSERT OR IGNORE INTO let_be VALUES (?,?,?,?,?)", (pid, what, mark, _stamp(), self.user_id))
                else:
                    con.execute("DELETE FROM let_be WHERE portfolio_id=? AND what=? AND mark=?", (pid, what, mark))
            self._log(con, "Left as it is" if on else "To be asked again", f"{len(marks)} {what}", marks[0][0] if marks else None)
        self._save("left as it is" if on else "to be asked again", change)

    def checked(self) -> dict[int, dict]:
        """What the broker last said each portfolio holds: the day, the file, and its lines, to be set beside the record as it now stands."""
        mine = self.rights()
        return {r["portfolio_id"]: {"day": date.fromisoformat(r["day"]), "file": r["file"], "at": r["at"], "rows": [
            Row(i, date.fromisoformat(r["day"]), "OPENING", name, dec(qty), symbol=symbol, isin=isin) for i, (name, symbol, isin, qty) in enumerate(json.loads(r["lines"]), 1)]}
            for r in self.record.con.execute("SELECT * FROM checked") if r["portfolio_id"] in mine}

    def set_checked(self, pid: int, day: date, file: str, rows: list[Row]) -> None:
        def change(con):
            self._need(con, pid, "write")
            lines = json.dumps([[r.asset, r.symbol, r.isin, text(r.qty)] for r in rows])
            con.execute("INSERT OR REPLACE INTO checked VALUES (?,?,?,?,?,?)", (pid, day.isoformat(), file[:200], lines, _stamp(), self.user_id))
            self._log(con, "Checked with the broker", f"{file[:200]}, as on {day:%d %b %Y}", pid)
        self._save("checked with the broker", change)

    def odd(self, pids: Iterable[int]) -> list[dict]:
        """Purchases and sales whose amount is more than 5% away from quantity × price, less those said to be right."""
        fine, out, assets = self.let_be("amount"), [], self.assets()
        for pid in pids:
            for r in self._rows(self.record.con, pid):
                if r["kind"] not in ("BUY", "SELL") or not dec(r["price"]):
                    continue
                due, cost = dec(r["qty"]) * dec(r["price"]), dec(r["brokerage"]) + dec(r["charges"])
                mark = f"{r['id']}|{r['qty']}|{r['price']}|{r['amount']}"
                if abs(dec(r["amount"]) - due) - cost > due * Decimal("0.05") and (pid, mark) not in fine:
                    out.append({"id": r["id"], "portfolio_id": pid, "asset_id": r["asset_id"], "asset": assets[r["asset_id"]]["name"], "kind": r["kind"], "mark": mark,
                                "date": date.fromisoformat(r["date"]), "qty": dec(r["qty"]), "price": dec(r["price"]), "amount": dec(r["amount"]), "due": due})
        return out

    def repeated(self, pids: Iterable[int]) -> list[dict]:
        """Purchases, sales and dividends that stand in a portfolio more than once, alike to the paisa, less those said to be right."""
        fine, out, assets = self.let_be("again"), [], self.assets()
        for pid in pids:
            same: dict[tuple, list] = defaultdict(list)
            for r in self._rows(self.record.con, pid):
                if r["kind"] in ("BUY", "SELL", "DIVIDEND"):
                    same[r["date"], r["kind"], r["asset_id"], dec(r["qty"]), dec(r["price"]), dec(r["amount"])].append(r["id"])
            for (day, kind, aid, qty, price, amount), ids in same.items():
                mark = "|".join(map(str, sorted(ids)))
                if len(ids) > 1 and (pid, mark) not in fine:
                    out.append({"id": max(ids), "times": len(ids), "portfolio_id": pid, "asset": assets[aid]["name"], "kind": kind, "mark": mark,
                                "date": date.fromisoformat(day), "qty": qty, "price": price, "amount": amount})
        return out

    def set_tds(self, pid: int, on: bool, rate: Any = "", floor: Any = "") -> None:
        """Whether tax is worked out on this portfolio's dividends; the law's own rate and limit unless others are given."""
        rate, floor = (text(dec(x)) if str(x).strip() else "" for x in (rate, floor))
        if rate and not 0 < dec(rate) <= 40 or floor and dec(floor) < 0:
            raise EntryError("The rate is a percentage up to 40, and the limit an amount.")

        def change(con):
            self._need(con, pid, "write")
            old = con.execute("SELECT tds,tds_rate,tds_floor FROM portfolio WHERE id=?", (pid,)).fetchone()
            con.execute("UPDATE portfolio SET tds=?, tds_rate=?, tds_floor=? WHERE id=?", (int(on), rate, floor, pid))
            self._log(con, "Tax on dividends set", "", pid, before=old)
        self._save("tax on dividends", change)

    def set_tax(self, aid: int, cls: str) -> None:
        """How a share is taxed, when its name does not tell it rightly. Empty: by its name again."""
        if cls and cls not in tax.CLASSES:
            raise EntryError("Choose how it is taxed.")

        def change(con):
            self._need_asset(con, aid)
            old = con.execute("SELECT * FROM asset WHERE id=?", (aid,)).fetchone()
            con.execute("UPDATE asset SET tax=? WHERE id=?", (cls, aid))
            self._log(con, "Tax class set", f"{old['name']}: {tax.CLASSES.get(cls, 'by its name')}", before=old)
        self._save("tax class", change)

    def short_after(self, pid: int, lines: list[tuple[str, Decimal]], day: date) -> list[str]:
        """Which of these sales are for more shares than were held on the day: said before saving, not refused."""
        ids = {a["name"].casefold(): k for k, a in self.assets().items()}
        held = self.book(pid, day)
        want: dict[str, Decimal] = defaultdict(lambda: ZERO)
        shown: dict[str, str] = {}
        for name, qty in lines:
            key = " ".join(name.split()).casefold()
            shown.setdefault(key, name)
            want[key] += qty
        return [shown[k] for k, q in want.items() if q > (held.held(ids[k])[0] if k in ids else ZERO)]

    @staticmethod
    def _was_held(txns: list[Txn], asset: int, day: date, but: int) -> bool:
        """On that day or the evening before, for what is sold on the ex-date itself is still theirs; ``but`` for what one transaction brought."""
        some = [t for t in txns if t.id != but and t.date <= day]
        return any(engine.run(some, d).held(asset)[0] > 0 for d in (day, day - timedelta(days=1)))

    def doubt(self, pid: int, kind: str, name: str, qty: Any, day: date, but: int = 0) -> str:
        """What is odd in an entry that depends on shares held: said before saving, not refused, for a purchase may be missing here. ``but``: the one being changed."""
        if kind == "BUYBACK":
            return f"More of {name} is given back than was held on that day." if self.short_after(pid, [(name, dec(qty))], day) else ""
        if kind not in ("RIGHTS", "BONUS", "SPLIT", "DIVIDEND", "DISTRIBUTION", "REINVEST", "INSTALMENT", "CAPITAL_RETURN"):
            return ""
        aid = next((k for k, a in self.assets().items() if a["name"].casefold() == " ".join(name.split()).casefold()), None)
        if aid is not None and self._was_held(self.txns(pid), aid, day, but):
            if kind in ("SPLIT", "INSTALMENT", "CAPITAL_RETURN") and engine.began([t for t in self.txns(pid) if t.id != but], day).held(aid)[0] <= 0:
                return f"{name} was bought on {day:%d %b %Y} itself, so this would change nothing. Check the date."
            return ""
        then = {"BONUS": " It would stand here as shares that cost nothing.", "SPLIT": " It would change nothing."}.get(kind, "")
        return f"{name} was not held on {day:%d %b %Y} in {self.portfolio(pid)['name']}. Check the share and the date.{then}"

    def stranded(self, drop: Iterable[int] = (), put: Iterable[tuple[int, Txn]] = ()) -> str:
        """What a change would do to sales on record: those left with no purchase behind them, in words, or nothing. ``put``: a portfolio and what
        would stand in it, an id of none for what is new; ``drop``: what would go. Nothing is changed here."""
        gone, put = set(drop), list(put)
        pairs = {r["pair"] for i in gone if (r := self.record.con.execute("SELECT pair FROM txn WHERE id=?", (i,)).fetchone()) and r["pair"]}
        for pair in pairs:              # the other half goes with it
            gone |= {r["id"] for r in self.record.con.execute("SELECT id FROM txn WHERE pair=?", (pair,))}
        out, bare = [], []
        for pid in [p["id"] for p in self.portfolios()]:
            new, had = [replace(t, id=t.id or 10 ** 12 + i) for i, (p, t) in enumerate(put) if p == pid], self.txns(pid)
            if not new and not any(t.id in gone for t in had):
                continue
            left = sorted([t for t in had if t.id not in gone] + new, key=lambda t: (t.date, t.id))
            touched = {t.asset for t in had if t.id in gone} | {t.asset for t in new}
            bare += [t for t in left if t.kind == "BONUS" and t.asset in touched and t.id not in {n.id for n in new}
                     and not self._was_held(left, t.asset, t.date, t.id) and self._was_held(had, t.asset, t.date, t.id)]
            then = engine.run(left, None, not self.portfolio(pid)["trading"])
            was: dict[int, Decimal] = defaultdict(lambda: ZERO)
            more: dict[int, Decimal] = defaultdict(lambda: ZERO)        # of each share: what was missing already may only have moved to another sale
            for s in self.book(pid).shorts:
                was[s.sale_id] += s.qty
                more[s.asset] -= s.qty
            now: dict[int, list] = {}
            for s in then.shorts:
                now.setdefault(s.sale_id, [s, ZERO])[1] += s.qty
                more[s.asset] += s.qty
            out += [(s, q - was[i]) for i, (s, q) in now.items() if q > was[i] and more[s.asset] > 0 and i < 10 ** 12]
        names, out = self.assets(), sorted(out, key=lambda x: x[0].sold)
        free = " ".join(f"The {names[t.asset]['name']} bonus of {t.date:%d %b %Y} would stand as shares that cost nothing." for t in bare[:2])
        return " ".join(x for x in (self._sales_left(out, names), free) if x)

    @staticmethod
    def _sales_left(out: list[tuple[Any, Decimal]], names: dict[int, dict]) -> str:
        if not out:
            return ""
        if len(out) == 1:
            from core.reports import indian
            s, q = out[0]
            left = ", and be left out of the gains" if s.kind != "TRANSFER_OUT" else ""
            whole, dot, part = text(q).partition(".")
            went = _WENT.get(s.kind, "sold")
            return f"{indian(int(whole), 0)}{dot}{part} of the {names[s.asset]['name']} {went} on {s.sold:%d %b %Y} would have no purchase behind them{left}."
        first = ", ".join(f"{names[s.asset]['name']} on {s.sold:%d %b %Y}" for s, _ in out[:3])
        what = "sales" if not any(s.kind in _WENT for s, _ in out) else "entries that take shares out"
        return f"{len(out)} {what} would have no purchase behind them, in whole or part, and be left out of the gains: {first}{f' and {len(out) - 3} more' if len(out) > 3 else ''}."

    def brought(self, what: str, key: int) -> list[int]:
        """The transactions that an import, or a task of corporate actions, brought in."""
        column = {"import": "import_id", "task": "task_id"}[what]
        return [r["id"] for r in self.record.con.execute(f"SELECT id FROM txn WHERE {column}=?", (key,))]

    def takes(self, pid: int, day: date, lines: Iterable[tuple[str, str, Any]], ratio: Decimal | None = None) -> str:
        """The same, of entries of one day not yet made, (kind, share, quantity): a sale of later may have needed the shares they take."""
        ids, put = {a["name"].casefold(): k for k, a in self.assets().items()}, []
        for kind, name, qty in lines:
            aid = ids.get(" ".join(name.split()).casefold())
            if aid is not None and kind in ("BUY", "SELL", "BUYBACK", "WRITE_OFF", "TRANSFER_OUT", "MERGER", "SPLIT"):
                n = self.book(pid, day).held(aid)[0] if kind == "MERGER" else dec(qty)
                put.append((pid, Txn(0, day, kind, aid, n, link=-1 if kind == "MERGER" else None, ratio=ratio)))
        return self.stranded(put=put) if any(t.kind != "BUY" for _, t in put) else ""

    def edit(self, tid: int, *, day: date, qty: Any, price: Any, amount: Any, note: str = "", ratio: Any = None,
             tds: Any = None) -> None:
        def change(con):
            old = con.execute("SELECT * FROM txn WHERE id=?", (tid,)).fetchone()
            if old is None:
                raise EntryError("That transaction is no longer there.")
            self._need(con, old["portfolio_id"], "write")
            if old["kind"] in _PAIRED:
                raise EntryError("This one moves shares between two places. Delete it and enter it again.")
            new_ratio = dec(ratio) if ratio is not None else (Decimal(old["ratio"]) if old["ratio"] else None)
            self._check(old["kind"], day, dec(qty), dec(amount), new_ratio)
            if old["kind"] not in engine.INCOME and (day.isoformat() != old["date"] or dec(qty) != dec(old["qty"]) or new_ratio != (dec(old["ratio"]) if old["ratio"] else None)):
                self._unlook(con, old["portfolio_id"], min(day, date.fromisoformat(old["date"])))
            taken = self._taken(old["kind"], dec(amount), old["tds"] if tds is None else tds)
            con.execute("UPDATE txn SET date=?,qty=?,price=?,amount=?,note=?,tds=?,ratio=? WHERE id=?",
                        (day.isoformat(), text(dec(qty)), text(dec(price)), text(dec(amount)), note.strip(), text(taken),
                         text(new_ratio) if new_ratio is not None else None, tid))
            for a in con.execute("SELECT * FROM assignment WHERE txn_id=? AND qty<>''", (tid,)).fetchall():
                if dec(a["qty"]) >= dec(qty):       # a strategy's part is no more than the whole
                    con.execute("UPDATE assignment SET qty='' WHERE strategy_id=? AND txn_id=?", (a["strategy_id"], tid))
            self._log(con, "Transaction changed", "", old["portfolio_id"], before=old,
                      after=con.execute("SELECT * FROM txn WHERE id=?", (tid,)).fetchone())
        self._save("transaction changed", self._step(change))

    def delete(self, tids: Iterable[int]) -> int:
        """Delete transactions; the other half of a merger, demerger or transfer goes with its first."""
        def change(con):
            n = 0
            for tid in tids:
                row = con.execute("SELECT * FROM txn WHERE id=?", (tid,)).fetchone()
                if row is None:
                    continue
                both = [row] if row["pair"] is None else con.execute("SELECT * FROM txn WHERE pair=?", (row["pair"],)).fetchall()
                for r in both:
                    self._need(con, r["portfolio_id"], "write")
                    con.execute("DELETE FROM txn WHERE id=?", (r["id"],))
                    self._unlook(con, r["portfolio_id"], date.fromisoformat(r["date"]))     # a dividend taken out can be found again
                    self._log(con, "Transaction deleted", "", r["portfolio_id"], before=r)
                    n += 1
            return n
        return self._save("transactions deleted", self._step(change))

    # ── one step back ────────────────────────────────────────────────────────────────────────────────────────────
    _BESIDE = ("assignment", "trade")       # what hangs on a transaction, and goes with it

    def _step(self, change: Callable[[sqlite3.Connection], Any]) -> Callable[[sqlite3.Connection], Any]:
        """The same change, with what it altered kept in ``self.step`` so that ``take_back`` can put it as it was."""
        def both(con):
            def stand():
                return {r["id"]: dict(r) for r in con.execute("SELECT * FROM txn")}
            def hung():
                return {t: [dict(r) for r in con.execute(f"SELECT * FROM {t}")] for t in self._BESIDE}
            was, beside = stand(), hung()
            names = {r["id"] for r in con.execute("SELECT id FROM asset")}
            out = change(con)
            now, after = stand(), hung()
            moved = {k for k in {*was, *now} if was.get(k) != now.get(k)} | {r["txn_id"] for t in self._BESIDE for r in (*beside[t], *after[t])
                                                                            if (r in beside[t]) != (r in after[t])}
            def of(there):
                return [there[k] for k in sorted(moved) if k in there]
            def near(there):
                return {t: [r for r in rows if r["txn_id"] in moved] for t, rows in there.items()}
            self.step = {"was": of(was), "now": of(now), "beside": near(beside), "after": near(after),
                         "names": [r["id"] for r in con.execute("SELECT id FROM asset") if r["id"] not in names]}
            return out
        return both

    def take_back(self, step: dict, what: str) -> int:
        """Undo one step: refused when anything in it has been changed since, by anyone."""
        def change(con):
            was, now = {r["id"]: r for r in step["was"]}, {r["id"]: r for r in step["now"]}
            for k in {*was, *now}:
                there = con.execute("SELECT * FROM txn WHERE id=?", (k,)).fetchone()
                if (dict(there) if there else None) != now.get(k):
                    raise EntryError("It has been changed since, so it cannot be undone from here.")
            order = lambda rows: sorted(map(str, rows))                                                               # noqa: E731
            for table, rows in step["after"].items():
                there = [dict(r) for k in now for r in con.execute(f"SELECT * FROM {table} WHERE txn_id=?", (k,))]
                if order(there) != order(rows):
                    raise EntryError("Its strategy or its file has changed since, so it cannot be undone from here.")
            for r in was.values():
                if r["fp"] and r["id"] not in now and con.execute("SELECT 1 FROM txn WHERE portfolio_id=? AND fp=?", (r["portfolio_id"], r["fp"])).fetchone():
                    raise EntryError("It has come in again from its file since, so there is nothing to bring back.")
                for table, key in (("import", r["import_id"]), ("task", r["task_id"])):
                    if key and (row := con.execute(f"SELECT undone_at FROM {table} WHERE id=?", (key,)).fetchone()) and row[0]:
                        raise EntryError("What it came with has been undone since, so it cannot be brought back from here.")
            for r in [*was.values(), *now.values()]:
                self._need(con, r["portfolio_id"], "write")
                self._unlook(con, r["portfolio_id"], date.fromisoformat(r["date"]))
            for k in now:
                con.execute("DELETE FROM txn WHERE id=?", (k,))
            for r in was.values():
                con.execute(f"INSERT INTO txn ({','.join(r)}) VALUES ({','.join('?' * len(r))})", tuple(r.values()))
            for table, rows in step["beside"].items():
                for r in rows:
                    if table != "assignment" or con.execute("SELECT 1 FROM strategy WHERE id=?", (r["strategy_id"],)).fetchone():
                        con.execute(f"INSERT OR REPLACE INTO {table} ({','.join(r)}) VALUES ({','.join('?' * len(r))})", tuple(r.values()))
            for aid in step["names"]:     # a name that came with the step, and has nothing else
                con.execute("""DELETE FROM asset WHERE id=? AND symbol='' AND NOT EXISTS (SELECT 1 FROM txn WHERE asset_id=asset.id OR link=asset.id)
                               AND NOT EXISTS (SELECT 1 FROM price WHERE asset_id=asset.id) AND NOT EXISTS (SELECT 1 FROM alias WHERE asset_id=asset.id)""", (aid,))
            self._log(con, "Undone", what)
            return len({*was, *now})
        return self._save("undone", change)

    # ── import ───────────────────────────────────────────────────────────────────────────────────────────────────
    @staticmethod
    def _renamed(con, rows: list[Row]) -> list[Row]:
        """The rows under the names their shares have here now."""
        now = {r["said"].casefold(): r["name"] for r in con.execute("""SELECT l.name said, a.name FROM alias l JOIN asset a ON a.id=l.asset_id
                                                                       WHERE source=?""", (_RENAMED,))}
        for r in con.execute("SELECT name FROM asset"):
            now.pop(r["name"].casefold(), None)
        if not now:
            return rows
        name = lambda n: now.get(n.casefold(), n)                                                                    # noqa: E731
        return [replace(r, asset=name(r.asset), link=name(r.link), called=r.called or r.asset) if {r.asset.casefold(), r.link.casefold()} & set(now) else r
                for r in rows]

    @staticmethod
    def _print(rows: list[Row]) -> list[str]:
        """A name for each row that is the same every time the file is read. Two equal trades in a day are two."""
        seen: Counter = Counter()
        out = []
        for r in rows:
            key = "|".join([r.date.isoformat(), r.kind, (r.called or r.asset).casefold(), text(r.qty), text(r.price), text(r.amount)])
            seen[key] += 1
            out.append(hashlib.sha256(f"{key}|{seen[key]}".encode()).hexdigest()[:24])
        return out

    @staticmethod
    def _join(fills: list[tuple[Row, str]]) -> list[Row]:
        """A day's fills of one share, bought or sold, as one line at their average price; MProfit keeps them so."""
        days: dict[tuple, list[tuple[Row, str]]] = defaultdict(list)
        for r, mark in fills:
            days[r.date, r.kind, r.asset.casefold()].append((r, mark))
        out = []
        for got in days.values():
            rows = [r for r, _ in got]
            qty = sum((r.qty for r in rows), ZERO)
            price = sum((r.qty * r.price for r in rows), ZERO) / qty
            first, places = rows[0], {r.exchange for r in rows}
            out.append(Row(first.line, first.date, first.kind, first.asset, qty, price.quantize(Decimal("0.000001")).normalize() + 0,
                           sum((r.amount for r in rows), ZERO), "; ".join(dict.fromkeys(r.note for r in rows if r.note)), first.symbol, first.isin,
                           brokerage=sum((r.brokerage for r in rows), ZERO), exchange=places.pop() if len(places) == 1 else "",
                           marks=[m for _, m in got], fill=True, sure=all(r.sure for r in rows)))
        return out

    def _fresh_fills(self, con, pid: int | None, rows: list[Row], plan: Plan, met: set, whose: str) -> list[Row]:
        """Those whose number is not here yet, joined by day; ``met``: each share's day of which some are here.
        ``whose``: the broker and the client's code, which tell apart what has no number: two accounts can buy alike on one day."""
        have = {r["mark"] for r in con.execute("SELECT mark FROM trade WHERE portfolio_id=?", (pid,))}
        seen: Counter = Counter()
        left = []
        for r in rows:                  # one trade number can come twice, its quantity split between two rates of brokerage
            key = f"{r.trade or f'{whose}|{r.date}|{r.kind}|{r.asset.casefold()}|{text(r.price)}'}|{text(r.qty)}"
            seen[key] += 1
            mark = hashlib.sha256(f"{key}|{seen[key]}".encode()).hexdigest()[:24]
            loose = "~" + mark[:23]         # told by what it is, or by a number that may be written otherwise the next time
            if mark in have or loose in have:
                plan.already += 1
                met.add((r.date.isoformat(), r.kind, r.asset.casefold()))
            else:
                left.append((r, mark if r.trade and r.sure else loose))
        return self._join(left)

    def _plan(self, con, pid: int | None, rows: list[Row], broker: str = "", account: str = "") -> Plan:
        if bad := next((r for r in rows if r.date > today() or r.date.year < 1950), None):
            raise EntryError(f"Line {bad.line} is dated {bad.date.isoformat()}, which cannot be. If day and month are the other way round in this file, "
                             "correct its dates. Nothing was read.")
        for r in rows:
            for name in filter(None, (r.asset, r.link)):
                try:
                    _clean(name, "share")
                except EntryError as e:
                    raise EntryError(f"Line {r.line}, “{name[:40]}”: {e} Nothing was read.") from None
        plan = Plan()
        fills, met = any(r.trade or r.fill for r in rows), set()
        if fills:
            rows = self._fresh_fills(con, pid, rows, plan, met, f"{firm(broker)}|{account.upper()}")
        # A day's trades of which not one number is here: at which exchange, or "" where its numbers cannot be relied on.
        unmet = {day: r.exchange if r.sure else "" for r in rows if r.fill and (day := (r.date.isoformat(), r.kind, r.asset.casefold())) not in met}
        have = {r["fp"] for r in con.execute("SELECT fp FROM txn WHERE portfolio_id=? AND fp IS NOT NULL", (pid,))}
        # What is here by another way: typed by hand, or from another file.
        other = con.execute("""SELECT t.*, a.name, ifnull(b.name, '') by, ifnull(i.account, '') account, (SELECT max(mark NOT LIKE '~%') FROM trade WHERE txn_id=t.id) numbered
                               FROM txn t JOIN asset a ON a.id=t.asset_id LEFT JOIN broker b ON b.id=t.broker_id LEFT JOIN import i ON i.id=t.import_id
                               WHERE t.portfolio_id=?""", (pid,)).fetchall()
        # Another broker's trade, or another account's, is another trade, though it be alike. One that came with its number is told by that. But where one
        # account's trades in a share, on one day and at one exchange, have not one number in common with those here, a number or a name is written
        # otherwise now, and the quantities decide.
        other = [r for r in other if not (broker and r["by"] and firm(r["by"]) != firm(broker)) and not (account and r["account"] and r["account"].upper() != account.upper())
                 and (not fills or r["numbered"] is None or (day := (r["date"], r["kind"], r["name"].casefold())) in unmet
                      and (not r["numbered"] or not unmet[day] or not r["exchange"] or unmet[day] == r["exchange"]))]
        prints = [None] * len(rows) if fills else self._print(rows)
        mine = set(prints) - {None}
        other = [r for r in other if r["fp"] not in mine]
        typed = Counter((r["date"], r["kind"], r["name"].casefold(), Decimal(r["qty"])) for r in other)
        for r, fp in zip(rows, prints):
            key = (r.date.isoformat(), r.kind, r.asset.casefold(), ZERO if r.kind == "SPLIT" else r.qty)
            if fp and fp in have:
                plan.already += 1
            elif typed[key] > 0:
                typed[key] -= 1
                plan.alike.append((r, fp))
            else:
                plan.fresh.append((r, fp))
        self._weigh(plan, typed)
        plan.odd = [r for r, _ in plan.fresh if r.kind in ("BUY", "SELL") and r.price
                    and abs(r.amount - r.qty * r.price) > r.qty * r.price * Decimal("0.05")]
        known = {r["name"].casefold(): r["id"] for r in con.execute("SELECT id, name FROM asset")}
        plan.new_assets = list(dict.fromkeys(r.asset for r, _ in plan.fresh if r.asset.casefold() not in known))
        # What would be sold with nothing behind it, once these rows are in.
        ids = {**known, **{n.casefold(): -i for i, n in enumerate(plan.new_assets, 1)}}
        names = {v: r.asset for r in rows if (v := ids.get(r.asset.casefold())) is not None}
        start = self._live(con, pid) if pid else []
        extra = [Txn(10 ** 9 + i, r.date, r.kind, ids[r.asset.casefold()], r.qty, r.price, r.amount, r.acquired,
                     ids.get(r.link.casefold())) for i, (r, _) in enumerate(plan.fresh)]
        extra = self._splits(plan, start, extra)
        plan.shorts = [(s.sold, names[s.asset], s.qty, s.proceeds) for s in engine.run(start + extra).shorts if s.asset in names]
        return plan

    @staticmethod
    def _splits(plan: Plan, start: list[Txn], extra: list[Txn]) -> list[Txn]:
        """MProfit's export gives a split as all that is held after it, and what that cost. Its ratio is told by what was held the day before;
        where quantity or cost does not agree with that, something is missing, and nothing is guessed."""
        rows = [r for r, _ in plan.fresh]
        for i in sorted((i for i, r in enumerate(rows) if r.kind == "SPLIT"), key=lambda i: rows[i].date):
            r, t = rows[i], extra[i]
            r.ratio = None
            near = next((x for x in start if x.kind == "SPLIT" and x.asset == t.asset and abs((x.date - t.date).days) <= 15), None)
            had, cost = engine.run(x for x in [*start, *extra] if x.asset == t.asset and x.date < t.date and (x.kind != "SPLIT" or x.ratio)).held(t.asset)
            if near is None and had > 0 and abs(cost - r.amount) <= max(Decimal(1), cost / 100):
                part = Fraction(r.qty / had).limit_denominator(10)
                if part > 0 and part != 1 and abs(had * part.numerator / part.denominator - r.qty) < 1:
                    r.ratio = Decimal(part.numerator) / part.denominator
            extra[i] = replace(t, qty=ZERO, amount=ZERO, price=ZERO, ratio=r.ratio)
            if r.ratio is None:
                plan.aside.append(Aside(r.line, f"{r.date:%d/%m/%Y} · Split · {r.asset}", f"A split of {near.date:%d %b %Y} is here already" if near else f"It leaves {text(r.qty)}, which does not agree with the "
                                        f"{text(had)} held before it. Enter it by hand" if had > 0 else "None were held before it. Enter it by hand"))
        plan.fresh = [x for x in plan.fresh if x[0].kind != "SPLIT" or x[0].ratio]
        return [t for t in extra if t.kind != "SPLIT" or t.ratio]

    @staticmethod
    def _weigh(plan: Plan, typed: Counter) -> None:
        """A share's purchases on a day may stand in the record in other pieces, or in part. Then the totals decide."""
        there: Counter = Counter()
        for (day, kind, name, qty), n in typed.items():
            if n > 0 and kind in ("BUY", "SELL"):
                there[day, kind, name] += qty * n
        groups: dict[tuple, list] = defaultdict(list)
        for x in plan.fresh:
            groups[x[0].date.isoformat(), x[0].kind, x[0].asset.casefold()].append(x)
        out = []
        for key, got in groups.items():
            here = there.get(key, ZERO)
            if not here:
                out += got
            elif sum((r.qty for r, _ in got), ZERO) == here:
                plan.alike += got
            else:
                plan.differs += [(r, fp, here) for r, fp in got]
        order = {id(x): i for i, x in enumerate(plan.fresh)}
        plan.fresh = sorted(out, key=lambda x: order[id(x)])

    # ── what brokers' files call things ──────────────────────────────────────────────────────────────────────────
    def templates(self) -> dict[str, tuple[str, dict[str, int], str]]:
        """A file's heading → its name, which column is which, and the broker."""
        return {r["sign"]: (r["name"], json.loads(r["columns"]), r["broker"]) for r in self.record.con.execute("SELECT * FROM template ORDER BY broker, name")}

    def save_template(self, sign: str, name: str, columns: dict[str, int], broker: str = "") -> None:
        broker = _clean(broker, "broker") if (broker or "").strip() else ""
        name = _clean(name, "file")

        def change(con):
            if not any("import" in r for r in self._rights(con).values()) and not self.is_admin:
                raise AccessError("You do not have the right to do that.")
            was = con.execute("SELECT name FROM template WHERE sign=?", (sign,)).fetchone()
            if was and was["name"] != name:                 # the shares' names learnt from its files, and what came in by it, go with it
                con.execute("INSERT OR IGNORE INTO alias SELECT ?, name, asset_id FROM alias WHERE source=?", (name, was["name"]))
                con.execute("UPDATE import SET kind=? WHERE kind=?", (name, was["name"]))
            con.execute("INSERT INTO template (sign,name,columns,broker) VALUES (?,?,?,?) ON CONFLICT DO UPDATE SET name=excluded.name, columns=excluded.columns, broker=excluded.broker",
                        (sign, name, json.dumps(columns), broker))
            self._log(con, "File's columns matched", name)
        self._save("columns matched", change)

    def forget_template(self, sign: str) -> None:
        def change(con):
            if not any("import" in r for r in self._rights(con).values()) and not self.is_admin:
                raise AccessError("You do not have the right to do that.")
            con.execute("DELETE FROM template WHERE sign=?", (sign,))
            self._log(con, "File's columns to be matched again")
        self._save("columns forgotten", change)

    def settle(self, rows: list[Row], listed, full_names: bool = True) -> list[Row]:
        """Rows of a file that names shares in full, under the names they already have here from another kind of file.

        Only where a name is new and certainly means one share that is here. Two names of one file are never made one.
        ``full_names``: a new share the file calls by its symbol gets its full name."""
        have = {r["name"].casefold() for r in self.record.con.execute("SELECT name FROM asset")}
        old = {r["name"].casefold() for r in self.record.con.execute("SELECT name FROM alias WHERE source=?", (_RENAMED,))}
        inside = {n for r in rows for n in (r.asset, r.link) if n}
        first: dict[str, Row] = {}
        for r in rows:
            if r.asset.casefold() not in have | old:
                first.setdefault(r.asset, r)
        means = {n: got[0] for n, got in self.know("", list(first.values()), listed).items()
                 if got[0].casefold() in have or full_names and n.upper() == first[n].symbol.upper()}
        times, here = Counter(means.values()), {n.casefold() for n in inside}
        means = {n: to for n, to in means.items() if times[to] == 1 and to.casefold() not in here}
        return [replace(r, asset=means.get(r.asset, r.asset), link=means.get(r.link, r.link), called=r.called or r.asset)
                if r.asset in means or r.link in means else r for r in rows]

    def know(self, source: str, rows: list[Row], listed) -> dict[str, tuple[str, str, str]]:
        """What the names in a broker's file mean: name → (the share's name in the record, symbol, ISIN). Only what is certain.

        By what it was taken for before; by ISIN; by symbol, or the symbol its full name means; then, for a share new to the record, by the
        exchange's list."""
        from core import listing
        assets = {r["id"]: dict(r) for r in self.record.con.execute("SELECT * FROM asset")}        # all, so that no share is made twice
        said = {r["name"].casefold(): r["asset_id"] for r in self.record.con.execute("SELECT * FROM alias WHERE source=?", (source,))}
        by_isin = {a["isin"]: a for a in assets.values() if a["isin"]}
        by_symbol = {a["symbol"]: a for a in assets.values() if a["symbol"]}
        by_name = {a["name"].casefold(): a for a in assets.values()}
        blank = [a["name"] for a in assets.values() if not a["symbol"]]
        meant = {symbol: by_name[n.casefold()] for n, (symbol, _) in listing.match(blank, listed).items()} if blank and len(listed) else {}
        symbol_of = dict(zip(listed["ISIN"], listed["SYMBOL"])) if len(listed) else {}
        full = listing.match(list({r.asset for r in rows if not r.symbol and not r.isin}), listed) if len(listed) else {}
        now = {r.isin: r.symbol for r in sorted(rows, key=lambda r: r.date) if r.isin and r.symbol}         # renamed within the file: one share, by its latest symbol
        out = {}
        for r in rows:
            if r.asset in out:
                continue
            symbol, isin = (symbol_of.get(r.isin) or now.get(r.isin) or r.symbol, r.isin) if r.symbol or r.isin else full.get(r.asset, ("", ""))
            a = (assets.get(said.get(r.asset.casefold(), -1)) or by_isin.get(isin) or by_symbol.get(symbol) or by_symbol.get(r.symbol)
                 or by_name.get(r.asset.casefold()) or meant.get(symbol))
            if a:
                out[r.asset] = (a["name"], a["symbol"] or symbol, a["isin"] or isin)
            elif symbol and len(listed):        # without the list a new share's name is not known, and it could be here under it
                name = listing.title(symbol, listed, r.asset if r.asset.upper() not in (symbol, r.symbol) else "")
                if name.casefold() in by_name:      # another share by that name: never joined on the name alone
                    name = f"{name} ({symbol})"
                out[r.asset] = (name, symbol if symbol in set(listed["SYMBOL"]) or not r.exchange.startswith("BSE")
                                else f"{symbol}.BO", isin)
        return out

    def told_by_trades(self, rows: list[Row], pids: Iterable[int], broker: str = "", account: str = "") -> dict[str, tuple[dict, int, bool]]:
        """Shares of a file whose very trades are here under another name: the file's name → (the share here, on how many days, whether that is certain).

        MProfit and the brokers name shares differently, and an old name is on no list. The same quantity for the same money, bought or sold on the same
        days, is the same trade, whatever the share is called. Never where both have symbols and these differ, nor for a share the file names itself."""
        assets = {a["id"]: a for a in self.assets().values()}
        rows = [r for r in self._renamed(self.record.con, rows) if r.kind in ("BUY", "SELL")]
        file: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: [ZERO, ZERO]))
        symbols, heard = {r.asset: r.symbol for r in rows}, {r.asset.casefold() for r in rows}
        for r in rows:
            day = file[r.asset][r.date.isoformat(), r.kind]
            day[0], day[1] = day[0] + r.qty, day[1] + r.amount
        best, most = {}, 0
        for pid in pids:
            here: dict[int, dict] = defaultdict(lambda: defaultdict(lambda: [ZERO, ZERO]))
            for t in self.record.con.execute("""SELECT t.asset_id, t.date, t.kind, t.qty, t.amount, ifnull(b.name, '') by, ifnull(i.account, '') account FROM txn t
                                                LEFT JOIN broker b ON b.id=t.broker_id LEFT JOIN import i ON i.id=t.import_id
                                                WHERE t.portfolio_id=? AND t.kind IN ('BUY', 'SELL')""", (pid,)):
                if t["asset_id"] in assets and not (broker and t["by"] and firm(t["by"]) != firm(broker)) and not (account and t["account"] and t["account"].upper() != account.upper()):
                    day = here[t["asset_id"]][t["date"], t["kind"]]
                    day[0], day[1] = day[0] + dec(t["qty"]), day[1] + dec(t["amount"])
            named = {assets[a]["name"].casefold(): a for a in here}
            on: dict[tuple, list[int]] = defaultdict(list)
            for a, days in here.items():
                for (day, kind), (qty, _) in days.items():
                    on[day, kind, qty].append(a)
            near = lambda a, key, amount, part: abs(here[a][key][1] - amount) <= max(amount * part, Decimal("0.02"))       # noqa: E731
            met, got = 0, {}
            for name, days in file.items():
                if (own := named.get(name.casefold())) is not None:
                    if n := sum(key in here[own] for key in days):
                        met += n
                        continue
                same = Counter(a for key, (qty, amount) in days.items() for a in on[(*key, qty)] if near(a, key, amount, Decimal("0.005")))
                able = [(n, a) for a, n in same.most_common() if assets[a]["name"].casefold() not in heard
                        and not (assets[a]["symbol"] and symbols[name] and assets[a]["symbol"] != symbols[name])]
                if not able or len(able) > 1 and able[1][0] == able[0][0]:
                    continue
                n, a = able[0]
                first, last = min(d for d, _ in here[a]), max(d for d, _ in here[a])
                if 2 * n < sum(first <= d <= last for d, _ in days):
                    continue
                exact = any(near(a, key, amount, Decimal("0.0005")) and here[a].get(key, [None])[0] == qty for key, (qty, amount) in days.items() if key in here[a])
                got[name] = (assets[a], n, n > 1 or exact)
                met += n
            twice = Counter(a["id"] for a, *_ in got.values())
            got = {k: v for k, v in got.items() if twice[v[0]["id"]] == 1}          # two names of one file are never made one
            if met > most:
                best, most = got, met
        return best

    def learn(self, pid: int, kind: str, names: dict[str, tuple[str, str, str]]) -> None:
        """What a kind of file calls some shares, though it brings no trade: its name → (the share here, symbol, ISIN)."""
        def change(con):
            self._need(con, pid, "import")
            for said, (meant, symbol, isin) in names.items():
                got = con.execute("SELECT * FROM asset WHERE name=?", (meant,)).fetchone()
                if got is None:
                    continue
                self._need_asset(con, got["id"])
                self._asset(con, meant, symbol, isin)
                con.execute("INSERT INTO alias VALUES (?,?,?) ON CONFLICT DO UPDATE SET asset_id=excluded.asset_id", (kind, said, got["id"]))
            self._log(con, "Names of shares kept", f"{kind}: {', '.join(names)}"[:300], pid)
        self._save("names of shares kept", change)

    def doubled(self, pids: Iterable[int]) -> list[tuple[int, dict, dict, int]]:
        """Shares whose trades stand in a portfolio under two names: (portfolio, the one that came later, the other, on how many days)."""
        assets, out = self.assets(), []
        for pid in pids:
            days: dict[tuple, dict[int, list]] = defaultdict(dict)
            for r in self._rows(self.record.con, pid):
                if r["kind"] in ("BUY", "SELL"):
                    got = days[r["date"], r["kind"]].setdefault(r["asset_id"], [ZERO, ZERO, r["import_id"]])
                    got[0], got[1] = got[0] + dec(r["qty"]), got[1] + dec(r["amount"])
            same: Counter = Counter()
            for shares in days.values():
                by: dict = defaultdict(list)
                for a, (qty, amount, iid) in shares.items():
                    by[qty].append((a, amount, iid))
                for alike in by.values():
                    for (a, x, i), (b, y, j) in combinations(alike, 2):
                        if i != j and i and j and abs(x - y) <= max(x, y) / 2000 and not (assets[a]["symbol"] and assets[b]["symbol"]):
                            same[(b, a) if j > i else (a, b)] += 1
            total = Counter(a for shares in days.values() for a in shares)
            out += [(pid, assets[late], assets[old], n) for (late, old), n in same.items() if n > 1 and 2 * n >= total[late]]
        return out

    def where(self, rows: list[Row]) -> tuple[int, Counter]:
        """How many share-days of trades a file has, and how many of them each portfolio holds already: the same quantity for the same amount.

        So that one account's file is not brought into another's portfolio."""
        def total(lines) -> dict:
            out: dict = defaultdict(lambda: [ZERO, ZERO])
            for key, qty, amount in lines:
                out[key][0] += qty
                out[key][1] += amount
            return out
        rows = [r for r in self._renamed(self.record.con, rows) if r.kind in ("BUY", "SELL")]
        file = total(((r.date, r.kind, r.asset.casefold()), r.qty, r.amount) for r in rows)
        names, found = {i: a["name"].casefold() for i, a in self.assets().items()}, Counter()
        for p in self.portfolios():
            here = total(((t.date, t.kind, names[t.asset]), t.qty, t.amount) for t in self.txns(p["id"]) if t.kind in ("BUY", "SELL"))
            if n := sum(key in here and here[key][0] == qty and abs(here[key][1] - amount) <= amount / 200 for key, (qty, amount) in file.items()):
                found[p["id"]] = n
        return len(file), found

    def plan(self, pid: int | None, rows: list[Row], broker: str = "", account: str = "") -> Plan:
        if pid is not None and not self.can(pid, "import"):
            raise AccessError("You do not have the right to import here.")
        return self._plan(self.record.con, pid, self._renamed(self.record.con, rows), broker, account)

    def import_rows(self, pid: int, given: list[Row], file: str, kind: str, aside: int = 0, also_alike: bool = False,
                    also_differs: bool = False, broker: str = "", account: str = "", names: dict[str, str] | None = None) -> int:
        """Add what the record does not have yet. Returns the import's number. ``account``: the client's code in the file, and
        ``names``: what the file calls a share → what the record does. Both are remembered for the next file of this kind."""
        def change(con):
            self._need(con, pid, "import")
            rows = self._renamed(con, given)
            if account and (whose := self._whose(con, broker, account)) not in (None, pid):
                name = con.execute("SELECT name FROM portfolio WHERE id=?", (whose,)).fetchone()["name"] if "read" in self._rights(con).get(whose, ()) else "another portfolio"
                raise EntryError(f"{f'{broker} {account}'.strip()} is the account of {name}, so its trades cannot go elsewhere.")
            plan = self._plan(con, pid, rows, broker, account)
            todo = plan.fresh + ([x for x in plan.alike if x[0].kind != "SPLIT"] if also_alike else []) + ([(r, fp) for r, fp, _ in plan.differs] if also_differs else [])
            if not todo:
                raise NothingNew("Everything in this file is already here.")
            iid = con.execute("INSERT INTO import (portfolio_id,file,kind,rows,added,aside,at,user_id,account,upto) VALUES (?,?,?,?,?,?,?,?,?,?)",
                              (pid, file[:200], kind, len(rows), len(todo), aside + len(plan.aside), _stamp(), self.user_id, account.upper(), max(r.date for r in rows).isoformat())).lastrowid
            order = {id(r): i for i, r in enumerate(rows)}
            bid = self._broker(con, broker)
            firsts: dict[tuple, int] = {}
            for r, fp in sorted(todo, key=lambda x: (x[0].date, order.get(id(x[0]), x[0].line))):
                aid = self._asset(con, r.asset, r.symbol, r.isin, iid)
                link = self._asset(con, r.link, import_id=iid) if r.link else None
                qty, price, amount = (ZERO, ZERO, ZERO) if r.kind == "SPLIT" else (r.qty, r.price, r.amount)
                tid = self._insert(con, pid, aid, r.date, r.kind, qty=qty, price=price, amount=amount, ratio=r.ratio, acquired=r.acquired,
                                   link=link, note=r.note, fp=fp, import_id=iid, brokerage=r.brokerage, exchange=r.exchange, broker=bid)
                con.executemany("INSERT INTO trade VALUES (?,?,?)", [(pid, m, tid) for m in r.marks])
                if link is not None:
                    key = (r.date, *sorted((aid, link)))
                    con.execute("UPDATE txn SET pair=? WHERE id=?", (firsts.setdefault(key, tid), tid))
            if account:
                if self._whose(con, broker, account) is None:
                    self._add_client(con, pid, broker, account.upper(), iid)            # one that is registered stays where it is
            for said, meant in (names or {}).items():
                got = con.execute("SELECT id FROM asset WHERE name=?", (meant,)).fetchone()
                if got:
                    con.execute("INSERT INTO alias VALUES (?,?,?) ON CONFLICT DO UPDATE SET asset_id=excluded.asset_id", (kind, said, got["id"]))
            self._log(con, "Import", f"{file[:200]}: {len(todo):,} of {len(rows):,} added", pid)
            return iid
        return self._save(f"import: {len(given)} rows read", change)

    def _groundless(self, con, pid: int) -> int:
        """Take out the corporate actions that Samhita added for shares which, now that a file is undone, were never held on the day before."""
        n = 0
        while True:                     # a dividend on bonus shares goes once the bonus has gone
            rows = self._rows(con, pid)
            txns = [_txn(r) for r in rows]
            gone = [r for r in rows if r["task_id"] and not r["kind"].endswith("_IN")
                    and engine.run((t for t in txns if t.date < date.fromisoformat(r["date"])), None).held(r["asset_id"])[0] <= 0]
            if not gone:
                return n
            for r in gone:
                n += con.execute("DELETE FROM txn WHERE id=? OR (pair IS NOT NULL AND pair=?)", (r["id"], r["pair"])).rowcount

    def imports(self) -> list[dict]:
        names = {p["id"]: p["name"] for p in self.portfolios()}
        return [{**dict(r), "portfolio": names[r["portfolio_id"]]} for r in self.record.con.execute(
            "SELECT i.*, u.email FROM import i LEFT JOIN user u ON u.id=i.user_id ORDER BY i.id DESC") if r["portfolio_id"] in names]

    def undo_import(self, iid: int) -> int:
        def change(con):
            row = con.execute("SELECT * FROM import WHERE id=?", (iid,)).fetchone()
            if row is None or row["undone_at"]:
                raise EntryError("That import was already undone.")
            self._need(con, row["portfolio_id"], "import")
            if first := con.execute("SELECT min(date) FROM txn WHERE import_id=?", (iid,)).fetchone()[0]:
                self._unlook(con, row["portfolio_id"], date.fromisoformat(first))
            n = con.execute("DELETE FROM txn WHERE import_id=?", (iid,)).rowcount
            n += self._groundless(con, row["portfolio_id"])
            con.execute("""DELETE FROM asset WHERE import_id=? AND NOT EXISTS (SELECT 1 FROM txn WHERE asset_id=asset.id OR link=asset.id)
                           """, (iid,))
            con.execute("UPDATE import SET undone_at=? WHERE id=?", (_stamp(), iid))
            # A code learnt from files goes with the last of them: one undone because it went to the wrong place is not led there again.
            con.execute("""DELETE FROM client WHERE import_id IS NOT NULL AND portfolio_id=? AND code=? AND NOT EXISTS
                           (SELECT 1 FROM import WHERE portfolio_id=client.portfolio_id AND upper(account)=upper(client.code) AND undone_at IS NULL)""", (row["portfolio_id"], row["account"]))
            self._log(con, "Import undone", f"{row['file']}: {n:,} removed", row["portfolio_id"])
            return n
        return self._save("import undone", change)

    # ── what is held ─────────────────────────────────────────────────────────────────────────────────────────────
    def symbols(self, scope: Scope) -> tuple[str, ...]:
        assets = self.assets()
        held = {a for p in self.members(scope) for a in self.book(p).lots}
        return tuple(sorted({assets[a]["symbol"] for a in held if assets[a]["symbol"]}))

    def holdings(self, scope: Scope, quotes: dict[str, tuple[float, float]], upto: date | None = None) -> list[Holding]:
        """What the chosen portfolios hold, each share once, valued at the market, else by hand, else at cost.

        ``quotes``: symbol, or "name:" and the name of a share that has none → (last price, previous close); a previous close
        that is not a number means no change is known."""
        assets = self.assets()
        by_hand: dict[int, Decimal] = {}
        on, fair = upto or date.max, engine.FAIR_DAY      # that day's price is set for tax, and says nothing of what a share is worth years after
        for r in self.record.con.execute("SELECT * FROM price WHERE date<=? AND (date<>? OR ?) ORDER BY date",
                                         (on.isoformat(), fair.isoformat(), on < date(2018, 4, 1))):
            by_hand[r["asset_id"]] = Decimal(r["price"])
        out: dict[int, Holding] = {}
        cash: dict[int, list] = defaultdict(list)
        for pid in self.members(scope):
            book = self.book(pid, upto)
            for aid, (qty, cost) in book.holdings().items():
                a = assets[aid]
                h = Holding(aid, a["name"], a["symbol"], a["cls"], qty, cost, portfolio=pid)
                last, prev = quotes.get(a["symbol"] or f"name:{a['name']}", (None, None))
                if last is not None and last == last:
                    h.price, h.source = Decimal(str(last)), "market"
                    h.prev = Decimal(str(prev)) if prev is not None and prev == prev else None
                elif aid in by_hand:
                    h.price, h.source = by_hand[aid], "hand"
                h.value = qty * h.price if h.price is not None else cost
                h.today = qty * (h.price - h.prev) if h.price is not None and h.prev is not None else ZERO
                total = out.setdefault(aid, Holding(aid, h.name, h.symbol, h.cls, ZERO, ZERO, h.price, h.prev, h.source))
                total.qty, total.cost = total.qty + qty, total.cost + cost
                total.value, total.today = total.value + h.value, total.today + h.today
                total.parts.append(h)
        end = upto or today()
        for pid in self.members(scope):             # one that has sold all it had of a share earned on it too
            book, txns = self.book(pid, upto), self.txns(pid)
            for aid in {t.asset for t in txns} & set(out):
                cash[aid] += engine.flows(txns, book, aid, upto)
        for aid, h in out.items():
            h.xirr = engine.xirr([*cash[aid], (end, h.value)])
        return sorted(out.values(), key=lambda h: h.name.casefold())

    def returns(self, scope: Scope, value: Decimal, upto: date | None = None, asset: int | None = None) -> dict[str, Any]:
        """Money in and out of the chosen portfolios since the beginning, or of one share in them, with what stands now."""
        cash, income, realised = [], ZERO, ZERO
        for pid in self.members(scope):
            book, txns = self.book(pid, upto), self.txns(pid)
            cash += engine.flows(txns, book, asset, upto)
            income += sum((t.amount for t in txns if t.kind in engine.INCOME and asset in (None, t.asset) and (upto is None or t.date <= upto)), ZERO)
            realised += sum((m.gain for m in book.matches if asset in (None, m.asset)), ZERO)
        end = upto or today()
        return {"in": -sum((a for _, a in cash if a < 0), ZERO), "gain": value + sum((a for _, a in cash), ZERO),
                "income": income, "realised": realised, "xirr": engine.xirr([*cash, (end, value)])}

    def unmatched(self, scope: Scope) -> list[dict]:
        """Sales with no purchase behind them."""
        assets, names = self.assets(), {p: self.portfolio(p)["name"] for p in self.members(scope)}
        return [{"date": s.sold, "kind": s.kind, "asset": assets[s.asset]["name"], "asset_id": s.asset, "qty": s.qty, "proceeds": s.proceeds, "portfolio": names[p],
                 "portfolio_id": p} for p in self.members(scope) for s in self.book(p).shorts]

    # ── users ────────────────────────────────────────────────────────────────────────────────────────────────────
    def users(self) -> list[dict]:
        self._need_admin(self.record.con)
        out = []
        for u in self.record.con.execute("SELECT id,email,name,role,active,password IS NOT NULL joined FROM user ORDER BY role='user', email"):
            grid = [dict(r) for r in self.record.con.execute("SELECT * FROM access WHERE user_id=?", (u["id"],))]
            out.append({**dict(u), "access": grid})
        return out

    def add_user(self, email: str, role: str, grid: list[dict]) -> str:
        """Returns the one-time code to pass on."""
        email = access.clean_email(email)
        code, hashed, until = access.invite_fields()

        def change(con):
            self._need_admin(con, owner=role != "user")
            if role not in ("admin", "user"):
                raise EntryError("There is one owner.")
            if con.execute("SELECT 1 FROM user WHERE email=?", (email,)).fetchone():
                raise EntryError("That email already has a user.")
            uid = con.execute("INSERT INTO user (email,role,invite,invite_until,session_key) VALUES (?,?,?,?,?)",
                              (email, role, hashed, until, secrets.token_hex(16))).lastrowid
            self._grid(con, uid, grid)
            self._log(con, "User added", email)
        self._save("user added", change)
        return code

    def never_here(self, uid: int, con: sqlite3.Connection | None = None) -> bool:
        """Added, and has never been in: nothing in the record is theirs. A new code takes the password away, so its lack alone does not tell."""
        con = con or self.record.con
        u = con.execute("SELECT role, password IS NULL out FROM user WHERE id=?", (uid,)).fetchone()
        return bool(u and u["out"] and u["role"] != "owner"
                    and not con.execute("SELECT 1 FROM audit WHERE user_id=?", (uid,)).fetchone())

    def remove_user(self, uid: int) -> None:
        def change(con):
            u = con.execute("SELECT email, role FROM user WHERE id=?", (uid,)).fetchone()
            self._need_admin(con, owner=bool(u and u["role"] != "user"))
            if not u or not self.never_here(uid, con):
                raise EntryError("They have been in Samhita. Stop their access instead, so that the list of changes keeps their name.")
            con.execute("DELETE FROM user WHERE id=?", (uid,))
            self._log(con, "User taken off the list", u["email"])
        self._save("user taken off the list", change)

    @staticmethod
    def _grid(con, uid: int, grid: list[dict]) -> None:
        con.execute("DELETE FROM access WHERE user_id=?", (uid,))
        for g in grid:
            if g.get("can_read") or g.get("can_write") or g.get("can_import"):
                con.execute("INSERT INTO access VALUES (?,?,?,?,?,?)", (uid, g.get("family_id"), g.get("portfolio_id"), 1,
                                                                       int(bool(g.get("can_write"))), int(bool(g.get("can_import")))))

    def _other(self, con, uid: int) -> sqlite3.Row:
        """Another user this one may manage: an admin manages users; only the owner manages admins."""
        row = con.execute("SELECT * FROM user WHERE id=?", (uid,)).fetchone()
        self._need_admin(con, owner=row is not None and row["role"] != "user")
        if row is None or row["role"] == "owner":
            raise EntryError("The owner's rights cannot be changed here.")
        return row

    def set_access(self, uid: int, role: str, grid: list[dict]) -> None:
        def change(con):
            row = self._other(con, uid)
            if role not in ("admin", "user"):
                raise EntryError("There is one owner.")
            if role == "admin":
                self._need_admin(con, owner=True)
            before = {"role": row["role"], "access": [dict(r) for r in con.execute("SELECT * FROM access WHERE user_id=?", (uid,))]}
            con.execute("UPDATE user SET role=? WHERE id=?", (role, uid))
            self._grid(con, uid, grid if role == "user" else [])
            self._log(con, "Access changed", row["email"], before=before, after={"role": role, "access": grid})
        self._save("access changed", change)

    def new_code(self, uid: int) -> str:
        """For a user who has not joined yet, or has lost the password. Ends their sign-ins."""
        code, hashed, until = access.invite_fields()

        def change(con):
            row = self._other(con, uid)
            con.execute("UPDATE user SET invite=?, invite_until=?, password=NULL, session_key=? WHERE id=?",
                        (hashed, until, secrets.token_hex(16), uid))
            self._log(con, "New code made", row["email"])
        self._save("code made", change)
        return code

    def set_active(self, uid: int, active: bool) -> None:
        def change(con):
            row = self._other(con, uid)
            con.execute("UPDATE user SET active=?, session_key=? WHERE id=?", (int(active), secrets.token_hex(16), uid))
            self._log(con, "User let back" if active else "User stopped", row["email"])
        self._save("user changed", change)

    def hand_over(self, uid: int) -> None:
        def change(con):
            self._need_admin(con, owner=True)
            row = con.execute("SELECT * FROM user WHERE id=? AND active=1 AND password IS NOT NULL", (uid,)).fetchone()
            if row is None or uid == self.user_id:
                raise EntryError("Choose a user who has signed in at least once.")
            con.execute("UPDATE user SET role='admin' WHERE id=?", (self.user_id,))
            con.execute("UPDATE user SET role='owner' WHERE id=?", (uid,))
            con.execute("DELETE FROM access WHERE user_id=?", (uid,))
            self._log(con, "Ownership handed over", row["email"])
        self._save("ownership handed over", change)

    def change_password(self, old: str, new: str) -> None:
        """Ends every sign-in made with the old one."""
        access.check_new_password(new)
        hashed = access.hash_secret(new)

        def change(con):
            if not access.check_secret(old, self._user(con)["password"]):
                raise AccessError("The present password is not right.")
            con.execute("UPDATE user SET password=?, session_key=? WHERE id=?", (hashed, secrets.token_hex(16), self.user_id))
            self._log(con, "Password changed")
        self._save("password changed", change)

    def sign_out_everywhere(self) -> None:
        self._save("signed out", lambda con: con.execute("UPDATE user SET session_key=? WHERE id=?",
                                                         (secrets.token_hex(16), self.user_id)))

    # ── settings, history ────────────────────────────────────────────────────────────────────────────────────────
    def settings(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self.record.con.execute("SELECT * FROM setting")}

    def set_settings(self, values: dict[str, str]) -> None:
        def change(con):
            self._need_admin(con)
            old = {r["key"]: r["value"] for r in con.execute("SELECT * FROM setting")}
            con.executemany("INSERT INTO setting VALUES (?,?) ON CONFLICT DO UPDATE SET value=excluded.value", list(values.items()))
            if any(old.get(k, "") != v for k, v in values.items()):
                self._log(con, "Heading of the reports changed", "", before={_HEADING.get(k, k): old.get(k, "") for k in values}, after={_HEADING.get(k, k): v for k, v in values.items()})
        self._save("settings changed", change)

    def audit(self, limit: int = 500) -> list[dict]:
        self._need_admin(self.record.con)
        return [dict(r) for r in self.record.con.execute(
            """SELECT a.*, u.email, p.name portfolio FROM audit a LEFT JOIN user u ON u.id=a.user_id
               LEFT JOIN portfolio p ON p.id=a.portfolio_id ORDER BY a.id DESC LIMIT ?""", (limit,))]

    def versions(self) -> list[dict]:
        self._need_admin(self.record.con, owner=True)
        return self.record.store.versions()

    def restore(self, ref: str) -> None:
        self._need_admin(self.record.con, owner=True)
        self.record.restore(ref, "earlier version restored", self._people, self._put_back)

    @staticmethod
    def _people(con) -> dict[str, list[tuple]]:
        """Who may enter, and the trail: what an earlier version must not bring back, or a user stopped since would return."""
        return {"user": [tuple(r) for r in con.execute("SELECT * FROM user")], "audit": [tuple(r) for r in con.execute("SELECT * FROM audit")],
                "access": [tuple(r) for r in con.execute("SELECT * FROM access")], "places": Desk._places(con)}

    @staticmethod
    def _places(con) -> dict[tuple[str, int], str]:
        return {("f", r["id"]): r["name"] for r in con.execute("SELECT * FROM family")} | {
            ("p", r["id"]): r["name"] for r in con.execute("SELECT * FROM portfolio")}

    def _put_back(self, con, kept: dict) -> None:
        here = self._places(con)
        for table in ("access", "user", "audit"):
            con.execute(f"DELETE FROM {table}")
        for table in ("user", "audit"):
            if rows := kept[table]:
                con.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(rows[0]))})", rows)
        for row in kept["access"]:      # a number may have been another portfolio's then: the name must be the same too
            place = ("f", row[1]) if row[1] is not None else ("p", row[2])
            if here.get(place) == kept["places"].get(place) is not None:
                con.execute("INSERT INTO access VALUES (?,?,?,?,?,?)", row)
        self._log(con, "Earlier version restored")

    def copy(self) -> bytes:
        self._need_admin(self.record.con, owner=True)
        return self.record.copy()


# ── before anyone is signed in ───────────────────────────────────────────────────────────────────────────────────────
def has_owner(record: Record) -> bool:
    return record.con.execute("SELECT 1 FROM user WHERE role='owner'").fetchone() is not None


def create_owner(record: Record, email: str, password: str) -> int:
    email = access.clean_email(email)
    access.check_new_password(password)
    hashed = access.hash_secret(password)

    def change(con):
        if con.execute("SELECT 1 FROM user").fetchone():
            raise AccessError("Samhita already has an owner. Sign in instead.")
        return con.execute("INSERT INTO user (email,role,password,session_key) VALUES (?,'owner',?,?)",
                           (email, hashed, secrets.token_hex(16))).lastrowid
    return record.save(change, "owner set up")


def join(record: Record, guard: access.Guard, email: str, code: str, password: str) -> int:
    """First sign-in with a one-time code: the user sets their password and the code ends."""
    access.check_new_password(password)
    hashed = access.hash_secret(password)
    uid = access.accept_invite(record.con, guard, email, code)

    def change(con):
        access.accept_invite(con, guard, email, code)
        con.execute("UPDATE user SET password=?, invite=NULL, invite_until=NULL, session_key=? WHERE id=?",
                    (hashed, secrets.token_hex(16), uid))
        con.execute("INSERT INTO audit (at,user_id,action) VALUES (?,?,'Joined')", (_stamp(), uid))
        return uid
    return record.save(change, "user joined")
