"""MProfit's transaction export: one portfolio's *View all transactions*, saved as CSV.

It names neither the portfolio nor a share's ISIN. *Amount* already includes charges; *price* does not. The newest line
comes first. Shares and ETFs are taken; other kinds of asset are left aside, to be read from the same file when Samhita
holds them.
"""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from datetime import datetime

from core.ledger import Aside, EntryError, Row, dec

_HEAD = ["date", "trans. type", "asset type", "asset", "qty", "price", "amount"]
_KINDS = {
    "buy": "BUY", "sell": "SELL", "dividend payout": "DIVIDEND", "bonus": "BONUS", "demerger": "DEMERGER",
    "demerger (new)": "DEMERGER_IN", "opening balance": "OPENING", "ipo": "IPO", "rights": "RIGHTS", "buy back": "BUYBACK",
    "buyback": "BUYBACK", "split": "SPLIT",      # its quantity is all that is held after it, its amount what they cost
}


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def is_mine(data: bytes) -> bool:
    if data[:2] == b"PK":               # an Excel file
        return False
    first = _text(data.split(b"\n", 1)[0]).strip()
    cells = [c.strip().lower() for c in next(csv.reader([first]), [])][:7]
    return cells[:1] != [] and [cells[0].split("(")[0].strip(), *cells[1:]] == _HEAD


def portfolio_name(file: str) -> str:
    """The portfolio's name, as MProfit puts it in the file's name; empty when it is not there."""
    m = re.match(r"(?:.*[_-])?MProfit_Transaction_Export_(.*?)(?:_?-?_?\d{1,4}[-_]\d{1,2}[-_]\d{1,4}.*)?\.csv$", file, re.I)
    return " ".join(re.sub(r"[_]+", " ", m.group(1)).split()).strip(" -") if m else ""


def read(data: bytes) -> tuple[list[Row], list[Aside]]:
    rows: list[Row] = []
    aside: list[Aside] = []
    lines = list(csv.reader(io.StringIO(_text(data))))
    for n, cells in enumerate(lines[1:], 2):
        if not any(c.strip() for c in cells):
            continue
        cells = [c.strip() for c in cells] + [""] * 10
        day, kind, cls, name = cells[:4]
        what = f"{day} · {kind} · {name}"
        if cls.lower() not in ("stocks & etfs", "stocks", "etfs", "traded bonds"):
            aside.append(Aside(n, what, f"{cls or 'No asset type'}: not held in Samhita yet"))
            continue
        if kind.lower() not in _KINDS:
            aside.append(Aside(n, what, f"“{kind}” is not a kind Samhita knows. Enter it by hand"))
            continue
        try:
            when = datetime.strptime(day, "%d/%m/%Y").date()
            row = Row(n, when, _KINDS[kind.lower()], " ".join(name.split()), dec(cells[4]), dec(cells[5]), dec(cells[6]),
                      note=cells[9] or cells[7])
        except (ValueError, EntryError):
            aside.append(Aside(n, what, "The date or a number cannot be read"))
            continue
        if not row.asset or (row.kind != "DIVIDEND" and row.kind != "DEMERGER" and row.qty <= 0) or row.amount < 0:
            aside.append(Aside(n, what, "It has no name or no quantity"))
            continue
        if row.kind == "DIVIDEND":
            row.qty = row.price = dec(0)
        rows.append(row)
    rows.reverse()                      # oldest first, as they happened
    return _pair(rows, aside), sorted(aside, key=lambda a: a.line)


def _pair(rows: list[Row], aside: list[Aside]) -> list[Row]:
    """Join each demerged share to the one it came from. The export does not say; the day does, when there was one only."""
    days: dict = defaultdict(lambda: ([], []))
    for r in rows:
        if r.kind in ("DEMERGER", "DEMERGER_IN"):
            days[r.date][r.kind == "DEMERGER_IN"].append(r)
    gone = set()
    for old, new in days.values():
        if len(old) == len(new) == 1:
            old[0].link, new[0].link = new[0].asset, old[0].asset
            continue
        for r in old + new:
            gone.add(id(r))
            aside.append(Aside(r.line, f"{r.date:%d/%m/%Y} · Demerger · {r.asset}",
                               "Which share this came from is not in the file. Enter the demerger by hand"))
    return [r for r in rows if id(r) not in gone]
