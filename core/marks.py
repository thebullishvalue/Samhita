"""What is laid over the record without changing it: strategies and goals, advisers, benchmarks, and each user's saved reports."""

from __future__ import annotations

import json
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

from core import indices
from core.access import AccessError


class EntryError(Exception):
    """What was entered cannot be saved. The message is for the reader."""


GONE = "It is no longer there: someone else has just deleted it."


def still_there(found):
    """What was looked for, or how many lines were changed. Nothing: someone else deleted it, and "Saved" would be untrue."""
    if not found:
        raise EntryError(GONE)
    return found


def clean(name: str, what: str) -> str:
    name = " ".join(str(name or "").split())
    if not name:
        raise EntryError(f"Enter a name for the {what}.")
    if len(name) > 120:
        raise EntryError(f"That name for the {what} is too long.")
    return name


#: A strategy's part of a portfolio goes by a number of its own, below nought, wherever a portfolio's number is used to read.
_STEP = 1_000_000
_KEEP = 200                             # reports remembered for each user


class Marks:
    """Part of ``Desk``, which gives it the record, the rights and the saving."""

    # ── strategies and goals ─────────────────────────────────────────────────────────────────────────────────────
    @staticmethod
    def real(pid: int) -> int:
        return -pid % _STEP if pid < 0 else pid

    def strategies(self, family: int) -> list[dict]:
        """For those who may see the family, as groups are."""
        if not self.can_family(family, "read"):
            return []
        return [dict(r) for r in self.record.con.execute(
            """SELECT s.*, (SELECT count(*) FROM assignment WHERE strategy_id=s.id) lines FROM strategy s WHERE family_id=? ORDER BY name""", (family,))]

    def strategy(self, sid: int) -> dict:
        for f in self.families():
            for s in self.strategies(f["id"]):
                if s["id"] == sid:
                    return s
        raise AccessError("That strategy is not open to you.")

    def strategy_places(self, sid: int) -> list[int]:
        self.strategy(sid)
        mine = self.rights()
        return self._memo(("strategy", sid), lambda: [-(sid * _STEP + r[0]) for r in self.record.con.execute(
            "SELECT DISTINCT portfolio_id FROM assignment JOIN txn ON txn.id=txn_id WHERE strategy_id=? ORDER BY 1", (sid,)) if r[0] in mine])

    def strategy_txns(self, code: int) -> list:
        from core.strategy import part
        chosen = {r["txn_id"]: Decimal(r["qty"]) if r["qty"] else None for r in self.record.con.execute(
            "SELECT * FROM assignment WHERE strategy_id=?", (-code // _STEP,))}
        return part(self.txns(self.real(code)), chosen)

    def _over(self, con, family: int) -> None:
        if not self._family_right(con, family, "write"):
            raise AccessError("You do not have the right to do that.")

    def _strategy(self, con, sid: int):
        row = con.execute("SELECT * FROM strategy WHERE id=?", (sid,)).fetchone()
        if row is None:
            raise EntryError("That strategy is no longer there.")
        self._over(con, row["family_id"])
        return row

    def save_strategy(self, family: int, name: str, goal: bool = False, sid: int | None = None) -> int:
        name = clean(name, "goal" if goal else "strategy")

        def change(con):
            self._over(con, family)
            key = sid
            if key is None:
                key = con.execute("INSERT INTO strategy (family_id,name,goal) VALUES (?,?,?)", (family, name, int(goal))).lastrowid
            else:
                self._strategy(con, key)
                con.execute("UPDATE strategy SET name=?, goal=? WHERE id=?", (name, int(goal), key))
            self._log(con, "Strategy saved", name)
            return key
        return self._save("strategy saved", change)

    def delete_strategy(self, sid: int) -> None:
        def change(con):
            row = self._strategy(con, sid)
            con.execute("DELETE FROM strategy WHERE id=?", (sid,))
            self._log(con, "Strategy deleted", row["name"])
        self._save("strategy deleted", change)

    def assignable(self, pid: int, assets: Iterable[int] = (), since: str = "", until: str = "9999") -> list[dict]:
        """The purchases, sales and transfers a strategy can be given, of these shares (or all) and days."""
        from core.strategy import CHOSEN
        assets = set(assets)
        return [r for r in self.register(("portfolio", pid)) if r["kind"] in CHOSEN and since <= r["date"] <= until and (not assets or r["asset_id"] in assets)]

    @staticmethod
    def _legs(con, tid: int, family: int) -> list[int]:
        """A transfer inside the family is one thing with two halves: without both, a strategy would lose the shares, or find them."""
        return [tid, *(r[0] for r in con.execute("""SELECT u.id FROM txn t JOIN txn u ON u.pair=t.pair AND u.id<>t.id JOIN portfolio p ON p.id=u.portfolio_id
            WHERE t.id=? AND p.family_id=? AND t.kind IN ('TRANSFER_IN','TRANSFER_OUT')""", (tid, family)))]

    def assign(self, sid: int, tids: Iterable[int], qty: object = None) -> int:
        """Give a strategy these transactions, whole, or ``qty`` shares of a single one."""
        from core.strategy import CHOSEN
        tids = list(dict.fromkeys(tids))
        try:
            part = None if qty in (None, "") else Decimal(str(qty).replace(",", ""))
        except InvalidOperation:
            raise EntryError(f"{qty} is not a number.") from None

        def change(con):
            row = self._strategy(con, sid)
            for tid in tids:
                t = con.execute("SELECT t.*, p.family_id FROM txn t JOIN portfolio p ON p.id=t.portfolio_id WHERE t.id=?", (tid,)).fetchone()
                if t is None or t["family_id"] != row["family_id"] or "read" not in self._rights(con).get(t["portfolio_id"], ()):
                    raise EntryError("A strategy takes transactions of its own family only.")
                if t["kind"] not in CHOSEN:
                    raise EntryError("Only purchases, sales and transfers are assigned. Dividends, bonuses and the like follow the shares by themselves.")
                if part is not None and not (part.is_finite() and 0 < part <= Decimal(t["qty"])):
                    raise EntryError(f"Between one share and the whole {t['qty']}.")
                whole = part is None or part == Decimal(t["qty"])
                for leg in self._legs(con, tid, row["family_id"]):
                    con.execute("INSERT INTO assignment VALUES (?,?,?) ON CONFLICT DO UPDATE SET qty=excluded.qty", (sid, leg, "" if whole else f"{part:f}"))
            self._log(con, "Assigned to strategy", f"{row['name']}: {len(tids)}")
            return len(tids)
        if not tids:
            raise EntryError("There is no purchase or sale among these.")
        return self._save("strategy assigned", change)

    def unassign(self, sid: int, tids: Iterable[int]) -> int:
        def change(con):
            row = self._strategy(con, sid)
            n = sum(con.execute("DELETE FROM assignment WHERE strategy_id=? AND txn_id=?", (sid, leg)).rowcount
                    for t in tids for leg in self._legs(con, t, row["family_id"]))
            self._log(con, "Taken from strategy", f"{row['name']}: {n}")
            return n
        return self._save("strategy changed", change)

    def assigned(self, sid: int) -> dict[int, str]:
        self.strategy(sid)
        return {r["txn_id"]: r["qty"] for r in self.record.con.execute("SELECT * FROM assignment WHERE strategy_id=?", (sid,))}

    # ── advisers ─────────────────────────────────────────────────────────────────────────────────────────────────
    def advisers(self) -> list[dict]:
        """All for an admin; for others only the names on what they may see."""
        rows = [dict(r) for r in self.record.con.execute("SELECT * FROM adviser ORDER BY name")]
        if self.is_admin:
            return rows
        seen = {a for (p, _), a in self.advised().items()}
        return [{"id": r["id"], "name": r["name"], "email": "", "phone": ""} for r in rows if r["id"] in seen]

    def save_adviser(self, name: str, email: str = "", phone: str = "", aid: int | None = None) -> int:
        name = clean(name, "adviser")
        if name.casefold() == "no adviser":
            raise EntryError("That is what stands where there is none. Choose another name.")

        def change(con):
            self._need_admin(con)
            if aid is None:
                key = con.execute("INSERT INTO adviser (name,email,phone) VALUES (?,?,?)", (name, email.strip()[:200], phone.strip()[:60])).lastrowid
            else:
                key = aid
                still_there(con.execute("UPDATE adviser SET name=?,email=?,phone=? WHERE id=?", (name, email.strip()[:200], phone.strip()[:60], aid)).rowcount)
            self._log(con, "Adviser saved", name)
            return key
        return self._save("adviser saved", change)

    def delete_adviser(self, aid: int) -> None:
        def change(con):
            self._need_admin(con)
            old = still_there(con.execute("SELECT name FROM adviser WHERE id=?", (aid,)).fetchone())
            con.execute("DELETE FROM adviser WHERE id=?", (aid,))
            self._log(con, "Adviser deleted", old["name"])
        self._save("adviser deleted", change)

    def advised(self) -> dict[tuple[int, int | None], int]:
        """(portfolio, share, or None for the whole portfolio) → adviser."""
        mine = self.rights()
        return self._memo(("advised",), lambda: {(r["portfolio_id"], r["asset_id"]): r["adviser_id"]
                                                 for r in self.record.con.execute("SELECT * FROM advised") if r["portfolio_id"] in mine})

    def adviser_of(self, pid: int, asset: int) -> str:
        got, pid = self.advised(), self.real(pid)
        key = got.get((pid, asset)) or got.get((pid, None))
        return next((a["name"] for a in self.advisers() if a["id"] == key), "No adviser")

    def tag(self, pid: int, assets: Iterable[int], adviser: int | None) -> None:
        """Say who advised on these shares, or with none given on the whole portfolio. No adviser takes the tag away."""
        assets = list(assets) or [None]

        def change(con):
            self._need(con, pid, "write")
            for a in assets:
                con.execute("DELETE FROM advised WHERE portfolio_id=? AND asset_id IS ?", (pid, a))
                if adviser is not None:
                    con.execute("INSERT INTO advised VALUES (?,?,?)", (pid, a, adviser))
            who = con.execute("SELECT name FROM adviser WHERE id=?", (adviser,)).fetchone() if adviser is not None else None
            n = len(assets)
            self._log(con, "Adviser set", f"{who['name'] if who else 'none'}, for {'the whole portfolio' if assets == [None] else f'{n:,} share' + 's' * (n != 1)}", pid)
        self._save("adviser set", change)

    def advise(self, adviser: int, pid: int, whole: bool, assets: Iterable[int]) -> None:
        """All that this adviser advised in a portfolio, in place of what stood: on the whole of it, on these shares, or on both."""
        had = {a for (p, a), v in self.advised().items() if p == pid and v == adviser}
        want = {*assets, *([None] if whole else [])}

        def work():
            for some, who in (({a for a in had - want if a}, None), ({a for a in want - had if a}, adviser)):
                if some:
                    self.tag(pid, sorted(some), who)
            if (None in had) != (None in want):
                self.tag(pid, [], adviser if whole else None)
        if had != want:
            self.together("adviser set", work)

    # ── benchmarks ───────────────────────────────────────────────────────────────────────────────────────────────
    def blends(self) -> list[dict]:
        return [{**dict(r), "parts": {k: Decimal(v) for k, v in json.loads(r["parts"]).items()}}
                for r in self.record.con.execute("SELECT * FROM blend ORDER BY name")]

    def save_blend(self, name: str, parts: dict[str, object], bid: int | None = None) -> int:
        name = clean(name, "blend")
        try:
            got = {k: Decimal(str(v)) for k, v in parts.items() if str(v).strip() not in ("", "None")}
        except InvalidOperation:
            raise EntryError("A percentage is not a number.") from None
        if not all(v.is_finite() for v in got.values()):
            raise EntryError("A percentage is not a number.")
        got = {k: v for k, v in got.items() if v}
        if not 2 <= len(got) <= 5 or any(k not in indices.NAMES or v < 0 for k, v in got.items()):
            raise EntryError("Choose two to five indices, each with its percentage.")
        if sum(got.values()) != 100:
            raise EntryError(f"The percentages come to {sum(got.values()).normalize():f}. They must make 100.")

        def change(con):
            self._need_admin(con)
            words = json.dumps({k: str(v) for k, v in got.items()})
            if bid is None:
                key = con.execute("INSERT INTO blend (name,parts) VALUES (?,?)", (name, words)).lastrowid
            else:
                key = bid
                still_there(con.execute("UPDATE blend SET name=?, parts=? WHERE id=?", (name, words, bid)).rowcount)
            self._log(con, "Blend saved", name)
            return key
        return self._save("blend saved", change)

    def delete_blend(self, bid: int) -> None:
        def change(con):
            self._need_admin(con)
            old = still_there(con.execute("SELECT name FROM blend WHERE id=?", (bid,)).fetchone())
            con.execute("DELETE FROM blend WHERE id=?", (bid,))
            con.execute("DELETE FROM benchmark WHERE what=?", (f"blend:{bid}",))
            self._log(con, "Blend deleted", old["name"])
        self._save("blend deleted", change)

    def measures(self) -> dict[str, str]:
        """Every index and blend that can be a benchmark: its key → its name."""
        return {**indices.NAMES, **{f"blend:{b['id']}": f"{b['name']} (blend)" if b["name"] in indices.NAMES.values() else b["name"] for b in self.blends()}}

    def weights(self, what: str) -> dict[str, Decimal]:
        """Index → its part of 100."""
        if what.startswith("blend:"):
            return next((b["parts"] for b in self.blends() if f"blend:{b['id']}" == what), {})
        return {what: Decimal(100)} if what in indices.NAMES else {}

    def benchmarks(self) -> dict[tuple[str, int], str]:
        return {(r["kind"], r["place"]): r["what"] for r in self.record.con.execute("SELECT * FROM benchmark")}

    def set_benchmark(self, kind: str, place: int, what: str) -> None:
        """For a portfolio, a group, a family, or with kind "all" for the rest. Nothing chosen goes back to the wider one."""
        def change(con):
            if kind == "all":
                self._need_admin(con)
            elif kind == "portfolio":
                self._need(con, place, "write")
            else:
                family = place if kind == "family" else (con.execute("SELECT family_id FROM grp WHERE id=?", (place,)).fetchone() or [None])[0]
                self._over(con, family)
            if what and what not in self.measures():
                raise EntryError("Choose an index or a blend.")
            con.execute("DELETE FROM benchmark WHERE kind=? AND place=?", (kind, place))
            if what:
                con.execute("INSERT INTO benchmark VALUES (?,?,?)", (kind, place, what))
            place_name = {"all": "for everything"}.get(kind) or con.execute(f"SELECT name FROM {'grp' if kind == 'group' else kind} WHERE id=?", (place,)).fetchone()["name"]
            self._log(con, "Benchmark set", f"{place_name}: {self.measures()[what] if what else 'as the wider one'}", place if kind == "portfolio" else None)
        self._save("benchmark set", change)

    def benchmark(self, scope: tuple[str, int], family: int) -> str:
        """A portfolio's own, else its group's, else its family's, else everyone's, else the Nifty 50."""
        got, (kind, key) = self.benchmarks(), scope
        way = [scope]
        if kind == "portfolio":
            way += [("group", g["id"]) for g in self.groups(family) if key in g["members"]]
        known = self.measures()
        return next((got[k] for k in (*way, ("family", family), ("all", 0)) if got.get(k) in known), indices.FIRST)

    # ── saved settings, and what was made ────────────────────────────────────────────────────────────────────────
    def saved(self, report: str = "") -> list[dict]:
        """This user's saved settings: a report's, or all of them."""
        return [{**dict(r), "choices": json.loads(r["choices"])} for r in self.record.con.execute(
            "SELECT * FROM saved WHERE user_id=? AND (report=? OR ?='') ORDER BY name", (self.user_id, report, report))]

    def save_choices(self, report: str, name: str, choices: dict) -> None:
        name = clean(name, "settings")

        def change(con):
            self._user(con)
            con.execute("""INSERT INTO saved (user_id,report,name,choices) VALUES (?,?,?,?)
                           ON CONFLICT (user_id,report,name) DO UPDATE SET choices=excluded.choices""", (self.user_id, report, name, json.dumps(choices)))
        self._save("report settings saved", change)

    def forget_choices(self, sid: int) -> None:
        def change(con):
            self._user(con)
            con.execute("DELETE FROM saved WHERE id=? AND user_id=?", (sid, self.user_id))
        self._save("report settings removed", change)

    def note_made(self, at: str, report: str, place: str, days: str, choices: dict) -> None:
        """Remember a report that was downloaded. It waits, and goes in with the next thing saved: a download is not worth a version of its own."""
        self.record.waiting.append((at, self.user_id, report, place, days, json.dumps(choices)))

    def _put_waiting(self, con, rows: list[tuple]) -> None:
        con.executemany("INSERT INTO made (at,user_id,report,place,days,choices) VALUES (?,?,?,?,?,?)", rows)
        for user in {r[1] for r in rows}:
            con.execute("DELETE FROM made WHERE user_id=? AND id NOT IN (SELECT id FROM made WHERE user_id=? ORDER BY id DESC LIMIT ?)", (user, user, _KEEP))

    def made(self) -> list[dict]:
        """This user's downloaded reports, latest first."""
        keys = ("at", "user_id", "report", "place", "days", "choices")
        rows = [dict(zip(keys, r)) for r in reversed(self.record.waiting) if r[1] == self.user_id]
        rows += [dict(r) for r in self.record.con.execute("SELECT * FROM made WHERE user_id=? ORDER BY id DESC", (self.user_id,))]
        return [{**r, "choices": json.loads(r["choices"])} for r in rows]
