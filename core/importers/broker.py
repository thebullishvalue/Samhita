"""Brokers' trade files and holding statements: a sheet with a heading somewhere near its top.

Two brokers' files are known by their headings. Any other is read once its columns have been matched; the match is
kept, and the next file with the same heading needs no asking. Every fill of an order is a line here; the record joins
a day's fills of one share into one transaction, as MProfit does.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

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
    title: str                          # what the file calls itself, above the heading
    also: tuple[str, ...] = ()          # what else its heading has, and is not needed


TEMPLATES = {
    "Zerodha tradebook": Template("Zerodha", "Tradebook for Equity, Excel or CSV", "Above the heading, or in the file's name", frozenset(
        {"symbol", "isin", "trade date", "exchange", "segment", "trade type", "quantity", "price", "trade id", "order id"}), r"tradebook-([A-Z0-9]{5,8})-", r"tradebook for", ("series", "auction", "order execution time", "expiry date")),
    RELIGARE: Template("Religare", "Trade History Cash, Excel", "Above the heading, and in the file's name", frozenset(
        {"transaction date", "scrip name", "exchange", "book type", "settlement no", "trade no", "transaction type", "qty", "market price", "transaction price",
         "amount"}), r"(?:^|-)([A-Z]{1,4}\d{3,6})_\d{8,}", r"trade history cash", ("series", "order no")),
}


class Mixed(EntryError):
    """What was read cannot be: a column holds something else than its heading says."""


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
    named: str = ""                     # the client's name, as it stands above the heading
    words: frozenset[str] = frozenset()                             # every word above the heading
    summed: tuple[int, int] = (0, 0)    # of how many lines the amount was compared with quantity × price, and on how many it is not that


def _word(cell) -> str:
    return " ".join(str("" if cell is None or cell != cell else cell).replace("_", " ").lower().split())


def _bare(head: str) -> str:
    """A heading without what brokers change most: capitals, spaces, dots, dashes, and what stands in brackets."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"[(\[].*?[)\]]", "", head.lower())) or re.sub(r"[^a-z0-9]", "", head.lower())


_BARE = {f: [_bare(w) for w in words] for f, words in FIELDS.items()}


def guess(head: list[str]) -> dict[str, int]:
    """Field → its column, by the usual words. The earlier word in a field's list wins."""
    out: dict[str, int] = {}
    bare = [_bare(h) for h in head]
    for f, words in _BARE.items():
        at = next((bare.index(w) for w in words if w in bare and bare.index(w) not in out.values()), None)
        if at is not None:
            out[f] = at
    return out


#: A heading not among the usual words, by what it speaks of; taken only when it is the one such, and what stands beneath is of that kind.
_SPEAKS = {
    "isin": r"isin", "trade": r"(trade|deal|exec\w*|fill).*(id|no|num\w*|ref\w*)$", "date": r"(trade|tran\w*|deal|exec\w*|contract|buy.?sell).*(date|dt|day|time)|^dated?\b",
    "side": r"buy|sell|side|b.?s$|(trade|tran\w*|deal|order).*(type|nature|action)", "symbol": r"symbol|ticker|scrip.*(code|id)", "name": r"scrip|stock|securit|compan|instrument|share.*name|asset",
    "net": r"(net|tran\w*|incl\w*|after).*(price|rate)|(price|rate).*(incl|after|net)", "price": r"price|rate", "qty": r"qty|quantit|units|no.*of.*shares|^shares$", "brokerage": r"brokerage|\bbrok\b",
    "amount": r"amount|amt|value|total|consideration", "exchange": r"exch", "client": r"client|ucc|party", "segment": r"segment"}
_NOT = {"date": r"settle|expir|order|export|value", "price": r"net|tran|incl|after|strike|clos|brokerage", "net": r"date|amount", "side": r"date|qty|quantit|price|rate|amount|value|id$|no$", "qty": r"lot",
        "name": r"code|id$|type|isin|exchange", "trade": r"settle|order|note", "amount": r"brokerage|tax|stt|gst|duty|charge", "symbol": r"isin", "brokerage": r"rate|%"}
_ISIN = re.compile(r"IN[A-Z0-9]{9}\d")
NOT_DONE = "An order that was not carried out"
_NOT_DONE = re.compile(r"reject|cancel|pending|open|expired|lapsed|trigger|not |unexec|fail")


def _fits(f: str, cells: list) -> bool:
    """Whether what stands in a column can be what it was taken for, in all but a few of its lines."""
    full = [c for c in cells if _word(c)]
    if f in ("exchange", "segment", "client", "brokerage"):
        return bool(full) or f == "brokerage"
    good = {"date": _is_day, "isin": lambda c: bool(_ISIN.fullmatch(str(c).strip().upper())), "side": lambda c: _word(c) in _BUY | _SELL or bool(re.fullmatch(r"-?\d+", _word(c))),
            "qty": _is_number, "price": _is_number, "net": _is_number, "amount": _is_number, "trade": lambda c: any(ch.isdigit() for ch in str(c)),
            "name": lambda c: not _is_number(c), "symbol": lambda c: not _is_day(c)}[f]
    plain_side = f != "side" or sum(_word(c) in _BUY | _SELL for c in full) * 10 >= len(full) * 8
    return bool(full) and plain_side and len(full) * 10 >= len(cells) * 9 and sum(map(good, full)) * 20 >= len(full) * 19


def sense(s: Sheet) -> dict[str, int]:
    """Field → its column, by the heading's words, then by what a heading speaks of, and for the date, the side and the ISIN by what stands beneath."""
    cols = guess(s.head)
    seen = [cells for _, cells in s.lines if sum(bool(_word(c)) for c in cells) > 2][:300]
    column = lambda i: [c[i] for c in seen]                                                                                    # noqa: E731
    for f, words in _SPEAKS.items():
        if f not in cols:
            some = [i for i, h in enumerate(s.head) if h and i not in cols.values() and re.search(words, h) and not (f in _NOT and re.search(_NOT[f], h)) and _fits(f, column(i))]
            if len(some) == 1:
                cols[f] = some[0]
    free = [i for i, h in enumerate(s.head) if h and i not in cols.values()]
    for f in ("side", "isin", "date"):
        if f not in cols:
            some = [i for i in free if i not in cols.values() and _fits(f, column(i)) and not (f == "side" and all(_is_number(c) for c in column(i)))]
            alike = f == "date" and len({tuple(_day(c) if _is_day(c) else None for c in column(i)) for i in some}) == 1            # the day, and the day with its hour
            if len(some) == 1 or alike:
                cols[f] = some[0]
    return cols


def whole(cols: dict[str, int]) -> bool:
    """Whether the columns that a trade cannot do without are all there."""
    have = set(cols)
    return {"date", "qty", "side"} <= have and bool({"name", "symbol", "isin"} & have) and bool({"price", "net", "amount"} & have)


@dataclass
class Reading:
    """How a file is to be read. ``state``: known; yours, by a template made here; changed, a known one whose heading is no longer the same; or unknown."""
    state: str
    kind: str = ""
    broker: str = ""
    columns: dict[str, int] = field(default_factory=dict)
    renamed: list[tuple[str, str]] = field(default_factory=list)            # what the heading had, and what stands in its place
    gone: list[str] = field(default_factory=list)           # what it had, and has no more
    came: list[str] = field(default_factory=list)


def recognise(s: Sheet, file: str = "", saved: dict[str, tuple[str, dict[str, int], str]] | None = None, codes: dict[str, str] | None = None) -> Reading:
    """Which broker's file this is, even when the broker has since changed its heading.

    A changed heading is read by itself only when something else in the file says whose it is (its title, its name, or a client code, ``codes``: code → broker)
    and every column that is needed is found and holds what it should. Otherwise what is likely is handed on as a suggestion, for the reader to say."""
    saved = saved or {}
    if s.sign in saved:
        kind, columns, by = saved[s.sign]
        return Reading("yours", kind, by, columns)
    if s.kind:
        return Reading("known", s.kind, s.broker, guess(s.head))
    now = [_bare(h) for h in s.head]
    said = " ".join(c for line in s.above for c in line).lower()
    about = f"{said} {s.name.lower()} {file.lower()}"
    whose = {codes[c] for c in (codes or {}) if c.lower() in re.split(r"[^a-z0-9/]+", about)}
    best: tuple[float, Reading, bool] | None = None
    old: list[tuple[str, str, list[str], dict[str, int], str]] = [(k, t.broker, sorted(t.heads), {}, t.title) for k, t in TEMPLATES.items()]
    old += [(kind, by, [h for h in sign.split("|") if h], {f: sign.split("|").index(h) for f, i in columns.items() if (h := sign.split("|")[i])}, "")
            for sign, (kind, columns, by) in saved.items()]
    for (kind, by, heads, _, title), sign in zip(old, [*[""] * len(TEMPLATES), *saved]):
        kept = [h for h in heads if _bare(h) in now]
        part = len(kept) / max(1, len(heads))
        titled = bool(title and re.search(title, said))
        cue = titled or bool(by and by.lower() in about) or kind in TEMPLATES and bool(re.search(TEMPLATES[kind].named, file)) or bool(by) and by in whose
        if part < (0.2 if titled else 0.4 if cue else 0.6):            # a broker has other files too: only its title says that it is this one
            continue
        cols = sense(s)
        if sign:                        # by the words this template was given, before any others
            its = sign.split("|")
            mine = {f: now.index(_bare(its[i])) for f, i in saved[sign][1].items() if i < len(its) and _bare(its[i]) in now}
            cols = {**{f: i for f, i in cols.items() if i not in mine.values() and f in saved[sign][1]}, **mine}
        known = {_bare(h) for h in heads}
        known |= {_bare(h) for h in TEMPLATES[kind].also} if kind in TEMPLATES else set()
        was = {f: heads[i] for f, i in guess(heads).items()} if not sign else {f: sign.split("|")[i] for f, i in saved[sign][1].items()}
        pairs = [(w, s.head[cols[f]]) for f, w in was.items() if f in cols and _bare(w) not in now]
        got = Reading("changed", kind, by, cols, pairs, [h for h in heads if h not in kept and h not in dict(pairs)],
                      [h for h, b in zip(s.head, now) if h and b not in known and h not in dict(pairs).values()])
        rank = part + cue
        if best is None or rank > best[0]:
            best = (rank, got, cue or bool(sign) and part == 1)
    if best is None:
        by = next((t.broker for t in TEMPLATES.values() if t.broker.lower() in about), "") or (next(iter(whose)) if len(whose) == 1 else "")
        return Reading("unknown", "", by, sense(s))
    _, got, sure = best
    seen = [cells for _, cells in s.lines if sum(bool(_word(c)) for c in cells) > 2][:300]
    orders = any("status" in h for h in s.head) and not any("status" in h for sign in saved for h in sign.split("|") if saved[sign][0] == got.kind)      # of orders, not all of which became trades
    asked = {"side"} if got.kind in saved and "side" not in got.columns else set()
    if orders or not (sure and whole({**got.columns, **dict.fromkeys(asked, 0)}) and all(_fits(f, [c[i] for c in seen]) for f, i in got.columns.items())):
        got.state = "unknown"
    return got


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
    if data[:4] == b"\xd0\xcf\x11\xe0":      # Excel's own container before 2007, and since then what a protected workbook is wrapped in
        if "EncryptedPackage".encode("utf-16-le") in data:
            raise EntryError("This workbook is locked with a password. Open it, save a copy without one, and bring that in.")
        raise EntryError("This is Excel's old format, .xls. Open it, save it as .xlsx or CSV, and bring that in.")
    try:
        if data[:2] == b"PK" or name.lower().endswith(".xlsx"):
            try:
                return pd.read_excel(io.BytesIO(data), header=None, dtype=object, sheet_name=None)
            except Exception:           # noqa: BLE001 — brokers' programs write styles that Excel forgives and the reader does not
                return pd.read_excel(io.BytesIO(_unstyled(data)), header=None, dtype=object, sheet_name=None)
        text = plain(data)
        if re.match(r"\s*(<\?xml|<!doctype|<html|<table|<head|<body|<style|<meta)", text, re.I):
            got = _Page()               # a page of the web, or Excel's XML, under the name of a workbook
            got.feed(text)
            return {"": pd.DataFrame(got.rows, dtype=object)}
        first = text.splitlines()[:40]
        part = max(",;\t|", key=lambda c: max((line.count(c) for line in first), default=0))
        return {"": pd.DataFrame(list(csv.reader(io.StringIO(text), delimiter=part)), dtype=object)}
    except Exception as e:              # noqa: BLE001 — whatever the file is, it is not a sheet
        raise EntryError("The file could not be opened as a sheet.") from e


def _unstyled(data: bytes) -> bytes:
    """The workbook with every cell plain. A date is then Excel's count of days, which is read as one."""
    sheet = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    styles = (f'<styleSheet xmlns="{sheet}"><fonts count="1"><font/></fonts><fills count="1"><fill/></fills><borders count="1"><border/></borders>'
              f'<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="999">{"<xf/>" * 999}</cellXfs></styleSheet>')
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for it in old.infolist():
            new.writestr(it.filename, styles if it.filename == "xl/styles.xml" else old.read(it))
    return out.getvalue()


class _Page(HTMLParser):
    """The cells of every table in a page, one line after another."""
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.inside = False

    def handle_starttag(self, tag, attrs) -> None:
        tag = tag.rpartition(":")[2]
        if tag in ("tr", "row"):
            self.rows.append([])
        elif tag in ("td", "th", "cell"):
            if not self.rows:
                self.rows.append([])
            at = next((v for k, v in attrs if k.endswith("index") and v and v.isdigit()), None)          # empty cells are left out, and the next says its place
            self.rows[-1] += [""] * (min(int(at), 200) - 1 - len(self.rows[-1]) if at else 0)
            self.rows[-1].append("")
            self.inside = True

    def handle_endtag(self, tag) -> None:
        if tag.rpartition(":")[2] in ("td", "th", "cell", "tr", "row", "table"):
            self.inside = False

    def handle_data(self, data) -> None:
        if self.inside:
            self.rows[-1][-1] = " ".join(f"{self.rows[-1][-1]} {data}".split())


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
        top = next((n for n in range(min(60, len(df))) if _heads(df, n, loose)), None)
        if top is None:
            continue
        head = [_word(c) for c in df.iloc[top]]
        lines = [(n + 1, list(df.iloc[n])) for n in range(top + 1, len(df))]
        above = [[str(c).strip() for c in df.iloc[n] if _word(c)] for n in range(top)]
        bare = {_bare(h) for h in head}
        kind, by = next(((k, t.broker) for k, t in TEMPLATES.items() if {_bare(h) for h in t.heads} <= bare), ("", ""))
        out.append(Sheet(head, lines, above, kind, by, str(title)))
    return sorted(out, key=lambda s: not s.kind)            # a summary may stand before the trades


_CLIENT = re.compile(r"^(?:unique\s+)?(?:client|ucc|trading|user|login|party|customer)[ _]*(?:id|code|no\.?|number)?\s*(?:\([a-z ]*\))?\s*[:\-]*\s*(.*)$", re.I)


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
            if m and "name" not in c.lower():
                code = m.group(1).strip() or next((x.strip(" :-") for x in line[i + 1:] if x.strip(" :-")), "")
                code = re.split(r"[\s(,|]", code)[0]
                if re.fullmatch(r"[A-Za-z0-9/\-]{2,20}", code) and any(ch.isdigit() for ch in code):
                    return code
    return ""


def words(s: Sheet) -> frozenset[str]:
    """Every word above the heading, a code with a dash in it whole."""
    return frozenset(w.strip(".,;:()").upper() for line in s.above for c in line for w in [*re.split(r"[^A-Za-z0-9/]+", c), *c.split()]) - {""}


def client_name(s: Sheet) -> str:
    """Whose file it is, by name: beside its label above the heading."""
    for line in s.above:
        for i, c in enumerate(line):
            if m := re.match(r"^(?:client|account holder|customer|investor)?[ _']*s?\s*name\s*[:\-]*\s*(.*)$", c.strip(), re.I):
                name = m.group(1).strip() or next((x.strip(" :-") for x in line[i + 1:] if x.strip(" :-")), "")
                if re.fullmatch(r"[^\W\d][\w .,'&()/\-]{2,79}", name):
                    return " ".join(name.split()).title()
    return ""


#: Bonds and government paper by their ISIN, or by the exchange's ending of their symbol.
_BOND = re.compile(r"IN0|INE.{4}(07|08)")
_BOND_SYMBOL = re.compile(r"-(GB|GS|TB|SG|N[0-9A-Z]|Y[0-9A-Z]|Z[0-9A-Z])$")


def _month_first(cells: list) -> bool:
    """Whether a column writes the month before the day: some of its days could be nothing else, or, when all could be either, only then do they not fall on weekends."""
    pairs = [(int(m[1]), int(m[2]), int(m[3]) + 2000 * (len(m[3]) == 2)) for c in cells if isinstance(c, str) and (m := re.match(r"\s*(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b", c))]
    if not pairs or any(a > 12 for a, _, _ in pairs):
        return False
    if any(b > 12 for _, b, _ in pairs):
        return True
    days = set(pairs)
    idle = lambda way: sum(date(y, *way(a, b)).weekday() > 4 or date(y, *way(a, b)) > date.today() for a, b, y in days)          # noqa: E731
    return len(days) >= 4 and idle(lambda a, b: (b, a)) * 10 > len(days) and idle(lambda a, b: (a, b)) == 0


def _day(v, month_first: bool = False) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 25_000 < v < 80_000:         # Excel's own count of days, in a cell not marked as a date
        return date(1899, 12, 30) + timedelta(days=int(v))
    v = re.sub(r"[T\s]+\d{1,2}:\d{2}.*$", "", " ".join(str(v).split()))              # the time of day is not kept
    if month_first:
        v = re.sub(r"^(\d{1,2})([/.\-])(\d{1,2})([/.\-])", r"\3\2\1\4", v)
    if v.isdigit() and len(v) != 8:     # a settlement's number, 2025063, is no day
        raise EntryError(f"{v} is not a date.")
    for f in ("%Y-%m-%d", "%d %b %Y", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d-%b-%y", "%d/%m/%y", "%d-%m-%y", "%d %b %y", "%d/%b/%Y",
              "%d.%m.%Y", "%Y/%m/%d", "%Y%m%d", "%b %d, %Y", "%B %d, %Y", "%d-%B-%Y", "%d/%b/%y", "%d.%m.%y"):
        try:
            return datetime.strptime(v, f).date()
        except ValueError:
            continue
    raise EntryError(f"{v} is not a date.")


_PLACES = {"n": "NSE", "b": "BSE", "nse": "NSE", "bse": "BSE", "nse eq": "NSE", "bse eq": "BSE", "nse cm": "NSE", "bse cm": "BSE", "nsecm": "NSE", "bsecm": "BSE", "nse_eq": "NSE", "bse_eq": "BSE"}


def read(sheets: list[Sheet], columns: dict[str, int] | None = None, kind: str = "", broker: str = "", same: bool | None = None) -> Trades:
    """The trades in a file. ``columns`` for a file that is not known by its heading: field → column of the first sheet.
    ``same``: as this broker has always written it, so that its trade numbers are those of the files before."""
    first = sheets[0]
    same = not columns if same is None else same
    out = Trades(kind or first.kind or "Broker's trades", broker=broker or first.broker, account=client(first), named=client_name(first),
                 words=words(first))
    tried = off = parts = read_ = 0
    seen: dict[str, None] = {}
    for s in sheets:
        cols = columns or guess(s.head)
        if s.sign != first.sign and columns and all(first.head[i] in s.head for i in columns.values()):
            cols = {f: s.head.index(first.head[i]) for f, i in columns.items()}         # the same columns in another order
        elif s.sign != first.sign and not (s.kind and s.kind == first.kind):
            out.aside.append(Aside(0, f"The sheet “{s.name}”, {len(s.lines):,} lines", "Its columns differ from the first sheet's. Save it as a file of its own"))
            continue
        turned = _month_first([cells[cols["date"]] for _, cells in s.lines]) if "date" in cols else False
        paid = _amount_agrees(s, cols)
        shifted: list[tuple[int, list]] = []
        for n, cells in s.lines:
            if not any(_word(c) for c in cells) or [_word(c) for c in cells] == s.head:           # the heading again, on a new page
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
            state = next((_word(cells[i]) for i, h in enumerate(s.head) if "status" in h), "")
            if _NOT_DONE.search(state):
                out.aside.append(Aside(n, what, f"{NOT_DONE}: {state}"))
                continue
            side = _word(get("side"))
            if out.kind == RELIGARE and re.fullmatch(r"-?\d+", side):
                shifted.append((n, cells))
                continue
            try:
                when, qty = _day(get("date"), turned), dec(get("qty"))
                if side and side not in _BUY | _SELL:
                    out.aside.append(Aside(n, what, f"“{get('side')}” is neither a purchase nor a sale"))
                    continue
                kindof = "SELL" if side in _SELL or (not side and qty < 0) else "BUY"
                qty = abs(qty)
                net, price, amount = dec(get("net")), dec(get("price")), abs(dec(get("amount")))
                if amount and qty and (price or net):
                    tried += 1
                    off += min(abs(amount - qty * p) for p in (price, net) if p) > max(dec("1"), amount * dec("0.05"))
                fee = (amount - qty * price) * (1 if kindof == "BUY" else -1) if paid and amount and price and not net and get("brokerage") is None else ZERO
                price = price or net or (amount / qty if qty else ZERO)
                brokerage = abs(net - price) * qty if net else abs(dec(get("brokerage")))
                if amount * dec("0.0001") < fee <= amount * dec("0.05"):              # what was paid is said, and the price after brokerage is not
                    brokerage = fee
                amount = net * qty if net else qty * price + (brokerage if kindof == "BUY" else -brokerage)
                read_, parts = read_ + 1, parts + (qty != int(qty))
            except (EntryError, ArithmeticError):
                out.aside.append(Aside(n, what, "The date or a number cannot be read"))
                continue
            if not label or qty <= 0 or price <= 0 or amount < 0:
                out.aside.append(Aside(n, what, "It has no share, quantity or price"))
                continue
            out.rows.append(_row(n, when, kindof, label, qty, price, amount, brokerage, get, same))
        _mend(shifted, cols, out, same, next((i for i, h in enumerate(s.head) if _bare(h) in ("orderno", "orderid", "ordernumber")), -1), turned)
    out.clients, out.summed = tuple(seen), (tried, off)
    if len(seen) == 1:
        out.account = next(iter(seen))          # the lines say it of themselves; a label above may be of who took the file out
    out.rows.sort(key=lambda r: (r.date, r.line))
    out.aside.sort(key=lambda a: a.line)
    if not out.rows and not out.aside:
        raise EntryError("There are no trades in this file.")
    if parts * 20 > read_:
        raise Mixed(f"The quantity is not a whole number in {parts:,} of {read_:,} lines. The columns of this file are not what their headings say.")
    return out


def _amount_agrees(s: Sheet, cols: dict[str, int]) -> bool:
    """Whether the amount a file gives is quantity × price, but for what brokerage can be: only then is it what was paid."""
    if not {"amount", "qty", "price"} <= set(cols):
        return False
    some = [[abs(dec(c[cols[f]])) for f in ("amount", "qty", "price")] for _, c in s.lines if all(_is_number(c[cols[f]]) for f in ("amount", "qty", "price"))]
    return bool(some) and sum(abs(a - q * p) <= a * dec("0.05") for a, q, p in some) * 20 >= len(some) * 19


def _row(n, when, kind, label, qty, price, amount, brokerage, get, same: bool = True) -> Row:
    trade, exchange = str(get("trade") or "").strip(), str(get("exchange") or "").strip().upper()
    exchange = _PLACES.get(exchange.lower().replace("-", " "), exchange)
    trade = "" if re.fullmatch(r"[\d.]+E\+?\d+", trade, re.I) else re.sub(r"\.0$", "", trade)            # 2.1E+08: Excel has rounded it, and others are the same now
    return Row(n, when, kind, label, qty, price, amount, symbol=str(get("symbol") or "").strip().upper(), isin=str(get("isin") or "").strip().upper(),
               brokerage=brokerage, exchange=exchange, trade=f"{exchange}|{when}|{trade}|{kind}|{label.casefold()}" if trade else "",
               fill=True, sure=same and bool(trade))


def _mend(lines: list[tuple[int, list]], cols: dict[str, int], out: Trades, same: bool, order: int, turned: bool) -> None:
    """Lines whose cells moved one to the left: the side is lost, the quantity stands in its place, the amount after it.

    A minus on both means a sale. A line is mended only when its order's lines all agree on that and on the price; else it is left aside.
    """
    orders: dict = defaultdict(list)
    for n, cells in lines:
        try:
            qty, amount = dec(cells[cols["side"]]), dec(cells[cols["qty"]])
            orders[str(cells[order]) if order >= 0 else "", _day(cells[cols["date"]], turned)].append((n, cells, qty, amount))
        except (EntryError, KeyError):
            out.aside.append(Aside(n, str(cells[1]), "Its cells have moved and cannot be read"))
    for (_, when), got in orders.items():
        each = [a / q for _, _, q, a in got if q]
        sure = order >= 0 and len(each) == len(got) > 1 and min(each) > 0 and max(each) <= min(each) * dec("1.01") and len({q > 0 for _, _, q, _ in got}) == 1
        for n, cells, qty, amount in got:
            label = " ".join(str(cells[cols["name"]]).split())
            if not sure:
                out.aside.append(Aside(n, f"{when:%d %b %Y} · {label}", "Its cells have moved and nothing else confirms them"))
                continue
            get = lambda f, c=cells: c[cols[f]] if f in cols and f not in ("side", "qty") else None                   # noqa: E731
            row = _row(n, when, "BUY" if qty > 0 else "SELL", label, abs(qty), amount / qty, abs(amount), ZERO, get, same)
            row.note = "Mended: price after brokerage"
            out.rows.append(row)
            out.mended += 1


_HELD = re.compile(r"qty|quantit|units|no.*of.*shares|^shares$|^holdings?$|^balance$|(current|closing|net|total|free|available).*bal")
_PART = re.compile(r"price|rate|value|amount|cost|gain|loss|%|buy|sell|sold|bought|lot|discrepan|long.?term|short.?term|date|average|avg|ltp")
_WHOLE = re.compile(r"total|net|closing|current|balance|holding|held")
_LENT = re.compile(r"pledge|margin|loan|lien|lock|collateral|unsettled|\bt1\b")


def held_by(head: list[str]) -> list[int]:
    """The columns that together are what is held: the total where there is one, else what is free and what is pledged. None when that is not certain."""
    named = [i for i, h in enumerate(head) if h == "quantity available" or h.startswith("quantity pledged")]
    if named:
        return named
    some = [i for i, h in enumerate(head) if _HELD.search(h) and not _PART.search(h)]
    lent = [i for i in some if _LENT.search(head[i])]
    free = [i for i in some if i not in lent]
    if len(free) > 1:
        free = [i for i in free if "total" in head[i]] or [i for i in free if head[i] in ("quantity", "qty")] or [i for i in free if _WHOLE.search(head[i])]
    if len(free) != 1:
        return []
    return free + (lent if re.search(r"free|available", head[free[0]]) and "total" not in head[free[0]] else [])


def open_holdings(name: str, data: bytes) -> list[Sheet]:
    """The sheets that list what is held, whatever the broker calls its columns."""
    out = []
    for title, df in tables(name, data).items():
        for top in range(min(60, len(df))):
            head = [_word(c) for c in df.iloc[top]]
            if held_by(head) and _shares_in(head) and not any(_is_number(c) for c in df.iloc[top]):
                if {"side", "date"} <= set(guess(head)):
                    raise EntryError("This is a list of trades, not of what is held. Bring it in under Trades.")
                out.append(Sheet(head, [(n + 1, list(df.iloc[n])) for n in range(top + 1, len(df))], [[str(c).strip() for c in df.iloc[n] if _word(c)] for n in range(top)], name=str(title)))
                break
    return out


def _shares_in(head: list[str]) -> dict[str, int]:
    """Where a list names its shares."""
    cols = {f: i for f, i in guess(head).items() if f in ("name", "symbol", "isin")}
    for f in ("isin", "symbol", "name"):
        some = [i for i, h in enumerate(head) if i not in cols.values() and re.search(_SPEAKS[f] + ("|description" if f == "name" else ""), h) and not (_HELD.search(h) or _PART.search(h))]
        if f not in cols and some:
            cols[f] = some[0]
    return cols


def read_holdings(sheets: list[Sheet]) -> list[Row]:
    """A broker's or depository's holding statement: each share and its quantity, pledged shares included."""
    out: dict[str, Row] = {}
    for s in sheets:
        seen, out = out, dict(out)      # a workbook may repeat a sheet's shares in another that gathers all: counted once
        cols, have = _shares_in(s.head), held_by(s.head)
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
