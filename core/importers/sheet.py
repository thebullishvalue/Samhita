"""A list of holdings in Excel or CSV: what was held on a day, before the record begins.

Columns, in any order: ASSET NAME, QUANTITY, AVERAGE PRICE (or AMOUNT), and if known SYMBOL, ISIN and DATE.
"""

from __future__ import annotations

import io
from datetime import date

import pandas as pd

from core.ledger import Aside, EntryError, Row, dec

_COLUMNS = {
    "asset name": "asset", "asset": "asset", "name": "asset", "stock": "asset", "symbol": "symbol", "isin": "isin",
    "quantity": "qty", "qty": "qty", "qty.": "qty", "average price": "price", "avg. pur. price": "price", "avg price": "price",
    "price": "price", "purchase price": "price", "amount": "amount", "amt. invested": "amount", "date": "date",
    "purchase date": "date",
}


def read(name: str, data: bytes, on: date | None) -> tuple[list[Row], list[Aside]]:
    try:
        raw = (pd.read_excel if name.lower().endswith(".xlsx") else pd.read_csv)(io.BytesIO(data), header=None, dtype=object)
    except Exception as e:              # noqa: BLE001 — whatever the file is, it is not a sheet
        raise EntryError("The file could not be opened as a sheet.") from e
    for top in range(min(20, len(raw))):
        cols = {}
        if any("type" in str(c).lower() for c in raw.iloc[top]):        # a list of trades read as holdings would invent shares
            raise EntryError("This looks like a list of transactions, not of holdings. Samhita reads MProfit's transaction "
                             "export; brokers' own files come in a later release.")
        for i, c in enumerate(raw.iloc[top]):
            key = _COLUMNS.get(str(c).strip().lower())
            if key and key not in cols:
                cols[key] = i
        if {"asset", "qty"} <= set(cols) and {"price", "amount"} & set(cols):
            break
    else:
        raise EntryError("The sheet needs the columns ASSET NAME, QUANTITY and AVERAGE PRICE. DATE, SYMBOL and ISIN are welcome.")
    rows, aside = [], []
    for n in range(top + 1, len(raw)):
        cell = {k: (None if pd.isna(raw.iat[n, i]) else raw.iat[n, i]) for k, i in cols.items()}
        if all(v is None for v in cell.values()):
            continue
        asset = " ".join(str(cell["asset"] or cell.get("symbol") or "").split())
        try:
            qty = dec(cell["qty"])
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
