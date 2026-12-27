"""Brokers' trade files and holding statements: a sheet with a heading somewhere near its top.

Two brokers' files are known by their headings. Any other is read once its columns have been matched; the match is
kept, and the next file with the same heading needs no asking. Every fill of an order is a line here; the record joins
a day's fills of one share into one transaction, as MProfit does.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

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
    "client": ("client code", "client id", "clientcode", "client", "ucc", "unique client code", "trading code", "party code"),
}
LABELS = {"date": "Date", "name": "Share's name", "symbol": "Symbol", "isin": "ISIN", "side": "Buy or sell", "qty": "Quantity",
          "price": "Price before brokerage", "net": "Price after brokerage", "brokerage": "Brokerage", "amount": "Amount", "trade": "Trade number",
          "exchange": "Exchange", "client": "Client code"}
_BUY, _SELL = {"b", "buy", "bought", "purchase", "p"}, {"s", "sell", "sold", "sale"}
RELIGARE = "Religare trade book"


@dataclass(frozen=True)
class Template:
    """What is known of one broker's file. Only what was read from a real one stands here."""
    broker: str
    file: str                           # as the broker calls it, and in what form
    where: str                          # where the client's code is written
    heads: frozenset[str]               # the words its heading always has
    named: str                          # the file's own name, with the client's code in it


TEMPLATES = {
    "Zerodha tradebook": Template("Zerodha", "Tradebook for Equity, Excel or CSV", "Above the heading, or in the file's name", frozenset(
        {"symbol", "isin", "trade date", "exchange", "segment", "trade type", "quantity", "price", "trade id", "order id"}), r"tradebook-([A-Z0-9]{5,8})-"),
    RELIGARE: Template("Religare", "Trade History Cash, Excel", "Above the heading, and in the file's name", frozenset(
        {"transaction date", "scrip name", "exchange", "book type", "settlement no", "trade no", "transaction type", "qty", "market price", "transaction price",
         "amount"}), r"(?:^|-)([A-Z]{1,4}\d{3,6})_\d{8,}"),
}


@dataclass
class Sheet:
    """One file, opened: its heading, the lines beneath, and what stands above."""
    head: list[str]
    lines: list[tuple[int, list]]
    above: list[list[str]]
    kind: str = ""                      # which known file it is
    broker: str = ""
    name: str = ""                      # the sheet's, in a workbook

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
    clients: tuple[str, ...] = ()       # every client named in the lines, when they are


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


def sense(s: Sheet) -> dict[str, int]:
    """Field → its column, by the heading's words, and for the date and the side by what stands beneath."""
    cols = guess(s.head)
    seen = [cells for _, cells in s.lines[:200]]
    for i, h in enumerate(s.head):
        cells = [c[i] for c in seen if _word(c[i])]
        if not h or i in cols.values() or len(cells) < max(1, len(seen) / 2):
            continue
        if "side" not in cols and all(_word(c) in _BUY | _SELL for c in cells):
            cols["side"] = i
        elif "date" not in cols and all(map(_is_day, cells)):
            cols["date"] = i
    return cols


def is_money(head: list[str]) -> bool:
    """Whether the heading is of a ledger of money: what was paid and received, with no share in it."""
    side = lambda *w: any(re.search(rf"\b({'|'.join(w)})\b", h) for h in head)                                             # noqa: E731
    return side("dr", "debit") and side("cr", "credit") and not {"name", "symbol", "isin", "price"} & set(guess(head))


def has_minus(s: Sheet, column: int) -> bool:
    return any(str(cells[column]).strip().startswith(("-", "\u2212")) for _, cells in s.lines)


def _is_day(cell) -> bool:
    try:
        return bool(_day(cell))
    except EntryError:
        return False


def plain(data: bytes) -> str:
    """A text file's words, however they were written down. Excel's “Unicode text” begins with two bytes that say so."""
    for how in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return data.decode(how)
        except UnicodeDecodeError:
            break
    return data.decode("cp1252", "replace")


def tables(name: str, data: bytes) -> dict[str, pd.DataFrame]:
    """The file's sheets, cell by cell. A CSV is one, whatever parts its cells."""
    try:
        if data[:2] == b"PK" or name.lower().endswith(".xlsx"):
            return pd.read_excel(io.BytesIO(data), header=None, dtype=object, sheet_name=None)
        text = plain(data)
        first = text.splitlines()[:40]
        part = max(",;\t|", key=lambda c: max((line.count(c) for line in first), default=0))
        return {"": pd.DataFrame(list(csv.reader(io.StringIO(text), delimiter=part)), dtype=object)}
    except Exception as e:              # noqa: BLE001 — whatever the file is, it is not a sheet
        raise EntryError("The file could not be opened as a sheet.") from e


def _is_number(cell) -> bool:
    try:
        return bool(_word(cell)) and dec(cell) is not None
    except EntryError:
        return False


def _heads(df: pd.DataFrame, top: int, loose: bool) -> bool:
    """Whether a row is the heading: by its words, or, for a file in words of its own, by standing above lines with numbers."""
    head = [_word(c) for c in df.iloc[top]]
    named = [h for h in head if h]
    if not loose:
        found = guess(head)
        return "qty" in found and bool({"name", "symbol", "isin"} & set(found)) and (len(named) >= 3 or len(found) == len(named))
    if len(named) < 4 or len(set(named)) < len(named) or any(_is_number(c) for c in df.iloc[top]) or top + 1 >= len(df):
        return False
    below = list(df.iloc[top + 1])
    return sum(bool(_word(c)) for c in below) >= 4 and sum(map(_is_number, below)) >= 2


def open_sheet(name: str, data: bytes, loose: bool = False) -> list[Sheet]:
    """Every table in the file whose heading could be one of trades or holdings; with ``loose``, whatever its words."""
    out = []
    for title, df in tables(name, data).items():
        top = next((n for n in range(min(40, len(df))) if _heads(df, n, loose)), None)
        if top is None:
            continue
        head = [_word(c) for c in df.iloc[top]]
        lines = [(n + 1, list(df.iloc[n])) for n in range(top + 1, len(df))]
        above = [[str(c).strip() for c in df.iloc[n] if _word(c)] for n in range(top)]
        kind, by = next(((k, t.broker) for k, t in TEMPLATES.items() if t.heads <= set(head)), ("", ""))
        out.append(Sheet(head, lines, above, kind, by, str(title)))
    return out


_CLIENT = re.compile(r"^(?:client|ucc|trading|account)[ _]*(?:id|code|no\.?)?\s*[:\-]?\s*(.*)$", re.I)


def code_in_name(file: str, kind: str, known: list[str]) -> str:
    """The client's code from the file's own name: one that is known already, or one that stands where this broker writes it."""
    words = {w.upper() for w in re.split(r"[^A-Za-z0-9/]+", file.rsplit(".", 1)[0])}
    if found := {k.upper() for k in known} & words:
        return found.pop() if len(found) == 1 else ""
    m = re.search(TEMPLATES[kind].named, file) if kind in TEMPLATES else None
    return m.group(1) if m and any(c.isdigit() for c in m.group(1)) else ""


def client(s: Sheet) -> str:
    """The client's code, from what stands above the heading: beside its label, or after it in one cell."""
    for line in s.above:
        for i, c in enumerate(line):
            m = _CLIENT.match(c.strip())
            if m and re.search(r"client|ucc", c, re.I) and "name" not in c.lower():
                code = m.group(1).strip() or (line[i + 1].strip() if i + 1 < len(line) else "")
                if re.fullmatch(r"[A-Za-z0-9/\-]{2,20}", code) and any(ch.isdigit() for ch in code):
                    return code
    return ""


#: Bonds and government paper by their ISIN, or by the exchange's ending of their symbol.
_BOND = re.compile(r"IN0|INE.{4}(07|08)")
_BOND_SYMBOL = re.compile(r"-(GB|GS|TB|SG|N[0-9A-Z]|Y[0-9A-Z]|Z[0-9A-Z])$")


def _day(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 25_000 < v < 80_000:         # Excel's own count of days, in a cell not marked as a date
        return date(1899, 12, 30) + timedelta(days=int(v))
    v = re.sub(r"[T\s]+\d{1,2}:\d{2}.*$", "", " ".join(str(v).split()))              # the time of day is not kept
    for f in ("%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d-%b-%y", "%d/%m/%y", "%d-%m-%y", "%d %b %y", "%d/%b/%Y",
              "%d.%m.%Y", "%Y/%m/%d", "%Y%m%d", "%b %d, %Y"):
        try:
            return datetime.strptime(v, f).date()
        except ValueError:
            continue
    raise EntryError(f"{v} is not a date.")


def read(sheets: list[Sheet], columns: dict[str, int] | None = None, kind: str = "", broker: str = "") -> Trades:
    """The trades in a file. ``columns`` for a file that is not known: field → column."""
    first = sheets[0]
    out = Trades(first.kind or kind or "Broker's trades", broker=first.broker or broker, account=client(first))
    seen: dict[str, None] = {}
    for s in sheets:
        if s.sign != first.sign:
            out.aside.append(Aside(0, f"The sheet “{s.name}”, {len(s.lines):,} lines", "Its columns differ from the first sheet's. Save it as a file of its own"))
            continue
        cols = columns or guess(s.head)
        shifted: list[tuple[int, list]] = []
        for n, cells in s.lines:
            if not any(_word(c) for c in cells):
                continue
            get = lambda f: cells[cols[f]] if f in cols and _word(cells[cols[f]]) else None        # noqa: E731
            label = " ".join(str(get("name") or get("symbol") or get("isin") or "").split())
            if get("client"):
                seen[re.sub(r"\.0$", "", str(get("client")).strip()).upper()] = None
            what = f"{get('date') or ''} · {label}"
            segment = _word(get("segment"))
            if segment and segment not in ("eq", "equity", "cash", "cm", "nse eq", "bse eq", "nse", "bse"):
                out.aside.append(Aside(n, what, f"{str(get('segment')).upper()}: not held in Samhita yet"))
                continue
            if _BOND.match(str(get("isin") or "").strip().upper()) or _BOND_SYMBOL.search(str(get("symbol") or "").strip().upper()):
                out.aside.append(Aside(n, what, "A bond: not held in Samhita yet"))
                continue
            side = _word(get("side"))
            if s.kind == RELIGARE and re.fullmatch(r"-?\d+", side):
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
    out.clients = tuple(seen)
    if len(seen) == 1:
        out.account = out.account or next(iter(seen))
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
    out: dict[str, Row] = {}
    for s in sheets:
        seen, out = out, dict(out)      # a workbook may repeat a sheet's shares in another that gathers all: counted once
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
            if key in seen:
                continue
            if key in out:
                out[key].qty += qty
            else:
                out[key] = Row(n, date.today(), "OPENING", label, qty, symbol=get("symbol").upper(), isin=get("isin").upper())
    return list(out.values())
