"""Which NSE symbol a share's name means.

A file from MProfit gives names only. A name is matched when it means one listed share and no other: a company by its
name on the exchange's list, an ETF by its fund house and index, and failing both, by an identical name at Yahoo.
Nothing is guessed: a wrong symbol is a wrong price, so what is left over is chosen by hand.
"""

from __future__ import annotations

import io
import re

import pandas as pd
import requests

_BASE = "https://nsearchives.nseindia.com/content/equities/"
_AGENT = {"User-Agent": "Mozilla/5.0"}
_SAME = {"serv": "services", "corp": "corporation", "co": "company"}
_PLAIN = {"limited", "ltd", "the", "company", "of", "and", "growth", "plan", "fund", "etf"}
_INDEX_PLAIN = _PLAIN | {"index", "total", "return", "tri", "india", "s", "p", "domestic", "price", "bees"}
#: The issuer's part of an ETF's ISIN, by the fund house's name as it begins the ETF's.
_HOUSES = {
    "icici prudential": ("INF109", "INF346"), "nippon india": ("INF204", "INF732"), "motilal oswal": ("INF247",),
    "mirae asset": ("INF769",), "kotak": ("INF174",), "edelweiss": ("INF754",), "tata": ("INF277",), "groww": ("INF666",),
    "sbi": ("INF200",), "hdfc": ("INF179",), "uti": ("INF789",), "axis": ("INF846",), "dsp": ("INF740",),
    "aditya birla sun life": ("INF209",),
}


def _words(name: str) -> list[str]:
    name = re.sub(r"\([^)]*\)", " ", str(name).lower().replace("&", " and "))
    return [_SAME.get(w, w) for w in re.sub(r"[^a-z0-9]+", " ", name).split()]


def key(name: str) -> str:
    return " ".join(w for w in _words(name) if w not in _PLAIN)


def _index_key(name: str) -> str:
    """An index by the words that tell it from others. *Nifty* and *BSE* count only when a bare number follows."""
    words = [w for w in _words(name) if w not in _INDEX_PLAIN]
    bare = [w for w in words if w not in ("nifty", "bse")]
    return "".join(words if all(w.isdigit() for w in bare) else bare)


def fetch(http=requests) -> pd.DataFrame:
    """SYMBOL, NAME, ISIN, INDEX (for ETFs) of what the NSE lists. Empty when the exchange does not answer."""
    out = []
    for file, cols in (("EQUITY_L.csv", ["SYMBOL", "NAME OF COMPANY", "ISIN NUMBER", None]),
                       ("eq_etfseclist.csv", ["Symbol", "Underlying Asset", "ISINNumber", "Underlying Asset"])):
        try:
            r = http.get(_BASE + file, timeout=20, headers=_AGENT)
            r.raise_for_status()
            df = pd.read_csv(io.BytesIO(r.content), encoding="cp1252", dtype=str)
            df.columns = [c.strip() for c in df.columns]
            out.append(pd.DataFrame({n: df[c].str.strip() if c else "" for n, c in zip(("SYMBOL", "NAME", "ISIN", "INDEX"), cols)}))
        except Exception:               # noqa: BLE001 — without the list a symbol is chosen by hand
            continue
    return pd.concat(out, ignore_index=True).fillna("") if out else pd.DataFrame(columns=["SYMBOL", "NAME", "ISIN", "INDEX"])


def match(names: list[str], listed: pd.DataFrame) -> dict[str, tuple[str, str]]:
    """Name → (symbol, ISIN), for those that are certain."""
    companies: dict[str, set] = {}
    funds: dict[tuple[str, str], set] = {}
    for symbol, name, isin, index in listed.itertuples(index=False):
        companies.setdefault(key(name), set()).add((symbol, isin))
        if index:
            funds.setdefault((isin[:6], _index_key(index)), set()).add((symbol, isin))
    out = {}
    for name in names:
        got = companies.get(key(name), set())
        low = " ".join(_words(name))
        house = next((h for h in _HOUSES if low.startswith(h + " ")), None)
        if len(got) != 1 and house and "etf" in low.split() + ["etf"] * ("nifty" in low or "bse" in low):
            theme = _index_key(low[len(house):])
            got = set().union(*(funds.get((code, theme), set()) for code in _HOUSES[house]))
        if len(got) == 1:
            out[name] = next(iter(got))
    return out


def ask_yahoo(name: str, http=requests) -> str:
    """The NSE symbol of the one listing whose name is the same, or nothing."""
    try:
        r = http.get("https://query1.finance.yahoo.com/v1/finance/search", timeout=10, headers=_AGENT,
                     params={"q": name, "quotesCount": 8, "newsCount": 0})
        r.raise_for_status()
        quotes = r.json().get("quotes", [])
    except Exception:                   # noqa: BLE001
        return ""
    got = {q["symbol"] for q in quotes if q.get("symbol", "").endswith(".NS")
           and key(name) in (key(q.get("longname") or ""), key(q.get("shortname") or ""))}
    return next(iter(got))[:-3] if len(got) == 1 else ""
