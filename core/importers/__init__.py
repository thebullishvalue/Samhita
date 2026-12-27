"""Readers of files. Each turns one kind of file into the same rows, and says of every line it did not take, why."""

from __future__ import annotations

from datetime import date

from core.importers import broker, mprofit, sheet
from core.ledger import Aside, EntryError, Row


def trades(name: str, data: bytes) -> list[broker.Sheet]:
    """The file's sheets when it is a broker's list of trades, or one in words of its own; nothing for a record or a list of holdings."""
    if mprofit.is_mine(data):
        return []
    try:
        sheets = broker.open_sheet(name, data)
        found = [s for s in sheets if s.kind or _trades_in(s)]
        if found or sheet.is_mine(name, data):
            return found
        return sheets or broker.open_sheet(name, data, loose=True)
    except EntryError:
        return []


def _trades_in(s: broker.Sheet) -> bool:
    cols = broker.guess(s.head)
    if {"side", "trade"} & set(cols):
        return True
    return "date" in cols and broker.has_minus(s, cols["qty"])     # a minus is a sale


def read(name: str, data: bytes, on: date | None = None) -> tuple[str, list[Row], list[Aside]]:
    """(what kind of file it is, its rows, the lines left aside). ``on``: the date for a list of holdings without dates."""
    if mprofit.is_mine(data):
        return "MProfit transactions", *mprofit.read(data)
    if name.lower().endswith((".xlsx", ".csv", ".xls", ".txt", ".html", ".htm")):
        return "Opening balances", *sheet.read(name, data, on)
    raise EntryError("This is not a file Samhita can read. It takes MProfit's transaction export (CSV) and a list of "
                     "holdings (Excel or CSV).")
