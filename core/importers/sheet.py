"""A list of holdings in Excel or CSV: what was held on a day, before the record begins.

Columns, in any order: ASSET NAME, QUANTITY, AVERAGE PRICE (or AMOUNT), and if known SYMBOL, ISIN and DATE.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from core.importers import broker
from core.engine import ZERO
from core.ledger import Aside, EntryError, Row, dec

_COLUMNS = {
    "asset name": "asset", "asset": "asset", "name": "asset", "stock": "asset", "symbol": "symbol", "isin": "isin",
    "quantity": "qty", "qty": "qty", "qty.": "qty", "average price": "price", "avg. pur. price": "price", "avg price": "price",
    "price": "price", "purchase price": "price", "amount": "amount", "amt. invested": "amount", "date": "date",
    "purchase date": "date", "quantity available": "qty", "avg. price": "price", "avg cost": "price", "avg. cost": "price", "average cost": "price",
    "buy average": "price", "scrip name": "asset", "stock name": "asset", "company name": "asset", "stock symbol": "symbol",
}


def _heading(raw: pd.DataFrame) -> tuple[int, dict[str, int], list[int]] | None:
    """Where the heading is, its columns, and those of pledged shares, which are held as well."""
    for top in range(min(40, len(raw))):
        words = [str(c).strip().lower() for c in raw.iloc[top]]
        cols: dict[str, int] = {}
        for i, w in enumerate(words):
            if _COLUMNS.get(w) and _COLUMNS[w] not in cols:
                cols[_COLUMNS[w]] = i
        if {"asset", "symbol"} & set(cols) and "qty" in cols and {"price", "amount"} & set(cols):
            if "side" in broker.guess(words):       # a list of trades read as holdings would invent shares
                raise EntryError("This looks like a list of transactions, not of holdings.")
            return top, cols, [i for i, w in enumerate(words) if w.startswith("quantity pledged")]
    return None


def is_mine(name: str, data: bytes) -> bool:
    try:
        return _heading(next(iter(broker.tables(name, data).values()))) is not None
    except (EntryError, StopIteration):
        return False


def read(name: str, data: bytes, on: date | None) -> tuple[list[Row], list[Aside]]:
    raw = next(iter(broker.tables(name, data).values()), pd.DataFrame())
    found = _heading(raw)
    if found is None:
        raise EntryError("The sheet needs the columns ASSET NAME, QUANTITY and AVERAGE PRICE. DATE, SYMBOL and ISIN are welcome.")
    top, cols, pledged = found
    rows, aside = [], []
    for n in range(top + 1, len(raw)):
        cell = {k: (None if pd.isna(raw.iat[n, i]) or str(raw.iat[n, i]).strip() == "" else raw.iat[n, i]) for k, i in cols.items()}
        if all(v is None for v in cell.values()):
            continue
        asset = " ".join(str(cell.get("asset") or cell.get("symbol") or "").split())
        try:
            qty = dec(cell["qty"]) + sum((dec(raw.iat[n, i]) for i in pledged if not pd.isna(raw.iat[n, i])), ZERO)
            price, amount = dec(cell.get("price")), dec(cell.get("amount"))
            when = pd.to_datetime(cell["date"], dayfirst=True).date() if cell.get("date") is not None else on
        except (EntryError, ValueError):
            aside.append(Aside(n + 1, asset, "The date or a number cannot be read"))
            continue
        if not asset or qty <= 0 or (not price and not amount):
            aside.append(Aside(n + 1, asset or "A row with no name", "It needs a name, a quantity and a price"))
            continue
        if when is None:
            raise EntryError("The sheet has no dates. Choose the date these were held on.")
        rows.append(Row(n + 1, when, "OPENING", asset, qty, price or amount / qty, amount or qty * price,
                        symbol=str(cell.get("symbol") or "").strip(), isin=str(cell.get("isin") or "").strip()))
    return rows, aside
