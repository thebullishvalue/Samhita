"""Gains and income as the income-tax law sees them. Every rule stands here once, with the dates between which it holds; a sale follows the
rule of its own day. For individuals resident in India.

Sources: sections 2(42A), 10(34A), 10(38), 50AA, 55(2)(ac), 94(8), 111A, 112 and 112A of the 1961 Act, as changed by the Finance Acts of 2018,
2022, 2023 and both of 2024; from 1 April 2026 sections 196, 197 and 198 of the 2025 Act.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from core import engine
from core.engine import FAIR_DAY, ZERO, Txn

CLASSES = {"EQUITY": "Shares, equity funds, REITs and InvITs", "OTHER": "Gold, silver and overseas funds", "DEBT": "Debt funds"}
INDEXED = "20%, with indexation"
UNKNOWN = "The price of 31 January 2018 is not known, so what was paid is taken"
TERMS = ["Intraday", "Short term", "Long term", "Not taxed"]
#: The five parts of a year in which advance tax falls due: the last day of each, and its name.
PERIODS = [((6, 15), "Till 15 Jun"), ((9, 15), "Till 15 Sep"), ((12, 15), "Till 15 Dec"), ((3, 15), "Till 15 Mar"), ((3, 31), "Till 31 Mar")]

#: The cost inflation index of each year from 2001-02, as notified. It raises the cost of funds sold long term before 23 July 2024.
_INDEX = dict(zip(range(2001, 2025), (100, 105, 109, 113, 117, 122, 129, 137, 148, 167, 184, 200, 220, 240, 254, 264, 272, 280, 289, 301, 317, 331, 348, 363)))
_CUT = date(2024, 7, 23)                # the rates and holding periods of the second Finance Act of 2024
_NEW_ACT = date(2026, 4, 1)
_FUND = re.compile(r"\betfs?\b|bees\b|\bexchange traded\b|\bfund\b|\bfof\b", re.I)
_DEBT = re.compile(r"liquid|\bg-?\s?sec|gilt|1d rate|overnight|bharat bond|\bsdl\b|\bbond\b|\bdebt\b|money market", re.I)
_OTHER = re.compile(r"\bgold|\bsilver|nasdaq|s\s?&\s?p\s?500|\bnyse|fang|hang ?seng|hong kong|\bchina\b|\bjapan\b|\bus\b|\bglobal\b|\bworld\b|commodit", re.I)


def is_company(name: str, isin: str = "", index: str = "") -> bool:
    return isin.startswith("INE") or not (isin.startswith("INF") or bool(index) or bool(_FUND.search(name)))


def class_of(name: str, isin: str = "", index: str = "", chosen: str = "") -> str:
    """How a holding is taxed. A company's share is equity whatever its name; a fund is told by what it holds."""
    if chosen in CLASSES:
        return chosen
    if is_company(name, isin, index):
        return "EQUITY"
    said = f"{name} {index}"
    if "commodities etf" in said.lower():       # of companies that deal in them
        return "EQUITY"
    return "DEBT" if _DEBT.search(said) and not re.search(r"50:50", said) else "OTHER" if _OTHER.search(said) else "EQUITY"


def after(d: date, months: int) -> date:
    """The same day so many months later; the month's last day when it has none such."""
    y, m = divmod(d.year * 12 + d.month - 1 + months, 12)
    for day in range(d.day, d.day - 4, -1):
        try:
            return date(y, m + 1, day)
        except ValueError:
            continue
    raise ValueError(d)


def year_of(d: date) -> date:
    return date(d.year if d.month >= 4 else d.year - 1, 4, 1)


def period_of(d: date) -> int:
    """Which of the five advance-tax periods a day is in, from 0."""
    key = (d.month + 12 * (d.month < 4), d.day)
    return next(i for i, ((m, day), _) in enumerate(PERIODS) if key <= (m + 12 * (m < 4), day))


@dataclass(frozen=True)
class Rule:
    term: str
    rate: str
    section: str


def long_after(cls: str, acquired: date, sold: date) -> int | None:
    """Held longer than this many months, a sale on ``sold`` is long term. None: never."""
    if cls == "EQUITY":
        return 12
    if acquired >= date(2023, 4, 1) and (cls == "DEBT" or sold < date(2025, 4, 1)):     # section 50AA, narrowed to debt funds from April 2025
        return None
    return 12 if sold >= _CUT else 36


def rule(cls: str, acquired: date, sold: date, intraday: bool = False) -> Rule:
    new = sold >= _NEW_ACT
    if intraday:
        return Rule("Intraday", "Own rate", "Business income")
    months = long_after(cls, acquired, sold)
    if months is not None and sold > after(acquired, months):
        if cls == "EQUITY":
            if sold < date(2018, 4, 1):
                return Rule("Not taxed", "Nil", "10(38)")
            return Rule("Long term", "12.5%" if sold >= _CUT else "10%", "198" if new else "112A")
        return Rule("Long term", "12.5%" if sold >= _CUT else INDEXED, "197" if new else "112")
    if cls == "EQUITY":
        return Rule("Short term", "20%" if sold >= _CUT else "15%", "196" if new else "111A")
    return Rule("Short term", "Own rate", "Own rate")


def indexed(cost: Decimal, acquired: date, sold: date) -> Decimal:
    first, last = (max(2001, year_of(d).year) for d in (acquired, sold))
    return cost * _INDEX[last] / _INDEX[first]


def allowance(sold: date) -> Decimal:
    """Long-term gains of this much on equity in a year bear no tax."""
    return Decimal(125000 if sold >= date(2024, 4, 1) else 100000)


@dataclass(frozen=True)
class Gain:
    """Part of a sale with its purchase, as the return wants it."""
    portfolio: int
    asset: int
    cls: str
    sold: date
    acquired: date
    qty: Decimal
    proceeds: Decimal
    paid: Decimal
    cost: Decimal                       # what the law allows: with the 2018 price, the inflation index, or a bonus-stripped loss
    fair: Decimal | None                # of all of qty, on 31 January 2018; None when it does not apply
    rule: Rule
    buy_id: int = 0
    base: Decimal = ZERO
    note: str = ""
    sale_id: int = 0
    stripped: Decimal = ZERO            # what bonus stripping added to the cost, or took from it

    @property
    def bought(self) -> Decimal:
        """The cost before the 2018 price or the index, which the return and the tax programs work out for themselves."""
        return self.paid + self.stripped

    @property
    def gain(self) -> Decimal:
        return self.proceeds - self.cost


#: From October 2024 to March 2026 what a buyback paid was a dividend, and the shares' cost a loss.
def deemed(sold: date) -> bool:
    return date(2024, 10, 1) <= sold < _NEW_ACT


def gains(txns: list[Txn], book: engine.Book, cls: Callable[[int], str], fair: Callable[[int], Decimal | None], *, stripping: bool = True,
          portfolio: int = 0) -> list[Gain]:
    """Every matched sale of one portfolio, under the law of its day, in the order they were made."""
    kinds = {t.id: t.kind for t in txns}
    out = []
    for m in book.matches:
        if kinds.get(m.sale_id) == "WRITE_OFF":     # no transfer, so neither gain nor loss
            continue
        r, cost, proceeds, note, value = rule(cls(m.asset), m.acquired, m.sold, m.intraday), m.cost, m.proceeds, "", None
        if r.section in ("112A", "198") and m.acquired <= FAIR_DAY:
            price = fair(m.root or m.asset) if m.base else None
            if price is None:
                note = UNKNOWN
            else:
                value = price * m.base
                cost = max(cost, min(value, proceeds))
        elif r.rate == INDEXED:
            cost, note = indexed(cost, m.acquired, m.sold), "Cost raised by the inflation index"
        if kinds.get(m.sale_id) == "BUYBACK":
            if deemed(m.sold):
                proceeds, cost, value, note = ZERO, m.cost, None, "Buyback: what was paid is income"
            elif date(2019, 7, 5) <= m.sold < date(2024, 10, 1):
                r, note = Rule("Not taxed", "Nil", "10(34A)"), "Buyback: the company paid the tax"
        out.append(Gain(portfolio, m.asset, cls(m.asset), m.sold, m.acquired, m.qty, proceeds, m.cost, cost, value, r, m.buy_id, m.base, note, m.sale_id))
    return _stripped(txns, book, out)[0] if stripping else out


def _stripped(txns: list[Txn], book: engine.Book, rows: list[Gain]) -> tuple[list[Gain], dict[int, Decimal]]:
    """Section 94(8): a loss on shares bought within three months before a bonus and sold within nine after it, while bonus shares are still
    held, is not a loss. It becomes the cost of those bonus shares. For shares, on sales from April 2022. With the rows, what each bonus's shares
    have had added to their cost, by its transaction."""
    bonuses: dict[int, list[Txn]] = defaultdict(list)
    for t in txns:
        if t.kind == "BONUS":
            bonuses[t.asset].append(t)
    if not bonuses:
        return rows, {}
    left = {t.id: sum((x.base for lots in book.lots.values() for x in lots if x.txn == t.id), ZERO) for b in bonuses.values() for t in b}
    later: list[dict[int, Decimal]] = []        # bonus shares still there after each row's whole sale: counted from the end back
    sale, now = None, left
    for g in reversed(rows):
        if g.sale_id != sale:
            sale, now = g.sale_id, dict(left)
        later.append(now)
        if g.buy_id in left:
            left[g.buy_id] += g.base
    later.reverse()
    extra: dict[int, Decimal] = defaultdict(lambda: ZERO)       # bonus → added to the cost of each of its shares
    out = []
    sale, before = None, {}             # what a sale's own loss adds goes to the bonus shares kept, not to those that went in the same sale
    for g, still in zip(rows, later):
        if g.sale_id != sale:
            sale, before = g.sale_id, dict(extra)
        if more := before.get(g.buy_id):
            g = replace(g, cost=g.cost + more * g.base, stripped=more * g.base, note=g.note or "Cost includes a loss under bonus stripping")
        b = next((t for t in bonuses.get(g.asset, ()) if g.gain < 0 and g.sold >= date(2022, 4, 1) and g.rule.term in ("Short term", "Long term")
                  and g.buy_id != t.id and after(t.date, -3) <= g.acquired < t.date <= g.sold <= after(t.date, 9) and still[t.id] > 0), None)
        if b:
            extra[b.id] += -g.gain / still[b.id]
            g = replace(g, cost=g.proceeds, stripped=g.stripped + g.gain, note="Bonus stripping: the loss joins the cost of the bonus shares")
        out.append(g)
    return out, extra


def unrealised(txns: list[Txn], book: engine.Book, on: date, price: Callable[[int], Decimal | None], cls: Callable[[int], str],
               fair: Callable[[int], Decimal | None], portfolio: int = 0) -> list[Gain]:
    """What is held, as if it were sold on ``on`` at the market. ``txns``: those up to that day."""
    out = []
    joined = _stripped(txns, book, gains(txns, book, cls, fair, stripping=False, portfolio=portfolio))[1]
    for aid, lots in book.lots.items():
        p = price(aid)
        if p is None:
            continue
        for x in lots:
            more = joined.get(x.txn, ZERO) * x.base
            r, cost, value, note = rule(cls(aid), x.acquired, on), x.cost + more, None, "Cost includes a loss under bonus stripping" if more else ""
            if r.section in ("112A", "198") and x.acquired <= FAIR_DAY:
                if x.base and (f := fair(x.root or aid)) is not None:
                    value = f * x.base
                    cost = max(cost, min(value, x.qty * p))
                else:
                    note = UNKNOWN
            elif r.rate == INDEXED:
                cost = indexed(cost, x.acquired, on)
            out.append(Gain(portfolio, aid, cls(aid), on, x.acquired, x.qty, x.qty * p, x.cost, cost, value, r, x.txn, x.base, note, stripped=more))
    return out


@dataclass(frozen=True)
class Income:
    portfolio: int
    asset: int
    day: date
    kind: str
    gross: Decimal
    tds: Decimal


def income(txns: Iterable[Txn], portfolio: int = 0) -> list[Income]:
    """Dividends and distributions, and buybacks while the law called them dividends."""
    names = {"DIVIDEND": "Dividend", "DISTRIBUTION": "Distribution"}
    return [Income(portfolio, t.asset, t.date, names.get(t.kind, "Buyback, taxed as dividend"), t.amount, t.tds) for t in txns
            if t.kind in engine.INCOME or t.kind == "BUYBACK" and deemed(t.date)]


def fair_prices(assets: Iterable[dict], day, now: Callable[[str, date], str], by_hand: dict[int, Decimal]) -> dict[int, Decimal]:
    """Each share's highest price on 31 January 2018: by hand when one is set for that day, else the exchange's, by ISIN or by symbol,
    which may have changed since. ``day``: that day's file, from ``market.day``."""
    by_isin, by_symbol = {}, {}
    if day is not None and len(day):
        for symbol, isin, high in zip(day["SYMBOL"], day["ISIN"], day["HIGH"]):
            by_isin[isin], by_symbol[now(symbol, FAIR_DAY)] = high, high
    out = {}
    for a in assets:
        got = by_hand.get(a["id"])
        if got is None:
            got = by_isin.get(a["isin"]) if a["isin"] else None
            got = by_symbol.get(a["symbol"]) if got is None and a["symbol"] else got
        if got is not None and got == got:
            out[a["id"]] = Decimal(str(got))
    return out
