"""The transaction and performance reports, each as a heading and its rows. Screen, Excel and PDF are made from the same ones."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from core import engine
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


KINDS_OF = {
    "Portfolio summary": "as on", "Transaction-wise returns": "period", "Holding period": "as on", "Transactions": "period",
    "Stock register": "period", "Closing balance": "as on", "Contract notes": "period", "Contract note charges": "period",
}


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
    names, places = desk.assets(), {p["id"]: p["name"] for p in desk.portfolios()}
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


def build(kind: str, desk: Desk, at: Scope, since: date, until: date, held: list[Holding]) -> Report:
    return {
        "Portfolio summary": lambda: summary(held), "Transaction-wise returns": lambda: returns(desk, at, since, until, held),
        "Holding period": lambda: holding_period(desk, at, until, held), "Transactions": lambda: transactions(desk, at, since, until),
        "Stock register": lambda: stock_register(desk, at, since, until), "Closing balance": lambda: closing(desk, at, until),
        "Contract notes": lambda: notes(desk, at, since, until, False), "Contract note charges": lambda: notes(desk, at, since, until, True),
    }[kind]()
