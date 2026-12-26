"""The indices a portfolio is set beside, and their past closes. They are price indices: the dividends of their shares are not in them."""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date

#: Yahoo's symbol → the index's name. Each has a history of its own length.
NAMES = {
    "^NSEI": "Nifty 50", "^BSESN": "Sensex", "^CNX100": "Nifty 100", "^CNX200": "Nifty 200", "^CRSLDX": "Nifty 500", "BSE-500.BO": "BSE 500",
    "^NSEMDCP50": "Nifty Midcap 50", "NIFTYMIDCAP150.NS": "Nifty Midcap 150", "NIFTYSMLCAP250.NS": "Nifty Smallcap 250",
    "^NSEBANK": "Nifty Bank", "^CNXIT": "Nifty IT", "GOLDBEES.NS": "Gold, by its ETF",
}
FIRST = "^NSEI"
_SHUT = 12                              # days without a close before the history is taken to have ended


@dataclass(frozen=True)
class Index:
    days: list[date]
    close: list[float]

    def at(self, day: date) -> float | None:
        """The last close on or before the day; none before the history begins, or long after it ends."""
        i = bisect_right(self.days, day) - 1
        return self.close[i] if i >= 0 and (day - self.days[i]).days <= _SHUT else None


def tidy(rows: list[tuple[date, float]]) -> Index:
    """Without the closes that stand far off both their neighbours, which are errors of the source."""
    rows = [(d, c) for d, c in rows if c == c and c > 0]
    good = [r for i, r in enumerate(rows) if not (0 < i < len(rows) - 1 and _off(r[1], rows[i - 1][1]) and _off(r[1], rows[i + 1][1])
                                                  and not _off(rows[i - 1][1], rows[i + 1][1]))]
    return Index([d for d, _ in good], [c for _, c in good])


def _off(a: float, b: float) -> bool:
    return not 0.75 < a / b < 1.33


def history(symbol: str) -> Index | None:
    """Every close there is; None when the source did not answer."""
    import yfinance as yf
    try:
        got = yf.Ticker(symbol).history(period="max", auto_adjust=False)["Close"].dropna()
    except Exception:                   # noqa: BLE001 — the source fails in many ways, and each means the same here
        return None
    return tidy([(i.date(), float(c)) for i, c in got.items()]) if len(got) > 1 else None
