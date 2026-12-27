"""The working screen's table: grouped rows, two-line figures, search, sorting and a menu on every row.

It is drawn in the browser and answers with what was chosen, so it can do what the plain table cannot. Everything it
shows is given to it as text; it calculates nothing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from ui.components import _table_tokens

_draw = components.declare_component("samhita_ledger_table", path=str(Path(__file__).resolve().parent))


def ledger_table(columns: list[dict], groups: list[dict], *, key: str, foot: dict | None = None, menu: list[dict] | None = None,
                 search: str = "", empty: str = "Nothing to show.", tall: int = 640, fixed: bool = False, fold: int = 700) -> tuple[str, str] | None:
    """Draw it; returns ``(what was chosen, on which row)`` once for each press, else None.

    ``columns``: ``k`` its key, ``label``, ``sub`` a second line for the heading, ``num`` right-aligned, ``keep`` stays on a phone, ``wrap`` runs over lines,
    ``lead`` is told under the name on a phone by the row's ``when``, ``act`` holds a button's words: pressing it answers with the column's key.
    ``groups``: ``label``, ``cells``, ``rows``. A row: ``id``, ``cells`` {k: [first line, second line]}, ``sort`` {k: number},
    ``tone`` {k: 1 or -1, or 2 for what needs the reader}, ``tip`` {k: text}, ``bar`` {k: 0 to 1} a bar under the figure, ``strong`` for one that stands out, ``kids`` rows that open beneath it. ``menu``: ``id`` and ``label``, or ``label`` alone for a heading. ``fixed``: the order
    means something, so it is not sorted by its columns. Columns without a label leave the heading out. ``fold``: the width under
    which only the columns to ``keep`` are shown.
    """
    light = st.session_state.get("theme") == "light"
    got: Any = _draw(columns=columns, groups=groups, foot=foot, menu=menu or [], search=search, empty=empty, tall=tall, fixed=fixed, fold=fold,
                     tokens=_table_tokens() | {"amber": "#664A00" if light else "#F0C766"}, light=light, key=key, default=None)
    if not got or got.get("n") == st.session_state.get(f"_{key}_n"):
        return None
    st.session_state[f"_{key}_n"] = got["n"]
    return str(got["act"]), str(got["row"])
