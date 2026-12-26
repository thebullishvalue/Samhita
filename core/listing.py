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

_BASE = "https://nsearchives.nseindia.com/"
_AGENT = {"User-Agent": "Mozilla/5.0"}
_SAME = {"serv": "services", "corp": "corporation", "co": "company"}
_PLAIN = {"limited", "ltd", "the", "company", "of", "and", "growth", "plan", "fund", "etf"}
_INDEX_PLAIN = _PLAIN | {"index", "total", "return", "tri", "india", "s", "p", "domestic", "price", "bees"}
#: The issuer's part of an ETF's ISIN, by the fund house's name as it begins the ETF's.
_HOUSES = {
    "icici prudential": ("INF109", "INF346"), "nippon india": ("INF204", "INF732", "INF457"), "motilal oswal": ("INF247",),
    "mirae asset": ("INF769",), "kotak": ("INF174",), "edelweiss": ("INF754",), "tata": ("INF277",), "groww": ("INF666",),
    "sbi": ("INF200",), "hdfc": ("INF179",), "uti": ("INF789",), "axis": ("INF846",), "dsp": ("INF740",),
    "aditya birla sun life": ("INF209",),
}


def _words(name: str) -> list[str]:
    name = re.sub(r"\([^)]*\)", " ", str(name).lower().replace("&", " and "))
    return [_SAME.get(w, w) for w in re.sub(r"[^a-z0-9]+", " ", name).split()]


def key(name: str) -> str:
    """A company by the words that tell it from others. Initials are one word however they are written: T.V. Today, TV Today."""
    words = " ".join(w for w in _words(name) if w not in _PLAIN)
    return re.sub(r"\b\w(?: \w\b)+", lambda m: m[0].replace(" ", ""), words)


def _index_key(name: str) -> str:
    """An index by the words that tell it from others. *Nifty* and *BSE* count only when a bare number follows."""
    words = [w for w in _words(name) if w not in _INDEX_PLAIN]
    bare = [w for w in words if w not in ("nifty", "bse")]
    return "".join(words if all(w.isdigit() for w in bare) else bare)


def fetch(http=requests) -> pd.DataFrame:
    """SYMBOL, NAME, ISIN, INDEX (for ETFs) of what the NSE lists. Empty when the exchange does not answer."""
    out = []
    for file, cols in (("content/equities/EQUITY_L.csv", ["SYMBOL", "NAME OF COMPANY", "ISIN NUMBER", None]),
                       ("content/equities/eq_etfseclist.csv", ["Symbol", "Underlying Asset", "ISINNumber", "Underlying Asset"]),
                       ("emerge/corporates/content/SME_EQUITY_L.csv", ["SYMBOL", "NAME_OF_COMPANY", "ISIN_NUMBER", None])):
        try:
            r = http.get(_BASE + file, timeout=20, headers=_AGENT)
            r.raise_for_status()
            df = pd.read_csv(io.BytesIO(r.content), encoding="cp1252", dtype=str)
            df.columns = [c.strip() for c in df.columns]
            out.append(pd.DataFrame({n: df[c].str.strip() if c else "" for n, c in zip(("SYMBOL", "NAME", "ISIN", "INDEX"), cols)}))
        except Exception:               # noqa: BLE001 — without the list a symbol is chosen by hand
            continue
    return pd.concat(out, ignore_index=True).fillna("").drop_duplicates("SYMBOL") if out else pd.DataFrame(columns=["SYMBOL", "NAME", "ISIN", "INDEX"])


def match(names: list[str], listed: pd.DataFrame) -> dict[str, tuple[str, str]]:
    """Name → (symbol, ISIN), for those that are certain."""
    companies: dict[str, set] = {}
    funds: dict[tuple[str, str], set] = {}
    for symbol, name, isin, index in listed.itertuples(index=False):
        companies.setdefault(key(name), set()).add((symbol, isin))
        if index:
            funds.setdefault((isin[:6], _index_key(index)), set()).add((symbol, isin))
    symbols = {s.lower(): (s, i) for s, i in zip(listed["SYMBOL"], listed["ISIN"])}
    out = {}
    for name in names:
        got = companies.get(key(name), set())
        alone = re.fullmatch(r"(\w{3,})\s+(limited|ltd\.?)", name.strip().lower())
        if not got and alone and alone[1] in symbols:               # a company known by its symbol: ONGC Limited
            it = symbols[alone[1]]
            if not any(alone[1] == n.split(" ")[0].lower() and s != it[0] for s, n in zip(listed["SYMBOL"], listed["NAME"])):
                got = {it}
        low = " ".join(_words(name))
        house = next((h for h in _HOUSES if low.startswith(h + " ")), None)
        if len(got) != 1 and house and "etf" in low.split() + ["etf"] * ("nifty" in low or "bse" in low):
            theme = _index_key(low[len(house):])
            got = set().union(*(funds.get((code, theme), set()) for code in _HOUSES[house]))
        if len(got) == 1:
            out[name] = next(iter(got))
    return out


def title(symbol: str, listed: pd.DataFrame, spare: str = "") -> str:
    """A listed share's full name, for the record. An ETF is listed by its index, so its fund house is put before it."""
    row = listed[listed["SYMBOL"] == symbol]
    if row.empty:                       # no longer listed: by the name a past day's file gave it
        return re.sub(r"\s+(Limited|Ltd\.?)$", "", spare, flags=re.I).title() or symbol
    name, isin, index = row.iloc[0][["NAME", "ISIN", "INDEX"]]
    if not index:
        return re.sub(r"\s+(Limited|Ltd\.?)$", "", name, flags=re.I)
    house = next((h.title().replace("Icici", "ICICI").replace("Sbi", "SBI").replace("Hdfc", "HDFC").replace("Uti", "UTI").replace("Dsp", "DSP")
                  for h, codes in _HOUSES.items() if isin[:6] in codes), "")
    index = re.sub(r"\(?\b(Total Return( Index)?|TRI|Index)\b\)?", "", index, flags=re.I)
    index = re.sub(r"\b(domestic|physical)?\s*price of\s+(physical )?", "", index, flags=re.I)
    index = " ".join(re.sub(r"[-\s]+$", "", index).split())
    parts = [] if not house or index.lower().startswith(house.lower()) else [house]
    return " ".join([*parts, index] + ([] if "etf" in index.lower() else ["ETF"]))


def _fits(name: str, symbol: str, full: str, isin: str) -> int:
    """How well a broker's shortened name fits a listed one: 0 is not at all."""
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", re.sub(r"\bfv\d*\b", " ", name.lower())).split() if w not in _PLAIN - {"etf"}]
    if not words:
        return 0
    if isin.startswith("INF"):
        return next((1 for h, codes in _HOUSES.items() if words[0].startswith(h.split()[0]) and isin[:6] in codes), 0)
    theirs = _words(full)
    if not theirs or not (words[0] == theirs[0] or len(words[0]) > 3 and theirs[0].startswith(words[0])
                          or len(words[0]) > 2 and symbol.lower().startswith(words[0])):
        return 0
    return 1 + sum(any(len(w) > 1 and (t.startswith(w) or len(t) > 3 and w.startswith(t)) for t in theirs[1:]) for w in words[1:])


def by_price(trades: dict[str, list[tuple]], days: dict, listed: pd.DataFrame) -> dict[str, list[str]]:
    """Name → the symbols it can be, best first; one alone is certain.

    ``trades``: name → (day, lowest and highest price paid). A share is a candidate when, on every one of those days, it traded
    at those prices on the exchange and its name fits. Two shares seldom pass both.
    """
    names = dict(zip(listed["SYMBOL"], listed["NAME"]))
    out = {}
    for name, seen in trades.items():
        can: dict[str, tuple[str, str]] | None = None
        for d, low, high in seen:
            f = days.get(d)
            if f is None:
                continue
            f = f[(f["LOW"] <= float(low) + .0051) & (f["HIGH"] >= float(high) - .0051)]
            here = {s: (n, i) for s, n, i in zip(f["SYMBOL"], f["NAME"], f["ISIN"])}
            can = here if can is None else {s: v for s, v in can.items() if s in here}
        fit = {s: _fits(name, s, names.get(s) or n, i) for s, (n, i) in (can or {}).items()}
        top = max(fit.values(), default=0)
        out[name] = sorted(s for s, v in fit.items() if v and v == top)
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
