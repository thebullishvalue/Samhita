"""What was earned over any period: by share, portfolio, person or adviser, beside an index given the same money on the same days.

A period opens at the closing prices of the day before it and closes at those of its last day. Gain is what stands at the end, with what was
taken out and the income, less what stood at the start and what was put in.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from core import engine
from core.engine import ZERO
from core.indices import Index
from core.ledger import Desk, Holding, Scope
from core.statements import Report
from core.tax import after

Cash = list[tuple[date, Decimal]]
#: How a period under a year is told: as it is, or as if it went on for a year.
UNDER = {"Absolute": False, "As a yearly rate": True}


@dataclass
class Piece:
    """One share in one portfolio over the period."""
    pid: int
    asset: int
    first: date
    opening: Decimal = ZERO
    closing: Decimal = ZERO
    income: Decimal = ZERO
    realised: Decimal = ZERO
    qty: Decimal = ZERO
    cost: Decimal = ZERO
    price: Decimal | None = None
    cash: Cash = field(default_factory=list)            # put in (minus), taken out and income (plus)
    moves: Cash = field(default_factory=list)           # shares that came or went with no money: a transfer, a merger, a demerger
    cost_moved: Cash = field(default_factory=list)      # what a demerger or merger took from the cost of this share (plus) or gave it, on the day it was paid


@dataclass
class Line:
    """Several pieces as one."""
    first: date
    start: date                                         # the day the opening value stands on
    end: date
    opening: Decimal
    inflow: Decimal
    outflow: Decimal
    income: Decimal
    closing: Decimal
    realised: Decimal
    cost: Decimal
    cash: Cash                                          # with the opening value put in on its day; without the closing value

    @property
    def gain(self) -> Decimal:
        return self.closing + self.outflow + self.income - self.opening - self.inflow

    @property
    def put_in(self) -> Decimal:
        return self.opening + self.inflow

    @property
    def percent(self) -> float | None:
        return float(self.gain / self.put_in * 100) if self.put_in > 0 else None

    @property
    def xirr(self) -> float | None:
        got = engine.xirr([*self.cash, (self.end, self.closing)])
        return got * 100 if got is not None else None

    @property
    def days(self) -> int:
        """From the first money in it to the end, or to the last when nothing is left."""
        if not self.cash:
            return 0
        return ((self.end if self.closing else max(d for d, _ in self.cash)) - min(d for d, _ in self.cash)).days

    def rate(self, yearly: bool = False) -> tuple[float | None, str]:
        """The return as a percentage, and its kind. Under a year it is not stretched to one unless asked."""
        return (self.xirr, "XIRR") if yearly or self.days >= 365 else (self.percent, "Absolute")


def pieces(desk: Desk, at: Scope, since: date, until: date, opening: list[Holding], closing: list[Holding],
           worth: Callable[[int, date], Decimal | None] | None = None) -> list[Piece]:
    """``opening``: what was held the day before ``since``, at that day's prices; ``closing``: the same on ``until``.

    ``worth``: a share's price on a day. With it, shares moved without money count at the market, as the opening value does; without it, at
    what they cost, which is right when the period begins with the record."""
    out: dict[tuple[int, int], Piece] = {}
    before = {(p.portfolio, p.asset): p for h in opening for p in h.parts}
    now = {(p.portfolio, p.asset): p for h in closing for p in h.parts}
    for pid in desk.members(at):
        txns, book = desk.txns(pid), desk.book(pid, until)
        first: dict[int, date] = {}
        for t in txns:
            first.setdefault(t.asset, t.acquired or t.date)

        def piece(asset: int, pid=pid, first=first) -> Piece:
            return out.setdefault((pid, asset), Piece(pid, asset, first.get(asset, since)))

        def move(asset: int, day: date, qty: Decimal, cost: Decimal) -> Decimal:
            price = worth(asset, day) if worth else None
            return qty * price if price is not None else cost

        for (p, a), h in before.items():
            if p == pid:
                piece(a).opening = h.value
        for (p, a), h in now.items():
            if p == pid:
                x = piece(a)
                x.closing, x.qty, x.cost, x.price = h.value, h.qty, h.cost, h.price
        short = {s.sale_id: s for s in book.shorts}     # what came for shares never bought here would read as pure profit
        for t in txns:
            if not since <= t.date <= until:
                continue
            if t.kind in engine.PURCHASES | {"INSTALMENT"}:
                if t.kind != "REINVEST":
                    piece(t.asset).cash.append((t.date, -t.amount))
            elif t.kind in engine.SALES | {"CAPITAL_RETURN"}:
                if amount := t.amount - (short[t.id].proceeds if t.id in short else ZERO):
                    piece(t.asset).cash.append((t.date, amount))
            elif t.kind in engine.INCOME:
                piece(t.asset).income += t.amount
                piece(t.asset).cash.append((t.date, t.amount))
            elif t.kind == "TRANSFER_IN":
                piece(t.asset).moves.append((t.date, -move(t.asset, t.date, t.qty, t.amount)))
            elif t.kind == "TRANSFER_OUT":
                piece(t.asset).moves.append((t.date, move(t.asset, t.date, t.qty - (short[t.id].qty if t.id in short else ZERO), t.amount - (short[t.id].value if t.id in short else ZERO))))
        gone: dict[tuple[date, int, int], Decimal] = defaultdict(lambda: ZERO)
        for day, old, new, cost, bought in book.carried:
            if worth is None:           # from the beginning: as if the new share had been bought with the old
                piece(old).cost_moved.append((bought, cost))
                piece(new).cost_moved.append((bought, -cost))
            elif day >= since:
                gone[day, old, new] += cost
        for (day, old, new), cost in gone.items():
            came = sum((t.qty for t in txns if t.date == day and t.asset == new and t.kind.endswith("_IN") and t.link in (None, old)), ZERO)
            value = move(new, day, came, cost)
            piece(old).moves.append((day, value))
            piece(new).moves.append((day, -value))
        for m in book.matches:
            if m.sold >= since:
                piece(m.asset).realised += m.gain
    return [p for p in out.values() if p.opening or p.closing or p.cash or p.moves or p.cost_moved]


def together(some: Iterable[Piece], since: date, until: date) -> Line:
    """Several pieces as one. A move between two of them is no money put in or taken out."""
    some = list(some)
    start = since - timedelta(days=1)
    moved: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for p in some:
        for day, v in p.moves:
            moved[day] += v
    moves = [(d, v) for d, v in moved.items() if abs(v) >= Decimal("0.005")]
    shifted: dict[date, Decimal] = defaultdict(lambda: ZERO)
    for p in some:
        for day, v in p.cost_moved:
            shifted[day] += v
    opening, income = sum((p.opening for p in some), ZERO), sum((p.income for p in some), ZERO)
    cash = sorted([x for p in some for x in p.cash] + moves, key=lambda x: x[0])
    inflow = -sum((v for _, v in cash if v < 0), ZERO) - sum(shifted.values(), ZERO)
    outflow = sum((v for _, v in cash if v > 0), ZERO) - income
    return Line(min((p.first for p in some), default=until), start, until, opening, inflow, outflow, income, sum((p.closing for p in some), ZERO),
                sum((p.realised for p in some), ZERO), sum((p.cost for p in some), ZERO),
                sorted([*([(start, -opening)] if opening else []), *cash, *((d, v) for d, v in shifted.items() if v)], key=lambda x: x[0]))


# ── beside an index ──────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Measure:
    """An index, or a blend: each with its part of the whole."""
    name: str
    parts: tuple[tuple[Index, float], ...]


def growth(m: Measure, since: date, until: date) -> tuple[float, bool] | None:
    """The index's own growth from the close before ``since``, as a percentage: a year's, or as it is when the period is shorter (False)."""
    start = since - timedelta(days=1)
    grown = 0.0
    for index, weight in m.parts:
        a, b = index.at(start), index.at(until)
        if a is None or b is None:
            return None
        grown += weight * b / a
    days = (until - start).days
    return (((grown ** (365 / days)) - 1) * 100, True) if days >= 365 and grown > 0 else ((grown - 1) * 100, False)


def same_money(line: Line, m: Measure) -> Line | None:
    """The same money put in and taken out on the same days, but in the index. A blend is bought in its parts each time and left as it is."""
    units = [0.0] * len(m.parts)
    for day, amount in line.cash:
        for i, (index, weight) in enumerate(m.parts):
            level = index.at(day)
            if level is None:
                return None
            units[i] -= float(amount) * weight / level
    ends = [index.at(line.end) for index, _ in m.parts]
    if None in ends:
        return None
    closing = Decimal(str(round(sum(u * e for u, e in zip(units, ends)), 2)))
    return Line(line.first, line.start, line.end, line.opening, line.inflow, line.outflow, line.income, closing, ZERO, ZERO, line.cash)


def beside(line: Line, m: Measure | None, yearly: bool) -> float | None:
    """The index's return on the same money, told in the same way as the line's own."""
    if m is None or not line.cash:
        return None
    other = same_money(line, m)
    if other is None:
        return None
    return other.xirr if line.rate(yearly)[1] == "XIRR" else other.percent


# ── periods ──────────────────────────────────────────────────────────────────────────────────────────────────────────
SPANS = ["Up to 5 years", "Each month", "Each quarter", "Each financial year", "Each calendar year"]
_MOST = 12


def spans(kind: str, begun: date, end: date) -> list[tuple[str, date, date]]:
    """(name, first day, last day), the latest last; at most a dozen."""
    if kind == SPANS[0]:
        out = [(name, after(end, -n) + timedelta(days=1), end) for name, n in (("1 month", 1), ("3 months", 3), ("1 year", 12), ("2 years", 24), ("3 years", 36),
                                                                             ("5 years", 60))]
        return [x for x in out if x[1] >= begun] + [("All to date", begun, end)]
    months = {SPANS[1]: 1, SPANS[2]: 3, SPANS[3]: 12, SPANS[4]: 12}[kind]
    first = date(end.year, end.month, 1)
    if months == 3:
        first = date(end.year, (end.month - 1) // 3 * 3 + 1, 1)
    elif months == 12:
        first = date(end.year if kind == SPANS[4] or end.month >= 4 else end.year - 1, 1 if kind == SPANS[4] else 4, 1)
    out = []
    while len(out) < _MOST and after(first, months) > begun:
        last = min(end, after(first, months) - timedelta(days=1))
        name = (f"{first:%b %Y}" if months == 1 else f"{first:%b} to {last:%b %Y}" if months == 3 else f"{first.year}" if kind == SPANS[4]
                else f"{first.year}-{(first.year + 1) % 100:02d}")
        out.append((name, max(first, begun), last))
        first = after(first, -months)
    return out[::-1]


# ── gathered ─────────────────────────────────────────────────────────────────────────────────────────────────────────
BY = ["Share", "Portfolio", "Person", "Kind of asset", "Adviser"]
#: What each opens to.
INSIDE = {"Share": "Portfolio", "Portfolio": "Share", "Person": "Share", "Kind of asset": "Share", "Adviser": "Share"}


@dataclass
class Told:
    """What the performance reports are told besides their days."""
    held: Callable[[date], list[Holding]]               # what was held on a day, at its prices
    worth: Callable[[int, date], Decimal | None]
    kind: Callable[[int], str]                          # share → the kind of asset it is
    measure: Measure | None = None
    by: str = "Share"
    split: bool = False                                 # open each line to the next
    yearly: bool = False
    unread: list[date] = field(default_factory=list)    # days whose prices could not be had at all


def named(desk: Desk, by: str, kind: Callable[[int], str]) -> Callable[[Piece], str]:
    if by == "Share":
        names = desk.assets()
        return lambda p: names[p.asset]["name"]
    if by == "Adviser":
        who: dict[tuple[int, int], str] = {}
        return lambda p: who.get((p.pid, p.asset)) or who.setdefault((p.pid, p.asset), desk.adviser_of(p.pid, p.asset))
    if by == "Kind of asset":
        return lambda p: kind(p.asset)
    return lambda p: desk.portfolio(p.pid)["name"] if by == "Portfolio" else desk.portfolio(p.pid)["entity"] or "No person set"


def gather(desk: Desk, some: list[Piece], by: str, kind: Callable[[int], str]) -> dict[str, list[Piece]]:
    name, out = named(desk, by, kind), defaultdict(list)
    for p in some:
        out[name(p)].append(p)
    return dict(sorted(out.items(), key=lambda x: x[0].casefold()))


def whole(desk: Desk, at: Scope, since: date, until: date, told: Told) -> list[Piece]:
    """The pieces of a period, opened and closed at the prices of its days."""
    begun = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=until)
    early = since > begun
    return pieces(desk, at, since, until, told.held(since - timedelta(days=1)) if early else [], told.held(until), told.worth if early else None)


@dataclass
class Stood:
    """What a day's holdings were worth and had cost, with what stood at cost for want of a price."""
    day: date
    value: Decimal
    cost: Decimal
    at_cost: dict[int, Decimal] = field(default_factory=dict)


#: How long a share's last known close speaks for it on days it did not trade.
_SPEAKS = timedelta(days=35)


def history(desk: Desk, at: Scope, days: Iterable[date], close: Callable[[int, date], Decimal | None]) -> list[Stood]:
    """Value and cost of what was held on each day, from the closes as they were then, so with the quantities of then."""
    days, assets = sorted(set(days)), desk.assets()
    held = [engine.stood(desk.txns(p), days, not desk.portfolio(p)["trading"]) for p in desk.members(at)]
    changed: dict[int, set[date]] = defaultdict(set)        # a close from before a split or bonus is not this share's price any more
    for p in desk.members(at):
        for t in desk.txns(p):
            if t.kind in ("SPLIT", "BONUS"):
                changed[t.asset].add(t.date)
    by_hand = {a: [(d, v) for d, v in desk.prices(a) if d != engine.FAIR_DAY] for a in {a for book in held for some in book.values() for a in some} if a in assets}
    last: dict[int, tuple[date, Decimal]] = {}
    out = []
    for d in days:
        x = Stood(d, ZERO, ZERO)
        for book in held:
            for a, (qty, cost) in book[d].items():
                if (price := close(a, d)) is not None:
                    last[a] = d, price
                elif a in last and d - last[a][0] <= _SPEAKS and not any(last[a][0] < c <= d for c in changed[a]):
                    price = last[a][1]
                else:
                    price = next((v for on, v in by_hand.get(a, ()) if on <= d), None)         # the latest first
                x.cost += cost
                x.value += cost if price is None else qty * price
                if price is None:
                    x.at_cost[a] = x.at_cost.get(a, ZERO) + cost
        out.append(x)
    return out


def _r(v: Decimal | float | None) -> Decimal | None:
    return None if v is None else Decimal(str(round(float(v), 2)))


def _whole(v: Decimal) -> Decimal:
    return v.quantize(Decimal(1))


def review(desk: Desk, at: Scope, since: date, until: date, told: Told) -> Report:
    """MProfit's advanced performance review, in whole rupees since its columns are many."""
    some = whole(desk, at, since, until, told)
    total = together(some, since, until)
    beside_name = told.measure.name if told.measure else "Index"

    def row(name: str, part: list[Piece]) -> list:
        x = together(part, since, until)
        rate, how = x.rate(told.yearly)
        one = len({p.asset for p in part}) == 1
        qty = sum((p.qty for p in part), ZERO)
        price = next((p.price for p in part if p.price is not None), None) if one else None
        kinds = {told.kind(p.asset) for p in part}
        return [name, kinds.pop() if len(kinds) == 1 else "Several", _r(x.closing / total.closing * 100) if total.closing else None, x.first, _r(rate),
                _r(beside(x, told.measure, told.yearly)), how, _whole(x.cost), _whole(x.closing), qty if one and qty else None,
                _r(x.cost / qty) if one and qty else None, _r(price) if qty else None, _whole(x.put_in), _whole(x.outflow + x.income),
                _whole(x.put_in - x.outflow - x.income), _whole(x.gain), _r(x.percent), _whole(x.realised), _whole(x.closing - x.cost), _whole(x.income)]
    rows, strong = [], set()
    for name, part in gather(desk, some, told.by, told.kind).items():
        if told.split:
            strong.add(len(rows))
        rows.append(row(name, part))
        if told.split:
            rows += [row(f"\u2003{n}", x) for n, x in gather(desk, part, INSIDE[told.by], told.kind).items()]
    if rows:
        rows.append(row("Total", some))
    return Report("Advanced performance review", [told.by, "Kind", "Weight %", "First bought", "Return %", f"{beside_name} %", "Return type", "Invested",
                                                  "Current value", "Quantity", "Average price", "Price", "Money in", "Money out", "Net money in", "Gain", "Gain %",
                                                  "Realised gain", "Unrealised gain", "Dividends"], rows, [0, 0, 2, 0, 2, 2, 0, 0, 0, 0, 2, 2, 0, 0, 0, 0, 2, 0, 0, 0],
                  signed={"Return %", f"{beside_name} %", "Gain", "Gain %", "Realised gain", "Unrealised gain"}, dated="period", strong=strong,
                  note="Rupees are whole. Money in counts what stood at the start; money out counts dividends. " + _ABOUT)


_ABOUT = "The index is given the same money on the same days, and has no dividends in it."
_WITHIN = " What a merger, demerger or transfer moved from one line to another counts as a purchase or a sale there, and not in the total."


def snapshot(desk: Desk, at: Scope, since: date, until: date, told: Told) -> Report:
    some = whole(desk, at, since, until, told)
    total = together(some, since, until)
    index = f"{told.measure.name if told.measure else 'Index'} %"

    def row(name: str, part: list[Piece]) -> list:
        x = together(part, since, until)
        rate, how = x.rate(told.yearly)
        return [name, x.opening, x.inflow, x.outflow, x.income, x.closing, x.gain, _r(x.percent), _r(rate), how, _r(beside(x, told.measure, told.yearly)),
                _r(x.closing / total.closing * 100) if total.closing else None]
    rows = [row(name, part) for name, part in gather(desk, some, told.by, told.kind).items()]
    if rows:
        rows.append(row("Total", some))
    return Report("Advanced performance snapshot", [told.by, "Opening value", "Purchases", "Sales", "Dividends", "Closing value", "Gain", "Gain %", "Return %", "Return type",
                                                    index, "Weight %"], rows, [0, 2, 2, 2, 2, 2, 2, 2, 2, 0, 2, 2],
                  signed={"Gain", "Gain %", "Return %", index}, dated="period", note=_ABOUT + (_WITHIN if rows and any(
                      abs(sum((r[c] for r in rows[:-1]), ZERO) - rows[-1][c]) > 1 for c in (2, 3)) else ""))


def yearly_returns(desk: Desk, at: Scope, until: date, told: Told, every: bool) -> Report:
    """MProfit's annualised return: each share since it was first bought."""
    since = min((t.date for p in desk.members(at) for t in desk.txns(p)), default=until)
    some = whole(desk, at, since, until, told)
    index = f"{told.measure.name if told.measure else 'Index'} %"
    rows = []
    for name, part in gather(desk, some, "Share", told.kind).items():
        x, qty = together(part, since, until), sum((p.qty for p in part), ZERO)
        if qty or every:
            rows.append([name, x.first, qty, x.inflow, x.outflow + x.income, x.closing, x.gain, _r(x.percent), _r(x.xirr), _r(beside(x, told.measure, True))])
    if rows:
        x = together([p for p in some if every or p.qty], since, until)
        rows.append(["Total", x.first, None, x.inflow, x.outflow + x.income, x.closing, x.gain, _r(x.percent), _r(x.xirr), _r(beside(x, told.measure, True))])
    return Report("Annualised return (XIRR)", ["Asset name", "First bought", "Quantity", "Purchases", "Sales and dividends", "Current value", "Gain", "Gain %", "XIRR %", index],
                  rows, [0, 0, 0, 2, 2, 2, 2, 2, 2, 2], signed={"Gain", "Gain %", "XIRR %", index},
                  note="XIRR is a yearly rate, also for what was bought less than a year ago. " + _ABOUT)


def many(desk: Desk, at: Scope, periods: list[tuple[str, date, date]], told: Told) -> Report:
    """The return of each period side by side."""
    got = [(name, since, until, whole(desk, at, since, until, told)) for name, since, until in periods]
    parts: dict[str, list] = defaultdict(lambda: [None] * len(got))
    for i, (_, since, until, some) in enumerate(got):
        for name, part in gather(desk, some, told.by, told.kind).items():
            parts[name][i] = _r(together(part, since, until).rate(told.yearly)[0])
    rows = [[name, *v] for name, v in sorted(parts.items(), key=lambda x: x[0].casefold())]
    strong = set()
    if rows:
        lines = [together(some, since, until) for _, since, until, some in got]
        if told.measure:
            strong.add(len(rows))
            rows.append([f"{told.measure.name}, the same money", *(_r(beside(x, told.measure, told.yearly)) for x in lines)])
        rows.append(["Total", *(_r(x.rate(told.yearly)[0]) for x in lines)])
    head = [f"{name} %" for name, *_ in got]
    return Report("Multi-period returns", [told.by, *head], rows, [0, *[2] * len(head)], signed=set(head), dated="period", strong=strong,
                  note=("Yearly rates throughout. " if told.yearly else "A yearly rate for a year or more; the plain return for less. ") + _ABOUT)


def many_detailed(desk: Desk, at: Scope, periods: list[tuple[str, date, date]], told: Told) -> Report:
    index = f"{told.measure.name if told.measure else 'Index'} %"
    rows = []
    for name, since, until in periods:
        some = whole(desk, at, since, until, told)
        if not some:
            continue
        x = together(some, since, until)
        rate, how = x.rate(told.yearly)
        rows.append([name, since, until, x.opening, x.inflow, x.outflow, x.inflow - x.outflow, x.income, x.closing, x.gain, _r(rate), _r(beside(x, told.measure, told.yearly)), how])
    return Report("Multi-period returns, detailed", ["Period", "From", "To", "Opening value", "Purchases", "Sales", "Net purchases", "Dividends", "Closing value", "Gain", "Return %",
                                                     index, "Return type"], rows, [0, 0, 0, *[2] * 9, 0], total=False, signed={"Gain", "Return %", index},
                  dated="period", note=_ABOUT)
