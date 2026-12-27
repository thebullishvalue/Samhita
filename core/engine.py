"""Every calculation on transactions: what is held, what each sale was matched with, and the yearly return.

One portfolio at a time, because tax law matches sales to purchases inside one account. Money and quantities are
exact decimals throughout; only the yearly return, which is found by search, uses ordinary numbers.

The order within a day: corporate actions, then the day's purchases against the day's sales (intraday), then sales
against the oldest purchase, then what is left of the day's purchases joins the holding. This order was checked against
MProfit's own reports.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from math import exp, expm1

ZERO = Decimal(0)

#: Adds shares at a cost, on its own date.
PURCHASES = {"BUY", "IPO", "RIGHTS", "OPENING", "REINVEST"}
#: Takes shares away for money.
SALES = {"SELL", "BUYBACK", "WRITE_OFF"}
INCOME = {"DIVIDEND", "DISTRIBUTION"}
#: Shares bought before this day's end may take its highest price as their cost.
FAIR_DAY = date(2018, 1, 31)
#: Only these two meet each other on one day; an allotment or an opening balance is never an intraday trade.
_DAY_TRADES = {"BUY": "SELL"}


@dataclass(slots=True)
class Txn:
    id: int
    date: date
    kind: str
    asset: int
    qty: Decimal = ZERO
    price: Decimal = ZERO
    amount: Decimal = ZERO              # what the transaction cost or brought, charges included
    acquired: date | None = None        # for shares moved in: when they were first bought
    link: int | None = None             # the other share in a merger or demerger
    ratio: Decimal | None = None        # split: new shares for each old one. Demerger: share of cost kept, 0 to 1. Moved in: see Lot.base
    tds: Decimal = ZERO                 # tax taken from an income before it was paid


@dataclass(slots=True)
class Lot:
    acquired: date
    qty: Decimal
    cost: Decimal                       # of all of qty, not of one
    txn: int
    bonus: bool = False
    root: int = 0                       # the share this was on 31 January 2018, or when bought if later
    base: Decimal = ZERO                # and how many of it: splits, mergers and demergers since do not change what that day's price covers


@dataclass(slots=True)
class Match:
    """Part of one sale, with the purchase it was matched to."""
    sold: date
    asset: int
    acquired: date
    qty: Decimal
    proceeds: Decimal
    cost: Decimal
    sale_id: int
    buy_id: int
    intraday: bool
    root: int = 0
    base: Decimal = ZERO

    @property
    def gain(self) -> Decimal:
        return self.proceeds - self.cost


@dataclass(slots=True)
class Short:
    """Part of a sale with no purchase behind it. Its gain is not guessed."""
    sold: date
    asset: int
    qty: Decimal
    proceeds: Decimal
    sale_id: int
    kind: str = "SELL"                  # or how else they went
    value: Decimal = ZERO               # what the record says went for them: the proceeds, or the cost given to a transfer


@dataclass
class Book:
    lots: dict[int, list[Lot]] = field(default_factory=dict)
    matches: list[Match] = field(default_factory=list)
    shorts: list[Short] = field(default_factory=list)
    moved: dict[int, list[Lot]] = field(default_factory=dict)       # shares moved out → the purchases they took along
    carried: list[tuple[date, int, int, Decimal, date]] = field(default_factory=list)       # day, from, to, cost, first bought: no money moved

    def held(self, asset: int) -> tuple[Decimal, Decimal]:
        """Quantity and cost of what is still held."""
        lots = self.lots.get(asset, ())
        return sum((x.qty for x in lots), ZERO), sum((x.cost for x in lots), ZERO)

    def holdings(self) -> dict[int, tuple[Decimal, Decimal]]:
        return {a: self.held(a) for a, lots in self.lots.items() if lots}


def _take(lots: list[Lot], want: Decimal) -> tuple[list[Lot], Decimal]:
    """Take ``want`` shares from the front of ``lots``; returns the pieces and what could not be found."""
    out: list[Lot] = []
    used = 0
    for lot in lots:
        if want <= 0:
            break
        if lot.qty <= want:
            out.append(lot)
            want -= lot.qty
            used += 1
        else:
            part = lot.cost * want / lot.qty
            base = lot.base * want / lot.qty
            out.append(Lot(lot.acquired, want, part, lot.txn, lot.bonus, lot.root, base))
            lot.base -= base
            lot.qty -= want
            lot.cost -= part
            want = ZERO
    del lots[:used]
    return out, want


_FINEST = Decimal("0.000001")


def _portions(lots: list[Lot], total: Decimal) -> list[Decimal]:
    """``total`` shares divided over the lots by their quantities, adding up to it exactly: thirds must not leave a trace behind."""
    count, total = sum((x.qty for x in lots), ZERO), total.quantize(_FINEST)
    out, run_to, given = [], ZERO, ZERO
    for x in lots:
        run_to += x.qty
        upto = total if run_to == count else (total * run_to / count).quantize(_FINEST)
        out.append(upto - given)
        given = upto
    return out if min(out, default=ZERO) > 0 else [total * x.qty / count for x in lots]


def _other_side(t: Txn, day: list[Txn]) -> Txn | None:
    """The new share's row of a demerger or merger. One share can give several on one day."""
    return next((n for n in day if n.kind == f"{t.kind}_IN" and n.link == t.asset and t.link in (None, n.asset)), None)


def _corporate(book: Book, t: Txn, day: list[Txn]) -> None:
    lots = book.lots.setdefault(t.asset, [])
    total = sum((x.cost for x in lots), ZERO)
    count = sum((x.qty for x in lots), ZERO)
    if t.kind == "BONUS":
        lots.append(Lot(t.date, t.qty, ZERO, t.id, True, t.asset, t.qty))
    elif t.kind == "SPLIT" and t.ratio and count:
        for x, qty in zip(lots, _portions(lots, count * t.ratio)):
            x.qty = qty
            if t.date <= FAIR_DAY:
                x.base = qty
    elif t.kind == "INSTALMENT" and count:
        for x in lots:
            x.cost += t.amount * x.qty / count
    elif t.kind == "CAPITAL_RETURN" and count:
        for x in lots:
            x.cost = max(ZERO, x.cost - t.amount * x.qty / count)
    elif t.kind == "DEMERGER" and count:
        # The old share keeps part of its cost: as a share of it, or as the amount MProfit's export restates it at.
        keep = t.ratio if t.ratio is not None else t.amount / total if total else Decimal(1)
        new = _other_side(t, day)
        if new is not None:
            given = new.amount if t.ratio is None else total * (1 - keep)
            into = book.lots.setdefault(new.asset, [])
            into.extend(Lot(x.acquired, qty, given * x.cost / total if total else ZERO, new.id, False,
                            *((new.asset, qty) if t.date <= FAIR_DAY else (x.root, x.base * (1 - keep)))) for x, qty in zip(lots, _portions(lots, new.qty)))
            into.sort(key=lambda x: x.acquired)
            book.carried += [(t.date, t.asset, new.asset, given * x.cost / total if total else ZERO, x.acquired) for x in lots]
        for x in lots:
            x.cost *= keep
            if t.date > FAIR_DAY and new is not None:
                x.base *= keep
    elif t.kind == "MERGER":
        new = _other_side(t, day)
        if new is not None and count:
            into = book.lots.setdefault(new.asset, [])
            into.extend(Lot(x.acquired, qty, x.cost, new.id, x.bonus, *((new.asset, qty) if t.date <= FAIR_DAY else (x.root, x.base))) for x, qty in zip(lots, _portions(lots, new.qty)))
            into.sort(key=lambda x: x.acquired)
            book.carried += [(t.date, t.asset, new.asset, x.cost, x.acquired) for x in lots]
        lots.clear()
    elif t.kind == "TRANSFER_IN":
        lots.append(Lot(t.acquired or t.date, t.qty, t.amount, t.id, False, t.asset, t.qty if t.ratio is None else t.ratio))
        lots.sort(key=lambda x: x.acquired)
    elif t.kind == "TRANSFER_OUT":
        book.moved[t.id], short = _take(lots, t.qty)
        if short:
            book.shorts.append(Short(t.date, t.asset, short, ZERO, t.id, t.kind, t.amount * short / t.qty))


#: A new share's own row says how many came; the old share's row does the work.
_FOLLOWS = {"DEMERGER_IN", "MERGER_IN"}


def _enough(book: Book, day: list[Txn], back: Txn) -> bool:
    """Whether that day's sales, and what was moved out before, can do without what came back."""
    here = sum((x.qty for x in book.lots.get(back.asset, [])), ZERO)
    for t in day:
        if t.asset == back.asset:
            here += t.qty if t.kind in PURCHASES else -t.qty if t.kind in SALES or t.kind == "TRANSFER_OUT" and t.id < back.id else 0
    return here >= 0


def _trade_day(book: Book, some: list[Txn], intraday: bool) -> None:
    """Enter one day's transactions."""
    day = sorted(some, key=lambda t: t.id)
    trades: dict[int, tuple[list[Lot], list[Txn]]] = {}
    traded, last = {t.asset for t in day if t.kind in PURCHASES or t.kind in SALES}, []
    for t in day:
        if t.kind in PURCHASES or t.kind in SALES:
            buys, sales = trades.setdefault(t.asset, ([], []))
            if t.kind in SALES:
                sales.append(t)
            elif t.qty > 0:
                buys.append(Lot(t.date, t.qty, t.amount, t.id, False, t.asset, t.qty))
        elif t.kind == "TRANSFER_OUT" and t.asset in traded:
            last.append(t)                  # what was bought that day can go with it, and what was sold went first: as it was counted when entered
        elif t.kind == "TRANSFER_IN" and any(x.asset == t.asset for x in last) and _enough(book, day, t):
            last.append(t)                  # there and back in one day: what came back cannot have been what went
        elif t.kind not in INCOME and t.kind not in _FOLLOWS:
            _corporate(book, t, day)
    kinds = {t.id: t.kind for t in day}
    for asset, (buys, sales) in trades.items():
        held = book.lots.setdefault(asset, [])
        left = {s.id: s.qty for s in sales}

        def match(source: list[Lot], sale: Txn, same_day: bool) -> None:
            if left[sale.id] <= 0 or not source:
                return
            pieces, left[sale.id] = _take(source, left[sale.id])
            book.matches.extend(
                Match(sale.date, asset, p.acquired, p.qty, sale.amount * p.qty / sale.qty, p.cost, sale.id, p.txn,
                      same_day, p.root, p.base) for p in pieces)

        if intraday:
            day_buys = [b for b in buys if kinds[b.txn] in _DAY_TRADES]
            for s in sales:
                if s.kind == "SELL":
                    match(day_buys, s, True)
            keep = {id(b) for b in day_buys}
            buys = [b for b in buys if kinds[b.txn] not in _DAY_TRADES or id(b) in keep]
        for s in sales:
            match(held, s, False)
        held.extend(buys)
        for s in sales:
            match(held, s, False)           # an allotment recorded on the day it was sold
            if left[s.id] > 0:
                came = s.amount * left[s.id] / s.qty
                book.shorts.append(Short(s.date, asset, left[s.id], came, s.id, s.kind, came))
    for t in last:
        _corporate(book, t, day)


def _by_day(txns: Iterable[Txn], upto: date | None) -> list[tuple[date, list[Txn]]]:
    days: dict[date, list[Txn]] = defaultdict(list)
    for t in txns:
        if upto is None or t.date <= upto:
            days[t.date].append(t)
    return sorted(days.items())


def run(txns: Iterable[Txn], upto: date | None = None, intraday: bool = True) -> Book:
    """Replay transactions, in date order, up to and including ``upto``."""
    book = Book()
    for _, some in _by_day(txns, upto):
        _trade_day(book, some, intraday)
    book.lots = {a: lots for a, lots in book.lots.items() if lots}
    return book


def began(txns: Iterable[Txn], day: date) -> Book:
    """What was held when the day's trading began: a merger or a split of that day falls on this, and not on what was bought that day."""
    return run((t for t in txns if t.date < day or t.date == day and t.kind not in PURCHASES and t.kind not in SALES), day)


def stood(txns: Iterable[Txn], days: Iterable[date], intraday: bool = True) -> dict[date, dict[int, tuple[Decimal, Decimal]]]:
    """Share → quantity and cost at the end of each of these days, in one reading of the record."""
    book, out, left = Book(), {}, _by_day(txns, None)
    for d in sorted(set(days)):
        while left and left[0][0] <= d:
            _trade_day(book, left.pop(0)[1], intraday)
        out[d] = {a: v for a, v in book.holdings().items() if v[0]}
    return out


def flows(txns: Iterable[Txn], book: Book, asset: int | None = None, upto: date | None = None) -> list[tuple[date, Decimal]]:
    """Money put in (minus) and taken out (plus), for one share or for all.

    What came from a sale with no purchase behind it is left out: counted alone, it would read as pure profit.
    """
    out = []
    for t in txns:
        if (upto is not None and t.date > upto) or (asset is not None and t.asset != asset):
            continue
        if t.kind in PURCHASES | {"INSTALMENT", "TRANSFER_IN"} and t.kind != "REINVEST":
            out.append((t.date, -t.amount))
        elif t.kind in SALES | INCOME | {"CAPITAL_RETURN", "TRANSFER_OUT"}:
            out.append((t.date, t.amount))
    out += [(s.sold, -s.value) for s in book.shorts if asset is None or s.asset == asset]
    if asset is not None:
        for _, old, new, cost, bought in book.carried:      # a demerged share's cost was paid when the old one was bought
            if asset in (old, new):
                out.append((bought, cost if asset == old else -cost))
    return out


def xirr(cash: Iterable[tuple[date, Decimal | float]]) -> float | None:
    """The yearly rate at which every flow nets to nothing, or None when there is none.

    Money that goes in and out many times can have several such rates. The one given is the nearest to nothing on the side of what was
    truly earned, so that a profit never reads as a loss."""
    days: dict[date, float] = defaultdict(float)
    for d, a in cash:
        days[d] += float(a)
    if not days or min(days.values()) >= 0 or max(days.values()) <= 0:
        return None
    start = min(days)
    end = (max(days) - start).days / 365.0
    pts = [((d - start).days / 365.0, a) for d, a in days.items() if a]

    def net(x: float) -> float:         # x: the logarithm of 1 + rate. Below nothing it is told at the end, so that it stays a number
        return sum(a * exp(-x * (t - (end if x < 0 else 0))) for t, a in pts)
    earned = net(0.0)
    if abs(earned) < 0.005:
        return 0.0
    near, step, side = 0.0, 0.001, 1 if earned > 0 else -1
    while True:                         # outward from nothing until the sign turns
        far = near + side * step
        if not -30 < far < 15:
            return None
        if net(far) * earned <= 0:
            break
        near, step = far, step * 1.15
    for _ in range(50):
        mid = (near + far) / 2
        if net(mid) * earned > 0:
            near = mid
        else:
            far = mid
    return expm1((near + far) / 2)


def share_out(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Divide ``total`` by weight, to the paisa, so that the parts add up to it exactly."""
    paisa = Decimal("0.01")
    whole = sum(weights, ZERO)
    if not whole:
        return [ZERO] * len(weights)
    exact = [total * w / whole for w in weights]
    parts = [x.quantize(paisa) for x in exact]
    short = total - sum(parts, ZERO)
    step = paisa if short > 0 else -paisa
    by_need = sorted(range(len(parts)), key=lambda i: (exact[i] - parts[i]) * step, reverse=True)
    for i in by_need[:int(abs(short) / paisa)]:
        parts[i] += step
    return parts
