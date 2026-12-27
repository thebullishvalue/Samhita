"""The transaction and performance reports, each as a heading and its rows. Screen, Excel and PDF are made from the same ones."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from core import engine, tax
from core.engine import ZERO
from core.ledger import KINDS, Desk, Holding, Scope


@dataclass
class Report:
    title: str
    head: list[str]
    rows: list[list]
    places: list[int]                   # decimals of each column; 0 for a quantity, shown with those it has
    total: bool = True                  # the last row is the total
    signed: set[str] = field(default_factory=set)
    dated: str = "as on"                # or "period"
    note: str = ""
    strong: set[int] = field(default_factory=set)       # rows that are headings or totals inside the report


@dataclass
class Choice:
    """What a tax report is told besides its days."""
    cls: Callable[[int], str]                           # asset → how it is taxed
    fair: Callable[[int], Decimal | None]               # asset → its highest price on 31 January 2018
    equity: bool = True                                 # shares and equity funds; else the other funds
    stripping: bool = True


#: The report window's list, as MProfit groups it.
GROUPS = {
    "Prime": {"Advanced performance review": "period", "Advanced performance snapshot": "period", "Multi-period returns": "spans",
              "Multi-period returns, detailed": "spans"},
    "Performance": {"Portfolio summary": "as on", "Annualised return (XIRR)": "as on", "Transaction-wise returns": "period", "Historical valuation": "as on",
                    "Profit and loss summary": "period", "Holding period": "as on", "Stock in trade": "as on"},
    "Capital gains": {"Capital gains summary": "period", "Capital gains, ITR format": "period", "Schedule 112A": "period",
                      "Unrealised capital gains": "as on"},
    "Transactions": {"Transactions": "period", "Stock register": "period", "Closing balance": "as on", "Contract notes": "period",
                     "Contract note charges": "period"},
    "Income": {"Income summary": "period", "Income, detailed": "period"},
    "Tax software": {"ClearTax format": "period", "Winman format": "period"},
}
KINDS_OF = {k: v for g in GROUPS.values() for k, v in g.items()}
#: Those that need the market's prices on their day.
PRICED = {"Portfolio summary", "Transaction-wise returns", "Holding period", "Historical valuation", "Profit and loss summary", "Stock in trade",
          "Unrealised capital gains"}
#: Those that ask which shares, and whether to set aside a stripped loss.
TAXED = {*GROUPS["Capital gains"], *GROUPS["Tax software"]}
#: Those made by core/performance.py, beside an index.
EARNED = {*GROUPS["Prime"], "Annualised return (XIRR)"}


def _rate(a: Decimal, b: Decimal) -> Decimal | None:
    return a / b * 100 if b else None


def _yearly(cost: Decimal, value: Decimal, days: int) -> float | None:
    """Growth a year; none under a year, where it would mislead."""
    return (float(value / cost) ** (365 / days) - 1) * 100 if days >= 365 and cost > 0 and value > 0 else None


def summary(held: list[Holding]) -> Report:
    """MProfit's portfolio summary, in its columns."""
    known = lambda h: h.prev is not None                                                                              # noqa: E731
    rows = [[h.name, h.qty, h.average, h.cost, h.price, h.today if known(h) else None, _rate(h.today, h.value - h.today) if known(h) else None,
             h.gain, _rate(h.gain, h.cost), h.value] for h in held]
    cost, value, day = (sum((getattr(h, k) for h in held), ZERO) for k in ("cost", "value", "today"))
    rows.append(["Net worth", None, None, cost, None, day, _rate(day, value - day), value - cost, _rate(value - cost, cost), value])
    return Report("Portfolio summary", ["Asset name", "Quantity", "Avg. pur. price", "Amt. invested", "Curr. price", "Today's gain", "Today's gain %",
                                        "Overall gain", "Overall gain %", "Current value"], rows, [0, 0, *[2] * 8],
                  signed={"Today's gain", "Today's gain %", "Overall gain", "Overall gain %"})


def _prices(held: list[Holding]) -> dict[int, Decimal]:
    return {h.asset: h.price for h in held if h.price is not None}


def returns(desk: Desk, at: Scope, since: date, until: date, held: list[Holding]) -> Report:
    """Each purchase with what became of it: sold in the period, or still held at its end."""
    names, prices = desk.assets(), _prices(held)
    rows = []
    for pid in desk.members(at):
        book = desk.book(pid, until)
        for m in book.matches:
            if m.sold >= since:
                rows.append([names[m.asset]["name"], "Intraday" if m.intraday else "Closed", m.qty, m.acquired, m.cost / m.qty, m.cost, m.sold,
                             m.proceeds / m.qty, m.proceeds, m.gain, _rate(m.gain, m.cost), _yearly(m.cost, m.proceeds, (m.sold - m.acquired).days),
                             (m.sold - m.acquired).days])
        for aid, lots in book.lots.items():
            for x in lots:
                price = prices.get(aid)
                value = x.qty * price if price is not None else x.cost
                rows.append([names[aid]["name"], "Open", x.qty, x.acquired, x.cost / x.qty, x.cost, until, price, value, value - x.cost,
                             _rate(value - x.cost, x.cost), _yearly(x.cost, value, (until - x.acquired).days), (until - x.acquired).days])
    rows.sort(key=lambda r: (r[0].casefold(), r[3], r[6]))
    cost, value = sum((r[5] for r in rows), ZERO), sum((r[8] for r in rows), ZERO)
    rows.append(["Total", "", None, None, None, cost, None, None, value, value - cost, _rate(value - cost, cost), None, None])
    return Report("Transaction-wise returns", ["Asset name", "State", "Quantity", "Bought on", "Price", "Amount", "Sold on, or today", "Sale or current price",
                                               "Value", "Gain", "Gain %", "CAGR %", "Days held"], rows, [0, 0, 0, 0, 2, 2, 0, 2, 2, 2, 2, 2, 0],
                  signed={"Gain", "Gain %", "CAGR %"}, dated="period", note="Each purchase of a share, oldest first. CAGR from one year on.")


def holding_period(desk: Desk, at: Scope, until: date, held: list[Holding]) -> Report:
    names, prices = desk.assets(), _prices(held)
    rows = []
    for pid in desk.members(at):
        for aid, lots in desk.book(pid, until).lots.items():
            for x in lots:
                value = x.qty * prices[aid] if aid in prices else x.cost
                rows.append([names[aid]["name"], x.qty, x.acquired, (until - x.acquired).days, x.cost / x.qty, x.cost, value, value - x.cost])
    rows.sort(key=lambda r: (r[0].casefold(), r[2]))
    rows.append(["Total", None, None, None, None, *(sum((r[i] for r in rows), ZERO) for i in (5, 6, 7))])
    return Report("Holding period", ["Asset name", "Quantity", "Bought on", "Days held", "Price", "Amount", "Current value", "Gain"], rows,
                  [0, 0, 0, 0, 2, 2, 2, 2], signed={"Gain"})


def transactions(desk: Desk, at: Scope, since: date, until: date) -> Report:
    rows = [[r["asset"], date.fromisoformat(r["date"]), KINDS[r["kind"]], Decimal(r["qty"]) or None, Decimal(r["price"]) or None,
             Decimal(r["brokerage"]) + Decimal(r["charges"]) or None, Decimal(r["amount"]) or None, r["portfolio"], r["broker"] or "", r["contract"]]
            for r in reversed(desk.register(at)) if since.isoformat() <= r["date"] <= until.isoformat()]
    return Report("Transactions", ["Asset name", "Date", "Transaction", "Quantity", "Price", "Brokerage and charges", "Amount", "Portfolio", "Broker",
                                   "Contract note"], rows, [0, 0, 0, 0, 2, 2, 2, 0, 0, 0], total=False, dated="period")


_OUT = engine.SALES | {"TRANSFER_OUT", "MERGER"}


def stock_register(desk: Desk, at: Scope, since: date, until: date) -> Report:
    """Each share's quantity at the start, what came, what went, and at the end."""
    names = desk.assets()
    sums: dict[int, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO, ZERO])
    for pid in desk.members(at):
        before, after = desk.book(pid, since - timedelta(days=1)), desk.book(pid, until)
        for aid, (q, _) in before.holdings().items():
            sums[aid][0] += q
        for aid, (q, _) in after.holdings().items():
            sums[aid][2] += q
        for t in desk.txns(pid):
            if since <= t.date <= until and t.kind in _OUT:
                sums[t.asset][1] += t.qty
        for s in after.shorts:          # sold with nothing behind it: it never came, so it cannot have gone
            if since <= s.sold:
                sums[s.asset][1] -= s.qty
    rows = [[names[a]["name"], names[a]["isin"], o, c - o + gone, gone, c] for a, (o, gone, c) in sums.items() if o or gone or c]
    return Report("Stock register", ["Asset name", "ISIN", "Opening quantity", "Received", "Given", "Closing quantity"],
                  sorted(rows, key=lambda r: r[0].casefold()), [0] * 6, total=False, dated="period",
                  note="Received counts purchases, allotments, bonuses, splits and transfers in.")


def closing(desk: Desk, at: Scope, until: date) -> Report:
    names, places = desk.assets(), {p: desk.portfolio(p)["name"] for p in desk.members(at)}
    rows = [[names[a]["name"], names[a]["symbol"], names[a]["isin"], places[pid], q]
            for pid in desk.members(at) for a, (q, _) in desk.book(pid, until).holdings().items()]
    return Report("Closing balance", ["Asset name", "Symbol", "ISIN", "Portfolio", "Quantity"], sorted(rows, key=lambda r: (r[0].casefold(), r[3])),
                  [0] * 5, total=False)


def notes(desk: Desk, at: Scope, since: date, until: date, charges: bool) -> Report:
    """A line for each contract note: a day, a broker and a number, in one portfolio."""
    sums: dict[tuple, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
    for r in desk.register(at):
        if r["kind"] not in ("BUY", "SELL") or not since.isoformat() <= r["date"] <= until.isoformat():
            continue
        s = sums[r["date"], r["portfolio"], r["broker"] or "", r["contract"]]
        s[r["kind"]] += Decimal(r["qty"]) * Decimal(r["price"])
        s["brokerage"] += Decimal(r["brokerage"])
        s["charges"] += Decimal(r["charges"])
        s["net"] += Decimal(r["amount"]) * (1 if r["kind"] == "SELL" else -1)
        for k, v in json.loads(r["levies"] or "{}").items():
            if k != "stt_in":
                s[k] += Decimal(v)
    cols = ["brokerage", "stt", "stamp", "gst", "turnover", "other"] if charges else ["BUY", "SELL", "brokerage", "charges", "net"]
    rows = [[p, date.fromisoformat(d), b, c, *(s[k] for k in cols), *([sum((s[k] for k in cols), ZERO)] if charges else [])]
            for (d, p, b, c), s in sorted(sums.items())]
    if charges:
        rows = [r for r in rows if r[-1]]
    rows.append(["Total", None, "", "", *(sum((r[i] for r in rows), ZERO) for i in range(4, 4 + len(cols) + charges))])
    head = ["Brokerage", "STT", "Stamp duty", "GST", "Transaction charges", "Other", "In all"] if charges else ["Purchases", "Sales", "Brokerage",
                                                                                                             "Charges in cost", "Net"]
    return Report("Contract note charges" if charges else "Contract notes", ["Portfolio", "Date", "Broker", "Contract note", *head], rows,
                  [0, 0, 0, 0, *[2] * len(head)], signed=set() if charges else {"Net"}, dated="period",
                  note="Only what was entered or came with a broker's file; MProfit's export has no charges of its own." if charges else "")


# ── gains, as the return wants them ──────────────────────────────────────────────────────────────────────────────────
def _taxed(desk: Desk, at: Scope) -> list[int]:
    """The chosen portfolios, less those kept for trading: their profit is business income."""
    return [p for p in desk.members(at) if not desk.portfolio(p)["trading"]]


def gains(desk: Desk, at: Scope, since: date, until: date, how: Choice) -> list[tax.Gain]:
    out = []
    for pid in _taxed(desk, at):
        out += [g for g in tax.gains(desk.txns(pid), desk.book(pid), how.cls, how.fair, stripping=how.stripping, portfolio=pid)
                if since <= g.sold <= until]
    return sorted(out, key=lambda g: (g.sold, g.acquired))


def _mine(rows: list[tax.Gain], how: Choice) -> list[tax.Gain]:
    return [g for g in rows if (g.cls == "EQUITY") == how.equity]


def _sum(rows, what: str) -> Decimal:
    return sum((getattr(g, what) for g in rows), ZERO)


def _unknown(rows: list[tax.Gain], names: dict) -> str:
    """Said under every tax report whose figures miss that day's price."""
    blank = sorted({names[g.asset]["name"] for g in rows if g.note == tax.UNKNOWN})
    return f" The price of 31 January 2018 is not known for {', '.join(blank[:6])}{f' and {len(blank) - 6} more' if len(blank) > 6 else ''}: set it by hand from the share's menu, for that day." if blank else ""


def itr(desk: Desk, at: Scope, since: date, until: date, how: Choice) -> Report:
    """MProfit's ITR format, in its columns."""
    names = desk.assets()
    head = ["Asset name", "ISIN", "Sale date", "Qty. sold", "Sale price", "Sale amt.", "Pur. date", "Pur. price", "Price on 31 Jan 2018",
            "Value on 31 Jan 2018", "Cost of acquisition price", "Acquisition cost", "Capital gain"]
    rows, strong, notes = [], set(), []
    every = _mine(gains(desk, at, since, until, how), how)
    for term in tax.TERMS:
        mine = [g for g in every if g.rule.term == term]
        if not mine:
            continue
        strong.add(len(rows))
        rows.append([{"Intraday": "Intraday profit or loss", "Not taxed": "Not taxed"}.get(term, f"{term} capital gain"), "", *[None] * 11])
        rows += [[names[g.asset]["name"], names[g.asset]["isin"], g.sold, g.qty, g.proceeds / g.qty, g.proceeds, g.acquired, g.paid / g.qty,
                  g.fair / g.qty if g.fair is not None else None, g.fair, g.cost / g.qty, g.cost, g.gain] for g in mine]
        strong.add(len(rows))
        rows.append([f"Total, {term.lower()}", "", None, None, None, _sum(mine, "proceeds"), None, None, None, None, None, _sum(mine, "cost"), _sum(mine, "gain")])
        notes += [f"{names[g.asset]['name']}, sold {g.sold:%d %b %Y}: {g.note[0].lower()}{g.note[1:]}." for g in mine if g.note]
    if rows:
        rows.append(["Grand total", "", None, None, None, _sum(every, "proceeds"), None, None, None, None, None, _sum(every, "cost"), _sum(every, "gain")])
    return Report("Capital gains, ITR format", head, rows, [0, 0, 0, 0, 2, 2, 0, 2, 2, 2, 2, 2, 2], signed={"Capital gain"}, dated="period", strong=strong,
                  note=" ".join(dict.fromkeys(notes[:12])) + (f" And {len(notes) - 12} more." if len(notes) > 12 else ""))


def gains_summary(desk: Desk, at: Scope, since: date, until: date, how: Choice) -> Report:
    """Gains by the five parts of the year in which advance tax falls due."""
    sums: dict[tuple, list[Decimal]] = defaultdict(lambda: [ZERO] * 5)
    every = _mine(gains(desk, at, since, until, how), how)
    for g in every:
        sums[tax.TERMS.index(g.rule.term), tax.year_of(g.sold), g.rule.rate, g.rule.section][tax.period_of(g.sold)] += g.gain
    years = {k[1] for k in sums}
    rows = [[tax.TERMS[t] + (f", {y:%Y}-{(y.year + 1) % 100:02d}" if len(years) > 1 else ""), rate, section, *parts, sum(parts, ZERO)]
            for (t, y, rate, section), parts in sorted(sums.items())]
    if rows:
        rows.append(["Total", "", "", *(sum((r[i] for r in rows), ZERO) for i in range(3, 9))])
    names = [n for _, n in tax.PERIODS]
    limit = {tax.allowance(y) for y in years}
    note = f"Long-term gains on equity bear no tax up to ₹{'1,25,000' if limit == {Decimal(125000)} else '1,00,000 a year until March 2024, and ₹1,25,000 since' if len(limit) > 1 else '1,00,000'} in a year, across all of a person's accounts." if how.equity else ""
    return Report("Capital gains summary", ["Gain", "Rate", "Section", *names, "In all"], rows, [0, 0, 0, *[2] * 6], signed={*names, "In all"},
                  dated="period", note=note + _unknown(every, desk.assets()))


def schedule_112a(desk: Desk, at: Scope, since: date, until: date, how: Choice) -> Report:
    """The return's own columns. Each purchase made by 31 January 2018 on its own line, since the return compares its cost with that day's
    price line by line; the rest in one line, as the return now asks."""
    names = desk.assets()
    every = [g for g in gains(desk, at, since, until, how) if g.rule.section in ("112A", "198")]
    cut = date(2024, 7, 23)
    rows = []

    def line(first: str, sold: date, isin: str, name: str, got: list[tax.Gain], apart: bool) -> list:
        sale, paid, fair = _sum(got, "proceeds"), _sum(got, "bought"), sum((g.fair or ZERO for g in got), ZERO)
        qty, cost = _sum(got, "qty"), _sum(got, "cost")
        return [name, first, "BE" if sold < cut else "AE", isin, qty if apart else None, sale / qty if apart else None, sale, cost, paid,
                min(sale, fair) if apart else None, fair / qty if apart else None, fair if apart else None, ZERO, cost, sale - cost]
    for g in sorted((g for g in every if g.acquired <= engine.FAIR_DAY), key=lambda g: (names[g.asset]["name"].casefold(), g.sold, g.acquired)):
        rows.append(line("BE", g.sold, names[g.asset]["isin"], names[g.asset]["name"], [g], True))
    for early in (True, False):
        got = [g for g in every if g.acquired > engine.FAIR_DAY and (g.sold < cut) == early]
        if got:
            rows.append(line("AE", got[0].sold, "INNOTREQUIRD", "CONSOLIDATED", got, False))
    if rows:
        rows.append(["Total", "", "", "", None, None, *(sum((r[i] or ZERO for r in rows), ZERO) for i in (6, 7, 8, 9)), None,
                     *(sum((r[i] or ZERO for r in rows), ZERO) for i in (11, 12, 13, 14))])
    head = ["(3) Name of the share or unit", "(1a) Acquired", "(1b) Transferred", "(2) ISIN", "(4) Number", "(5) Sale price", "(6) Full value of consideration",
            "(7) Cost without indexation", "(8) Cost of acquisition", "(9) Lower of 6 and 11", "(10) Price on 31 Jan 2018", "(11) Value on 31 Jan 2018",
            "(12) Expenditure on transfer", "(13) Deductions", "(14) Balance"]
    return Report("Schedule 112A", head, rows, [0, 0, 0, 0, 0, *[2] * 10], signed={"(14) Balance"}, dated="period",
                  note="BE and AE: on or before, and after, 31 January 2018 in (1a), and before, and from, 23 July 2024 in (1b). The return asks for "
                       "shares bought since February 2018 in one line. Copy the figures into the portal's own template for the year. Expenses of "
                       "the sale are already out of (6)." + _unknown(every, names))


def unrealised(desk: Desk, at: Scope, until: date, held: list[Holding], how: Choice) -> Report:
    names, prices = desk.assets(), _prices(held)
    got = [g for pid in _taxed(desk, at) for g in tax.unrealised([t for t in desk.txns(pid) if t.date <= until], desk.book(pid, until), until, prices.get, how.cls, how.fair, pid)]
    sums: dict[tuple, list[tax.Gain]] = defaultdict(list)
    for g in _mine(got, how):
        sums[names[g.asset]["name"].casefold(), g.asset, tax.TERMS.index(g.rule.term)].append(g)
    rows, strong = [], set()

    def turns(x: list[tax.Gain]) -> date | None:
        """When the next of these becomes long term, by the rules of today."""
        days = [tax.after(g.acquired, months) + timedelta(days=1) for g in x if (months := tax.long_after(g.cls, g.acquired, until)) is not None]
        return min(days, default=None)
    for (_, aid, t), x in sorted(sums.items()):
        rows.append([names[aid]["name"], tax.TERMS[t], x[0].rule.rate, _sum(x, "qty"), _sum(x, "cost"), _sum(x, "proceeds"), _sum(x, "gain"),
                     turns(x) if t == 1 else None])
    if rows:
        for term in ("Short term", "Long term"):
            some = [r for r in rows if r[1] == term]
            if some:
                strong.add(len(rows))
                rows.append([f"Total, {term.lower()}", "", "", None, *(sum((r[i] for r in some), ZERO) for i in (4, 5, 6)), None])
        cut = len(rows) - len(strong)
        rows.append(["Total", "", "", None, *(sum((r[i] for r in rows[:cut]), ZERO) for i in (4, 5, 6)), None])
    return Report("Unrealised capital gains", ["Asset name", "If sold now", "Rate", "Quantity", "Cost for tax", "Current value", "Gain", "Next turns long term"], rows,
                  [0, 0, 0, 0, 2, 2, 2, 0], signed={"Gain"}, strong=strong, note=_unknown(_mine(got, how), names).strip())


def cleartax(desk: Desk, at: Scope, since: date, until: date, how: Choice) -> Report:
    """As MProfit gives it: the columns that ClearTax's template works out for itself are left blank."""
    names = desk.assets()
    every = [g for g in _mine(gains(desk, at, since, until, how), how) if g.rule.term in ("Short term", "Long term")]
    rows = [[names[g.asset]["isin"], names[g.asset]["name"], g.qty, g.acquired, g.bought, g.sold, g.proceeds / g.qty, None,
             g.fair / g.qty if g.fair is not None else None, None]
            for g in every]
    return Report("ClearTax format", ["ISIN", "Description of shares sold", "Number of Shares", "Date of Purchase (DD/MM/YYYY)", "Purchase Value",
                                      "Date of Sale (DD/MM/YYYY)", "Sale Price per Share", "Sale Value", "FMV per Share as on 31 Jan. 2018",
                                      "FMV as on 31 Jan. 2018"], rows, [0, 0, 0, 0, 2, 0, 4, 2, 2, 2], total=False, dated="period",
                  note="Copy each column into ClearTax's own template. Leave out those with a dash: the template works them out. Intraday trades are "
                       "business income and are not here." + _unknown(every, names))


def winman(desk: Desk, at: Scope, since: date, until: date, how: Choice) -> Report:
    names = desk.assets()
    every = [g for g in _mine(gains(desk, at, since, until, how), how) if g.rule.term in ("Short term", "Long term")]
    rows = [[names[g.asset]["name"], g.qty, g.acquired, g.sold, "Yes" if g.rule.term == "Long term" else "No", g.proceeds, None, None, g.bought,
             g.fair / g.qty if g.fair is not None else None]
            for g in every]
    return Report("Winman format", ["Particulars", "Quantity", "Date of Purchase", "Date of Transfer", "Is it LTCG?", "Sale consideration", "Selling Expenses",
                                    "Net Sale consideration", "Actual cost of Acquisition", "FMV u/s 55(2)(ac) per share/unit"], rows,
                  [0, 0, 0, 0, 0, 2, 2, 2, 2, 2], total=False, dated="period",
                  note="Copy each column into Winman's own Excel template. Those with a dash are worked out there. Intraday trades are business income and "
                       "are not here." + _unknown(every, names))


# ── income, profit, value ────────────────────────────────────────────────────────────────────────────────────────────
def _incomes(desk: Desk, at: Scope, since: date, until: date) -> list[tax.Income]:
    return [x for p in desk.members(at) for x in tax.income(desk.txns(p), p) if since <= x.day <= until]


def income(desk: Desk, at: Scope, since: date, until: date, detailed: bool) -> Report:
    names, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
    got = _incomes(desk, at, since, until)
    total = [_sum(got, "gross"), _sum(got, "tds"), _sum(got, "gross") - _sum(got, "tds")]
    note = "A distribution is interest, dividend and capital together. The trust's own statement says in what parts." if any(x.kind == "Distribution" for x in got) else ""
    if detailed:
        rows = [[names[x.asset]["name"], x.day, x.kind, x.gross, x.tds, x.gross - x.tds, places[x.portfolio]]
                for x in sorted(got, key=lambda x: (x.day, names[x.asset]["name"].casefold()))]
        if rows:
            rows.append(["Total", None, "", *total, ""])
        return Report("Income, detailed", ["Asset name", "Date", "Income type", "Gross amount", "TDS", "Net amount", "Portfolio"], rows, [0, 0, 0, 2, 2, 2, 0],
                      dated="period", note=note)
    sums: dict[tuple[str, str], list[tax.Income]] = defaultdict(list)
    for x in got:
        sums[names[x.asset]["name"], x.kind].append(x)
    rows = [[name, kind, _sum(x, "gross"), _sum(x, "tds"), _sum(x, "gross") - _sum(x, "tds")]
            for (name, kind), x in sorted(sums.items(), key=lambda k: (k[0][0].casefold(), k[0][1]))]
    if rows:
        rows.append(["Total", "", *total])
    return Report("Income summary", ["Asset name", "Income type", "Gross amount", "TDS", "Net amount"], rows, [0, 0, 2, 2, 2], dated="period", note=note)


def profit(desk: Desk, at: Scope, since: date, until: date, held: list[Holding]) -> Report:
    """What each share brought in the period, sold or paid, and what stands unrealised at its end."""
    names = desk.assets()
    sums: dict[int, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO, ZERO])
    for pid in desk.members(at):
        for m in desk.book(pid, until).matches:
            if m.sold >= since:
                sums[m.asset][0] += m.gain
        for t in desk.txns(pid):
            if t.kind in engine.INCOME and since <= t.date <= until:
                sums[t.asset][1] += t.amount
    for h in held:
        sums[h.asset][2] += h.gain
    rows = [[names[a]["name"], *v, sum(v, ZERO)] for a, v in sums.items() if any(v)]
    rows.sort(key=lambda r: r[0].casefold())
    if rows:
        rows.append(["Total", *(sum((r[i] for r in rows), ZERO) for i in range(1, 5))])
    return Report("Profit and loss summary", ["Asset name", "Realised", "Income", "Unrealised at the end", "In all"], rows, [0, 2, 2, 2, 2],
                  signed={"Realised", "Unrealised at the end", "In all"}, dated="period",
                  note="Realised gains and income are the period's. The unrealised gain is all of it, since each purchase.")


def valuation(held: list[Holding]) -> Report:
    value = sum((h.value for h in held), ZERO)
    rows = [[h.name, h.qty, h.price, h.value, _rate(h.value, value)] for h in held]
    rows.append(["Total", None, None, value, None])
    return Report("Historical valuation", ["Asset name", "Quantity", "Price", "Value", "Part of the whole %"], rows, [0, 0, 2, 2, 2])


def stock_in_trade(desk: Desk, at: Scope, until: date, held: list[Holding]) -> Report:
    """The closing stock of trading portfolios: each share at cost or at market, whichever is lower."""
    names, prices = desk.assets(), _prices(held)
    sums: dict[int, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO])
    for pid in desk.members(at):
        if desk.portfolio(pid)["trading"]:
            for aid, (qty, cost) in desk.book(pid, until).holdings().items():
                sums[aid][0] += qty
                sums[aid][1] += cost
    rows = []
    for aid, (qty, cost) in sums.items():
        market = qty * prices[aid] if aid in prices else None
        rows.append([names[aid]["name"], qty, cost, market, min(cost, market) if market is not None else cost])
    rows.sort(key=lambda r: r[0].casefold())
    if rows:
        rows.append(["Total", None, *(sum((r[i] or ZERO for r in rows), ZERO) for i in (2, 3, 4))])
    return Report("Stock in trade", ["Asset name", "Quantity", "At cost", "At market", "Lower of the two"], rows, [0, 0, 2, 2, 2],
                  note="Portfolios marked as trading only. A share with no price stands at cost.")


def build(kind: str, desk: Desk, at: Scope, since: date, until: date, held: list[Holding], how: Choice | None = None) -> Report:
    how = how or Choice(lambda a: "EQUITY", lambda a: None)
    return {
        "Portfolio summary": lambda: summary(held), "Transaction-wise returns": lambda: returns(desk, at, since, until, held),
        "Holding period": lambda: holding_period(desk, at, until, held), "Transactions": lambda: transactions(desk, at, since, until),
        "Stock register": lambda: stock_register(desk, at, since, until), "Closing balance": lambda: closing(desk, at, until),
        "Contract notes": lambda: notes(desk, at, since, until, False), "Contract note charges": lambda: notes(desk, at, since, until, True),
        "Historical valuation": lambda: valuation(held), "Profit and loss summary": lambda: profit(desk, at, since, until, held),
        "Stock in trade": lambda: stock_in_trade(desk, at, until, held), "Capital gains summary": lambda: gains_summary(desk, at, since, until, how),
        "Capital gains, ITR format": lambda: itr(desk, at, since, until, how), "Schedule 112A": lambda: schedule_112a(desk, at, since, until, how),
        "Unrealised capital gains": lambda: unrealised(desk, at, until, held, how), "Income summary": lambda: income(desk, at, since, until, False),
        "Income, detailed": lambda: income(desk, at, since, until, True), "ClearTax format": lambda: cleartax(desk, at, since, until, how),
        "Winman format": lambda: winman(desk, at, since, until, how),
    }[kind]()
