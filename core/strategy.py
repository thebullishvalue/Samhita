"""A strategy or goal: a part of some portfolios, seen as if it were held alone.

A person says which purchases and sales belong to it, whole or in part. What happens to shares by themselves (dividends, bonuses, splits,
mergers, demergers) follows, in the part of the holding that the strategy had the day before.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from core import engine
from core.corporate import together
from core.engine import ZERO, Txn

#: What a person can assign. Everything else follows the shares.
CHOSEN = engine.PURCHASES | engine.SALES | {"TRANSFER_IN", "TRANSFER_OUT"}
_LATE = 75                              # a dividend may be paid when the shares have gone
_SIX = Decimal("0.000001")


def part(txns: list[Txn], chosen: dict[int, Decimal | None]) -> list[Txn]:
    """The transactions of the strategy in one portfolio. ``chosen``: transaction → how many of its shares, or None for all."""
    group = together(txns)
    wanted = {id(group[t.asset]) for t in txns if t.id in chosen}
    lines: dict[int, list[Txn]] = {}
    for t in txns:
        if id(group[t.asset]) in wanted:
            lines.setdefault(id(group[t.asset]), []).append(t)
    out: list[Txn] = []
    for whole in lines.values():
        out += _one(whole, chosen)
    return sorted(out, key=lambda t: (t.date, t.id))


def _one(whole: list[Txn], chosen: dict[int, Decimal | None]) -> list[Txn]:
    mine: list[Txn] = []
    books: dict[tuple[bool, date], engine.Book] = {}
    left = dict(chosen)                 # what arrived in one move may be several purchases, under one line

    def held(of_mine: bool, asset: int, before: date) -> tuple[Decimal, Decimal]:
        key = of_mine, before
        if key not in books:            # what comes later on the day itself is not looked at, so the answer stands
            books[key] = engine.run(t for t in (mine if of_mine else whole) if t.date < before)
        return books[key].held(asset)

    def share(asset: int, day: date) -> Decimal:
        for back in range(0, _LATE + 1, 15):
            before = day - timedelta(days=back)
            all_of_it = held(False, asset, before)[0]
            if all_of_it > 0:
                return min(Decimal(1), held(True, asset, before)[0] / all_of_it)
        return ZERO

    for t in sorted(whole, key=lambda t: (t.date, t.id)):
        if t.kind in CHOSEN:
            if t.id in chosen and t.qty > 0:
                qty = t.qty if left[t.id] is None else min(left[t.id], t.qty)
                if left[t.id] is not None:
                    left[t.id] -= qty
                if qty > 0:
                    f = qty / t.qty
                    mine.append(replace(t, qty=qty, amount=t.amount * f, tds=t.tds * f, ratio=t.ratio * f if t.ratio is not None else None))
            continue
        f = share(t.link if t.kind.endswith("_IN") and t.link else t.asset, t.date)
        if f <= 0:
            continue
        ratio = t.ratio
        if t.kind == "DEMERGER" and ratio is None:      # the amount is the whole portfolio's cost restated; as a rate it fits any part
            cost = held(False, t.asset, t.date)[1]
            ratio = t.amount / cost if cost else Decimal(1)
        mine.append(replace(t, qty=t.qty if f == 1 else (t.qty * f).quantize(_SIX), amount=t.amount * f, tds=t.tds * f, ratio=ratio))
    return _moved(mine)


def _moved(mine: list[Txn]) -> list[Txn]:
    """A transfer takes out of a strategy only what the strategy had there: the rest was never its own, and where it arrives it is money put in."""
    for t in [t for t in mine if t.kind == "TRANSFER_OUT"]:
        if not any(s.asset == t.asset and s.sold == t.date for s in engine.run(mine).shorts):
            continue
        later = {u.id for u in mine if u.kind == "TRANSFER_OUT" and (u.date, u.id) >= (t.date, t.id)}
        had = engine.run(u for u in mine if u.date <= t.date and u.id not in later).held(t.asset)[0]
        i = next(i for i, u in enumerate(mine) if u.id == t.id)
        if had <= 0:
            mine.pop(i)
        elif had < t.qty:
            mine[i] = replace(t, qty=had, amount=t.amount * had / t.qty)
    return mine
