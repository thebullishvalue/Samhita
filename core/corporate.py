"""What a corporate action means for one portfolio: who held the share the evening before, and what they were given.

Shares are given whole; a part of one is paid in cash by the company, and is not entered here. An action that is already in the record, from
MProfit's export or by hand, is found by its share, kind and day, and is not entered again.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_FLOOR, Decimal

from core import engine
from core.actions import BY_HAND, Action
from core.engine import ZERO, Txn

_PAISA = Decimal("0.01")
#: A bonus, or a dividend's payment, may have been entered on the day it came: up to this long after the ex-date.
_LATE = timedelta(days=75)
#: Kinds that need a person → how they may already stand in the record.
_STANDS_AS = {"DEMERGER": {"DEMERGER"}, "MERGER": {"MERGER"}, "SCHEME": {"MERGER", "DEMERGER"}, "RIGHTS": {"RIGHTS"}, "BUYBACK": {"BUYBACK"},
              "CAPITAL REDUCTION": {"SPLIT", "DEMERGER", "CAPITAL_RETURN"}, "DELISTING": {"WRITE_OFF"}, "DIVIDEND?": {"DIVIDEND"},
              "SPLIT?": {"SPLIT"}, "DISTRIBUTION?": {"DISTRIBUTION", "DIVIDEND"}}
#: A dividend may stand in the record as it was declared, or as it came, less tax of 10% or 7.5%.
_PAID = (Decimal(1), Decimal("0.9"), Decimal("0.925"))
_ORDER = {"SPLIT": 0, "BONUS": 1, "DEMERGER": 3, "MERGER": 4}


@dataclass(frozen=True)
class Deduction:
    """Tax taken from dividends. The law's own rate and yearly limit unless the portfolio has others."""
    rate: Decimal | None = None
    floor: Decimal | None = None

    def on(self, day: date, before: Decimal, now: Decimal, taken: Decimal) -> Decimal:
        """Tax on a dividend, when one company has paid ``before`` in the year already and ``taken`` tax from it."""
        if day < date(2020, 4, 1):      # until then the company paid the tax on dividends itself
            return ZERO
        rate = self.rate if self.rate is not None else Decimal("7.5") if date(2020, 5, 14) <= day <= date(2021, 3, 31) else Decimal(10)
        floor = self.floor if self.floor is not None else Decimal(10000 if day >= date(2025, 4, 1) else 5000)
        if before + now <= floor:
            return ZERO
        if before > floor:              # the limit was passed earlier, and that payment bore the tax of those before it
            return (now * rate / 100).quantize(_PAISA)
        return min(now, max(ZERO, ((before + now) * rate / 100 - taken).quantize(_PAISA)))


@dataclass(frozen=True)
class Due:
    portfolio: int
    asset: int
    day: date
    kind: str                           # as the record names it; one of ``BY_HAND`` when a person must enter it
    held: Decimal
    state: str                          # new, here, differs, hand
    qty: Decimal = ZERO
    amount: Decimal = ZERO
    ratio: Decimal | None = None
    tds: Decimal = ZERO
    other: str = ""
    terms: str = ""
    note: str = ""
    there: Decimal = ZERO               # what the record has, when it differs

    @property
    def key(self) -> tuple:
        return self.portfolio, self.asset, self.day, self.kind, self.terms


def _year(d: date) -> int:
    return d.year if d.month >= 4 else d.year - 1


def _together(txns: list[Txn]) -> dict[int, set[int]]:
    """Each share with those it came from or turned into: one cannot be counted without the others."""
    group: dict[int, set[int]] = {}
    for t in txns:
        a = group.setdefault(t.asset, {t.asset})
        if t.link is not None and t.link not in a:
            b = group.setdefault(t.link, {t.link})
            a |= b
            for x in b:
                group[x] = a
    return group


def due(txns: list[Txn], found: list[Action], symbols: dict[int, str], portfolio: int = 0,
        skip: Callable[[tuple], bool] = lambda key: False) -> list[Due]:
    """What each action found means here, oldest first. One that is new counts for those after it, unless ``skip`` says it is left out.
    Tax on dividends is worked out after, by ``deduct``: it needs all the accounts of a person."""
    assets: dict[str, list[int]] = defaultdict(list)
    for a in {t.asset for t in txns}:
        if symbols.get(a):
            assets[symbols[a]].append(a)
    group = _together(txns)
    mine: dict[int, list[Txn]] = defaultdict(list)      # by the shares that go together
    for t in txns:
        mine[id(group[t.asset])].append(t)
    used: set[int] = set()
    days: dict[tuple, set[date]] = defaultdict(set)     # an entry on the day of another such action is that one's
    for a in found:
        days[a.symbol, "INCOME" if a.kind in ("DIVIDEND", "DISTRIBUTION") else a.kind].add(a.day)
    whole: dict[tuple, list[Decimal]] = defaultdict(list)       # an interim and a final dividend can fall on one day
    for a in found:
        if a.kind in ("DIVIDEND", "DISTRIBUTION"):
            whole[a.symbol, a.day].append(a.value)
    out: list[Due] = []
    for a in sorted((a for a in found if a.symbol in assets), key=lambda a: (a.day, a.symbol, _ORDER.get(a.kind, 2))):
        for aid in assets[a.symbol]:
            near = mine[id(group[aid])]
            held = engine.run((t for t in near if t.date < a.day), None).held(aid)[0]
            if held <= 0:
                continue
            if a.kind == "BONUS":       # on a day with a split too, the bonus is on the shares after it
                for t in near:
                    if t.asset == aid and t.date == a.day and t.kind == "SPLIT" and t.ratio:
                        held *= t.ratio
            d = _one(a, aid, held, near, used, portfolio, days[a.symbol, "INCOME" if a.kind in ("DIVIDEND", "DISTRIBUTION") else a.kind], whole[a.symbol, a.day])
            out.append(d)
            if d.state == "new" and not skip(d.key):
                extra = Txn(10 ** 9 + len(out), a.day, d.kind, aid, d.qty, ZERO, d.amount, ratio=d.ratio)
                near.append(extra)
                used.add(extra.id)      # it is this action, and cannot stand for the next
                if d.kind == "MERGER":  # what it turned into may be new to the record: here it only has to be gone
                    extra.qty = held
    return out


def _one(a: Action, aid: int, held: Decimal, near: list[Txn], used: set[int], portfolio: int, paid: set[date],
         day: list[Decimal]) -> Due:
    d = Due(portfolio, aid, a.day, a.kind, held, "new", terms=a.terms, note=a.said)
    here = [t for t in near if t.asset == aid and t.id not in used and a.day - timedelta(days=3) <= t.date <= a.day + _LATE]

    def stands(kinds: set[str]) -> Txn | None:
        got = min((t for t in here if t.kind in kinds and (t.date == a.day or t.date not in paid)), key=lambda t: abs((t.date - a.day).days), default=None)
        if got:
            used.add(got.id)
        return got
    if a.kind in BY_HAND and not a.other:
        return replace(d, state="here" if stands(_STANDS_AS[a.kind]) else "hand")
    if a.kind in ("DIVIDEND", "DISTRIBUTION"):
        amount = (held * a.value).quantize(_PAISA)
        d = replace(d, amount=amount, terms=f"₹{a.value.normalize():f} a share")
        there = [t for t in here if t.kind in engine.INCOME]
        near_by = [t for t in there if t.date == a.day or t.date not in paid]
        if len(day) > 1 and any(abs(t.amount - held * sum(day)) < 1 for t in near_by):
            return replace(d, state="here")         # both of the day's dividends stand there as one
        same = min((t for t in near_by if any(abs(t.amount - amount * part) < 1 for part in _PAID)),
                   key=lambda t: abs((t.date - a.day).days), default=None)
        if same is None and len(day) == 1:
            same = next((t for t in near_by if t.date == a.day), None)
        if same is None:
            return d
        used.add(same.id)
        return replace(d, state="here" if abs(same.amount - amount) < 1 else "differs", there=same.amount)
    if a.kind == "SPLIT":
        d = replace(d, ratio=a.value, qty=ZERO)
        same = stands({"SPLIT"})
        return d if same is None else replace(d, state="differs", there=held * same.ratio) if same.ratio and abs(same.ratio - a.value) > _PAISA / 100 else (
            replace(d, state="here"))
    got = (held * a.value).to_integral_value(ROUND_FLOOR)
    d = replace(d, qty=got, other=a.other, ratio=a.kept if a.kind == "DEMERGER" else None)
    if same := stands({a.kind}):
        return replace(d, state="differs" if a.kind == "BONUS" and same.qty != got else "here", there=same.qty)
    return replace(d, state="new" if got > 0 else "hand")


def deduct(dues: list[Due], record: dict[int, list[Txn]], rules: dict[int, Deduction], person: dict[int, object],
           skip: Callable[[tuple], bool] = lambda key: False) -> list[Due]:
    """The dividends that are new, with the tax taken from them. The law's yearly limit is one for all that a company pays a person, so the
    accounts of one person are counted together, by the day. ``record``: what stands in each account; ``rules``: those that ask for tax."""
    counts = [d for d in dues if d.kind == "DIVIDEND" and d.state == "new" and not skip(d.key)]
    years = {(person[d.portfolio], d.asset, _year(d.day)) for d in counts if d.portfolio in rules}
    paid: dict[tuple, dict[date, list[tuple[Decimal, Decimal]]]] = defaultdict(lambda: defaultdict(list))
    for pid, txns in record.items():
        for t in txns:
            if t.kind == "DIVIDEND" and (key := (person[pid], t.asset, _year(t.date))) in years:
                paid[key][t.date].append((t.amount, t.tds))
    new: dict[tuple, dict[date, list[Due]]] = defaultdict(lambda: defaultdict(list))
    for d in counts:
        if (key := (person[d.portfolio], d.asset, _year(d.day))) in years:
            new[key][d.day].append(d)
    tax: dict[tuple, Decimal] = {}
    for key in years:
        before = taken = ZERO
        for day in sorted({*paid[key], *new[key]}):
            here, came = paid[key].get(day, []), new[key].get(day, [])
            whole = sum((a for a, _ in here), ZERO) + sum((d.amount for d in came), ZERO)
            for d in came:
                if rule := rules.get(d.portfolio):
                    tax[d.key] = (rule.on(day, before, whole, taken) * d.amount / whole).quantize(_PAISA)
            before += whole
            taken += sum((t for _, t in here), ZERO) + sum((tax.get(d.key, ZERO) for d in came), ZERO)
    return [replace(d, tds=tax[d.key]) if d.key in tax and d.state == "new" else d for d in dues]
