"""What the NSE itself recorded on a past day: every share's high, low and close, as traded, unadjusted for later splits."""

from __future__ import annotations

import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import requests

_BASE = "https://nsearchives.nseindia.com/content/"
_AGENT = {"User-Agent": "Mozilla/5.0"}
#: The file's present shape begins here; the older one ended on 5 July 2024.
_NEW_FROM = date(2024, 7, 8)
_NEW = {"TckrSymb": "SYMBOL", "ISIN": "ISIN", "SctySrs": "SERIES", "FinInstrmNm": "NAME", "HghPric": "HIGH", "LwPric": "LOW",
        "ClsPric": "CLOSE", "PrvsClsgPric": "PREV", "TradDt": "ON"}
_OLD = {"SYMBOL": "SYMBOL", "ISIN": "ISIN", "SERIES": "SERIES", "HIGH": "HIGH", "LOW": "LOW", "CLOSE": "CLOSE", "PREVCLOSE": "PREV",
        "TIMESTAMP": "ON"}
#: Ordinary trading first, so that a share quoted in two series reads as it is usually traded.
_SERIES = ["EQ", "BE", "BZ", "SM", "ST"]


def day(d: date, http=requests) -> pd.DataFrame | None:
    """The day's file; an empty frame when there was no session, None when the exchange did not answer."""
    if d > date.today():
        return pd.DataFrame()
    new = d >= _NEW_FROM
    url = _BASE + (f"cm/BhavCopy_NSE_CM_0_0_0_{d:%Y%m%d}_F_0000.csv.zip" if new else
                   f"historical/EQUITIES/{d:%Y}/{d:%b}/cm{d:%d%b%Y}bhav.csv.zip".replace(f"{d:%b}", f"{d:%b}".upper()))
    for _ in range(2):
        try:
            r = http.get(url, timeout=20, headers=_AGENT)
            if r.status_code == 404:
                return pd.DataFrame()
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                df = pd.read_csv(z.open(z.namelist()[0]), dtype=str)
        except (requests.RequestException, zipfile.BadZipFile, ValueError):
            continue
        cols = _NEW if new else _OLD
        df = df.rename(columns=lambda c: c.strip())
        if not set(cols) <= set(df.columns):
            return None
        df = df[list(cols)].rename(columns=cols).apply(lambda s: s.str.strip())
        if pd.to_datetime(df["ON"].iloc[0], dayfirst=not new).date() != d:      # the archive once answered with another day's file
            return pd.DataFrame()
        if "NAME" not in df:
            df["NAME"] = ""
        df = df[df["SERIES"].isin(_SERIES)]
        for c in ("HIGH", "LOW", "CLOSE", "PREV"):
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return (df.sort_values("SERIES", key=lambda s: s.map(_SERIES.index)).drop_duplicates("SYMBOL").drop(columns=["SERIES", "ON"])
                .fillna({"NAME": "", "ISIN": ""}).reset_index(drop=True))
    return None


def days(wanted: list[date], http=requests) -> dict[date, pd.DataFrame]:
    """Several days at once; those that could not be read are left out."""
    with ThreadPoolExecutor(6) as pool:
        got = zip(wanted, pool.map(lambda d: day(d, http), wanted))
    return {d: f for d, f in got if f is not None and len(f)}


def last_session(d: date, http=requests) -> tuple[date | None, pd.DataFrame]:
    """The latest session on or before ``d``."""
    for back in range(8):
        f = day(d - timedelta(days=back), http)
        if f is None:
            break
        if len(f):
            return d - timedelta(days=back), f
    return None, pd.DataFrame()
