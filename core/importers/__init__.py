"""Readers of files. Each turns one kind of file into the same rows, and says of every line it did not take, why."""

from __future__ import annotations

from datetime import date

from core.importers import broker, mprofit, sheet
from core.ledger import Aside, EntryError, Row


def trades(name: str, data: bytes) -> list[broker.Sheet]:
    """The file's sheets when it is a broker's list of trades, else nothing."""
    if mprofit.is_mine(data):
        return []
    try:
        sheets = broker.open_sheet(name, data)
    except EntryError:
        return []
    return [s for s in sheets if s.kind or {"side", "trade"} & set(broker.guess(s.head))]


def read(name: str, data: bytes, on: date | None = None) -> tuple[str, list[Row], list[Aside]]:
    """(what kind of file it is, its rows, the lines left aside). ``on``: the date for a list of holdings without dates."""
    if mprofit.is_mine(data):
        return "MProfit transactions", *mprofit.read(data)
    if name.lower().endswith((".xlsx", ".csv")):
        return "Opening balances", *sheet.read(name, data, on)
    raise EntryError("This is not a file Samhita can read. It takes MProfit's transaction export (CSV) and a list of "
                     "holdings (Excel or CSV).")
