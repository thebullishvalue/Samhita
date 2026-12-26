"""Brokers' trade files and holding statements: a sheet with a heading somewhere near its top.

Two brokers' files are known by their headings. Any other is read once its columns have been matched; the match is
kept, and the next file with the same heading needs no asking. Every fill of an order is a line here; the record joins
a day's fills of one share into one transaction, as MProfit does.
"""

from __future__ import annotations

import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

import pandas as pd

from core.engine import ZERO
from core.ledger import Aside, EntryError, Row, dec

#: What a line can tell, by the words brokers head it with.
FIELDS = {
    "date": ("trade date", "transaction date", "date", "trade dt", "tran date", "deal date"),
    "name": ("scrip name", "stock name", "security name", "company name", "instrument", "scrip", "security", "stock", "company", "asset name",
             "asset", "name", "name of the security", "security description", "isin name"),
    "symbol": ("symbol", "trading symbol", "tradingsymbol", "scrip symbol", "nse symbol", "scrip code", "ticker"),
    "isin": ("isin", "isin code", "isin no", "isin number"),
    "side": ("trade type", "transaction type", "buy/sell", "type", "side", "b/s", "buy / sell", "action", "trans type", "trans. type"),
    "qty": ("quantity", "qty", "qty.", "trade qty", "traded quantity", "traded qty", "executed qty", "filled qty",
            "quantity available", "current balance", "closing balance", "balance", "holding", "net qty", "total quantity", "current bal.", "holdings"),
    "price": ("price", "market price", "trade price", "rate", "market rate", "avg price", "average price", "traded price", "gross rate"),
    "net": ("transaction price", "net rate", "net price", "price incl brokerage"),
    "brokerage": ("brokerage", "brokerage amount", "total brokerage"),
    "amount": ("amount", "net amount", "trade value", "value", "net total", "net value"),
    "trade": ("trade id", "trade no", "trade no.", "trade number", "tradeno", "tradeid"),
    "exchange": ("exchange", "exch", "market"),
    "segment": ("segment",),
}
LABELS = {"date": "Date", "name": "Share's name", "symbol": "Symbol", "isin": "ISIN", "side": "Buy or sell", "qty": "Quantity",
          "price": "Price before brokerage", "net": "Price after brokerage", "brokerage": "Brokerage", "amount": "Amount", "trade": "Trade number",
          "exchange": "Exchange"}
_BUY, _SELL = {"b", "buy", "bought", "purchase", "p"}, {"s", "sell", "sold", "sale"}
_KNOWN = {
    "Zerodha tradebook": ({"symbol", "isin", "trade date", "exchange", "segment", "trade type", "quantity", "price", "trade id", "order id"}, "Zerodha"),
    "Trade History Cash": ({"transaction date", "scrip name", "exchange", "book type", "settlement no", "trade no", "transaction type", "qty",
                            "market price", "transaction price", "amount"}, ""),
}


@dataclass
class Sheet:
    """One file, opened: its heading, the lines beneath, and what stands above."""
    head: list[str]
    lines: list[tuple[int, list]]
    above: list[list[str]]
    kind: str = ""                      # which known file it is
    broker: str = ""

    @property
    def sign(self) -> str:
        """What tells this shape of file from another."""
        return "|".join(self.head)


@dataclass
class Trades:
    kind: str
    rows: list[Row] = field(default_factory=list)
    aside: list[Aside] = field(default_factory=list)
    broker: str = ""
    account: str = ""
    mended: int = 0


def _word(cell) -> str:
    return " ".join(str("" if cell is None or cell != cell else cell).replace("_", " ").lower().split())


def guess(head: list[str]) -> dict[str, int]:
    """Field → its column, by the usual words. The earlier word in a field's list wins."""
    out: dict[str, int] = {}
    for f, words in FIELDS.items():
        at = next((head.index(w) for w in words if w in head and head.index(w) not in out.values()), None)
        if at is not None:
            out[f] = at
    return out


def open_sheet(name: str, data: bytes) -> list[Sheet]:
    """Every table in the file whose heading could be one of trades or holdings."""
    try:
        if data[:2] == b"PK" or name.lower().endswith(".xlsx"):
            raw = list(pd.read_excel(io.BytesIO(data), header=None, dtype=object, sheet_name=None).values())
        else:
            import csv
            text = data.decode("utf-8-sig", "replace")
            rows = list(csv.reader(io.StringIO(text)))
            raw = [pd.DataFrame(rows, dtype=object)]
    except Exception as e:              # noqa: BLE001 — whatever the file is, it is not a sheet
        raise EntryError("The file could not be opened as a sheet.") from e
    out = []
    for df in raw:
        for top in range(min(40, len(df))):
            head = [_word(c) for c in df.iloc[top]]
            found = guess(head)
            if "qty" in found and {"name", "symbol", "isin"} & set(found) and len([h for h in head if h]) >= 3:
                lines = [(n + 1, list(df.iloc[n])) for n in range(top + 1, len(df))]
                above = [[str(c).strip() for c in df.iloc[n] if _word(c)] for n in range(top)]
                s = Sheet(head, lines, above)
                s.kind, s.broker = next(((k, b) for k, (need, b) in _KNOWN.items() if need <= set(head)), ("", ""))
                out.append(s)
                break
    return out


def _above(s: Sheet, word: str) -> str:
    for line in s.above:
        for i, c in enumerate(line):
            if re.sub(r"[\s:]+", " ", c).strip().lower() == word and i + 1 < len(line):
                return line[i + 1]
    return ""


def _day(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    v = str(v).strip()
    for f in ("%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d-%b-%y", "%d/%m/%y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
              "%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
        try:
            return datetime.strptime(v, f).date()
        except ValueError:
            continue
    raise EntryError(f"{v} is not a date.")


def read(sheets: list[Sheet], columns: dict[str, int] | None = None, kind: str = "", broker: str = "") -> Trades:
    """The trades in a file. ``columns`` for a file that is not known: field → column."""
    first = sheets[0]
    out = Trades(first.kind or kind or "Broker's trades", broker=first.broker or broker, account=_above(first, "client id"))
    for s in sheets:
        if s.sign != first.sign:
            continue
        cols = columns or guess(s.head)
        shifted: list[tuple[int, list]] = []
        for n, cells in s.lines:
            if not any(_word(c) for c in cells):
                continue
            get = lambda f: cells[cols[f]] if f in cols and _word(cells[cols[f]]) else None        # noqa: E731
            label = " ".join(str(get("name") or get("symbol") or get("isin") or "").split())
            what = f"{get('date') or ''} · {label}"
            segment = _word(get("segment"))
            if segment and segment not in ("eq", "equity", "cash", "cm", "nse eq", "bse eq", "nse", "bse"):
                out.aside.append(Aside(n, what, f"{str(get('segment')).upper()}: not held in Samhita yet"))
                continue
            side = _word(get("side"))
            if s.kind == "Trade History Cash" and re.fullmatch(r"-?\d+", side):
                shifted.append((n, cells))
                continue
            try:
                when, qty = _day(get("date")), dec(get("qty"))
                if side and side not in _BUY | _SELL:
                    out.aside.append(Aside(n, what, f"“{get('side')}” is neither a purchase nor a sale"))
                    continue
                kindof = "SELL" if side in _SELL or (not side and qty < 0) else "BUY"
                qty = abs(qty)
                net, price, amount = dec(get("net")), dec(get("price")), abs(dec(get("amount")))
                price = price or net or (amount / qty if qty else ZERO)
                brokerage = abs(net - price) * qty if net else abs(dec(get("brokerage")))
                amount = net * qty if net else qty * price + (brokerage if kindof == "BUY" else -brokerage)
            except (EntryError, ArithmeticError):
                out.aside.append(Aside(n, what, "The date or a number cannot be read"))
                continue
            if not label or qty <= 0 or price <= 0 or amount < 0:
                out.aside.append(Aside(n, what, "It has no share, quantity or price"))
                continue
            out.rows.append(_row(n, when, kindof, label, qty, price, amount, brokerage, get))
        _mend(shifted, cols, out)
    out.rows.sort(key=lambda r: (r.date, r.line))
    out.aside.sort(key=lambda a: a.line)
    if not out.rows and not out.aside:
        raise EntryError("There are no trades in this file.")
    return out


def _row(n, when, kind, label, qty, price, amount, brokerage, get) -> Row:
    trade, exchange = str(get("trade") or "").strip(), str(get("exchange") or "").strip().upper()
    return Row(n, when, kind, label, qty, price, amount, symbol=str(get("symbol") or "").strip().upper(), isin=str(get("isin") or "").strip().upper(),
               brokerage=brokerage, exchange=exchange, trade=f"{exchange}|{when}|{trade}|{kind}|{label.casefold()}" if trade else "")


def _mend(lines: list[tuple[int, list]], cols: dict[str, int], out: Trades) -> None:
    """Lines whose cells moved one to the left: the side is lost, the quantity stands in its place, the amount after it.

    A minus on both means a sale. A line is mended only when its order's lines all agree on that and on the price; else it is left aside.
    """
    orders: dict = defaultdict(list)
    for n, cells in lines:
        try:
            qty, amount = dec(cells[cols["side"]]), dec(cells[cols["qty"]])
            orders[str(cells[cols["trade"] - 1]), _day(cells[cols["date"]])].append((n, cells, qty, amount))
        except (EntryError, KeyError):
            out.aside.append(Aside(n, str(cells[1]), "Its cells have moved and cannot be read"))
    for (_, when), got in orders.items():
        each = [a / q for _, _, q, a in got if q]
        sure = len(each) == len(got) > 1 and min(each) > 0 and max(each) <= min(each) * dec("1.01") and len({q > 0 for _, _, q, _ in got}) == 1
        for n, cells, qty, amount in got:
            label = " ".join(str(cells[cols["name"]]).split())
            if not sure:
                out.aside.append(Aside(n, f"{when:%d %b %Y} · {label}", "Its cells have moved and nothing else confirms them"))
                continue
            get = lambda f, c=cells: c[cols[f]] if f in cols and f not in ("side", "qty") else None                   # noqa: E731
            row = _row(n, when, "BUY" if qty > 0 else "SELL", label, abs(qty), amount / qty, abs(amount), ZERO, get)
            row.note = "Mended: price after brokerage"
            out.rows.append(row)
            out.mended += 1


def read_holdings(sheets: list[Sheet]) -> list[Row]:
    """A broker's or depository's holding statement: each share and its quantity, pledged shares included."""
    out: dict[tuple, Row] = {}
    for s in sheets:
        cols = guess(s.head)
        have = [i for i, h in enumerate(s.head) if h == "quantity available" or h.startswith("quantity pledged")] or [cols["qty"]]
        for n, cells in s.lines:
            get = lambda f: str(cells[cols[f]]).strip() if f in cols and _word(cells[cols[f]]) else ""                # noqa: E731
            label = " ".join((get("name") or get("symbol") or get("isin")).split())
            try:
                qty = sum((dec(cells[i] if _word(cells[i]) else 0) for i in have), ZERO)
            except EntryError:
                continue
            if not label or not qty or label.lower() in ("total", "grand total"):
                continue
            key = (get("isin") or get("symbol") or label).upper()
            if key in out:
                out[key].qty += qty
            else:
                out[key] = Row(n, date.today(), "OPENING", label, qty, symbol=get("symbol").upper(), isin=get("isin").upper())
    return list(out.values())
