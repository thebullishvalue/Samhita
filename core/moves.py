"""What shares moved between portfolios cost, and when they were bought, worked out from the portfolio they left.

A move stands in the record as what left and what arrived. How many is as it was entered; cost and purchase dates depend on what the first
portfolio held, and that may be entered late or mended. So they are read afresh each time, and never kept: what the lines hold is what was
known on the day of entry, and serves only where nothing better is known, as when the purchase is missing."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from core import engine
from core.engine import ZERO, Lot, Txn


@dataclass(slots=True)
class Move:
    out: Txn
    place: int                          # the portfolio they left
    came: list[tuple[int, Txn]]         # portfolio → a line of what arrived; none when they left for good


def _alike(a: Txn, b: Txn) -> bool:
    """Two pieces of what was one purchase: the same day, cost and quantity on 31 January 2018 for each share."""
    return a.acquired == b.acquired and all(abs(x * b.qty - y * a.qty) < Decimal("1e-9") for x, y in ((a.amount, b.amount), (a.ratio, b.ratio)))


def _shared(m: Move, pieces: list[Lot]) -> dict[int, list[Txn]]:
    """The move's own lines, by id, with the purchases they carry. A line that carries several becomes as many, all under its id."""
    found = sum((p.qty for p in pieces), ZERO)
    if not found:
        return {}
    cost = sum((p.cost for p in pieces), ZERO)
    # What is missing is told apart by the engine as a share of the quantity, so the amount is raised to fit.
    out = {m.out.id: [replace(m.out, amount=cost if found == m.out.qty else cost * m.out.qty / found)]}
    left = [[p, p.qty] for p in pieces]
    for _, line in m.came:
        want, some = line.qty, []
        while want > 0 and left:
            p, have = left[0]
            n = min(want, have)
            f = n / p.qty
            x = replace(line, qty=n, amount=p.cost * f, price=p.cost / p.qty, acquired=p.acquired, ratio=p.base * f if p.root == line.asset else ZERO)
            if some and _alike(some[-1], x):
                x = replace(x, qty=x.qty + some[-1].qty, amount=x.amount + some[-1].amount, ratio=x.ratio + some.pop().ratio)
            some.append(x)
            want -= n
            left[0][1] -= n
            if not left[0][1]:
                left.pop(0)
        if want > 0:                    # no purchase is known for these: as they were entered
            f = want / line.qty
            some.append(replace(line, qty=want, amount=line.amount * f, ratio=line.ratio * f if line.ratio is not None else None))
        out[line.id] = some
    return out


def put(txns: Iterable[Txn], known: dict[int, list[Txn]]) -> list[Txn]:
    """The transactions, with the lines of moves as they are now known."""
    return [x for t in txns for x in known.get(t.id, (t,))]


def known(moves: list[Move], record: dict[int, list[Txn]], intraday: dict[int, bool]) -> dict[int, list[Txn]]:
    """Line → what it carries. ``record``: the transactions, as entered, of each portfolio that shares left."""
    until: dict[int, date] = {}
    for m in moves:
        until[m.place] = max(until.get(m.place, m.out.date), m.out.date)
    out: dict[int, list[Txn]] = {}
    for _ in range(len(moves) + 1):     # shares may move on from where they came: each round settles at least the next one
        book = {p: engine.run(put(record[p], out), day, intraday[p]) for p, day in until.items()}
        now: dict[int, list[Txn]] = {}
        for m in moves:
            now |= _shared(m, book[m.place].moved.get(m.out.id, []))
        if now == out:
            break
        out = now
    return out


def total(lines: list[Txn]) -> tuple[Decimal, date | None]:
    """The cost of one line, and its first purchase."""
    return sum((t.amount for t in lines), ZERO), min((t.acquired for t in lines if t.acquired), default=None)
