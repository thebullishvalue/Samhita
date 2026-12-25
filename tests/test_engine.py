"""The engine's arithmetic and its handling of bad input, without the network.

Run from the repository root: ``pytest -q``. Each test names a defect the app once had.
"""

import datetime as dt
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import samhita as app  # noqa: E402

app.log.enabled = False
TODAY = app._today_ist()
EARLIER = TODAY - dt.timedelta(days=1)


@pytest.fixture(autouse=True)
def _cold_cache():
    app.st.cache_data.clear()
    app._BHAV_MEMO.clear()


def book(*rows):
    return pd.DataFrame(rows, columns=["ASSET NAME", "SYMBOL", "QUANTITY", "AVERAGE PRICE"])


def sources(monkeypatch, quotes, nse=None):
    monkeypatch.setattr(app, "_TIERS", (("TIER 1", "a · b", lambda pending: quotes),))
    monkeypatch.setattr(app, "_nse_bhavcopy", lambda: nse or ({}, None))
    monkeypatch.setattr(app, "_bse_bhavcopy", lambda: ({}, None))


# ── quotes ──────────────────────────────────────────────────────────────────
def test_cached_quotes_hold_no_class_of_this_script(monkeypatch):
    sources(monkeypatch, {"AAA": app.Quote(10.0, 9.0, "yahoo:quote", TODAY, True)})
    raw, _ = app._resolve_quotes_cached(("AAA",))
    assert type(raw["AAA"]) is tuple
    assert b"Quote" not in pickle.dumps(raw)


def test_a_price_from_an_earlier_session_adds_nothing_to_today(monkeypatch):
    sources(monkeypatch, {"AAA": app.Quote(110.0, 100.0, "yahoo:quote", TODAY),
                          "BBB": app.Quote(110.0, 100.0, "yahoo:quote", EARLIER)})
    df, m = app.calculate_metrics(book(("a", "AAA", 1, 90), ("b", "BBB", 1, 90)))
    assert df["TODAY %"].tolist() == [pytest.approx(10), 0]
    assert m["Today Change"] == pytest.approx(10)
    assert [n["title"] for n in app._quote_notices(df)] == ["Priced from an earlier session"]


def test_a_holiday_shows_the_last_sessions_move_from_any_source(monkeypatch):
    last, before = 110.0, 100.0
    for source in ("yahoo:quote", "yahoo:history"):
        app.st.cache_data.clear()
        app._BHAV_MEMO.clear()
        sources(monkeypatch, {"AAA": app.Quote(last, before, source, EARLIER)},
                nse=({"AAA": (last, before)}, EARLIER))
        df, m = app.calculate_metrics(book(("a", "AAA", 1, 90)))
        assert df["TODAY %"].iloc[0] == pytest.approx(10), source
        assert not m["Live"]


def test_previous_close_is_repaired_from_the_session_before(monkeypatch):
    sources(monkeypatch, {"AAA": app.Quote(110.0, 80.0, "yahoo:history", TODAY)},
            nse=({"AAA": (100.0, 95.0)}, EARLIER))
    assert app.resolve_quotes(("AAA",))[0]["AAA"].prev_close == 100.0


def test_sme_and_trade_to_trade_series_are_found():
    bhav = pd.DataFrame({"TckrSymb": ["EEPL", "TRU", "ONGC", "ONGC"], "SctySrs": ["SM", "BE", "BE", "EQ"],
                         "ClsPric": [1, 2, 9, 3], "PrvsClsgPric": [1, 2, 9, 3]})
    found = app._bhav_lookup(bhav, eq_only=True)
    assert found[app._nse_base("EEPL-SM")][0] == 1
    assert found["TRU"][0] == 2
    assert found["ONGC"][0] == 3                    # EQ wins where a share has both
    assert app._nse_base("BAJAJ-AUTO") == "BAJAJ-AUTO"


# ── the input file ──────────────────────────────────────────────────────────
def test_total_rows_and_text_quantities(monkeypatch):
    sources(monkeypatch, {})
    df, skipped = app.clean_holdings(book(("a", " aaa ", "1,000", 90), ("TOTAL", None, 1000, None)))
    assert df["SYMBOL"].tolist() == ["AAA"]
    assert df["QUANTITY"].tolist() == [1000]
    assert skipped == ["TOTAL"]
    priced, _ = app.calculate_metrics(df)
    assert {n["title"] for n in app._quote_notices(priced, skipped)} >= {"Rows left out", "Unpriced holdings"}


@pytest.mark.parametrize("value, text", [
    (1.999, "₹2.00"), (99999.996, "₹1,00,000.00"), (6797258.49, "₹67,97,258.49"),
    (-10756.71, "\u2212₹10,756.71"), (-0.001, "₹0.00")])
def test_rupees(value, text):
    assert app.format_currency(value) == text


# ── history ─────────────────────────────────────────────────────────────────
def days(n):
    return pd.bdate_range("2026-01-01", periods=n)


@pytest.mark.parametrize("symbols", [["AAA"], ["AAA", "BBB"]])
def test_history_covers_one_holding_today_and_a_missing_first_bar(monkeypatch, symbols):
    idx = pd.date_range(TODAY - dt.timedelta(days=20), TODAY)
    asked = []

    def download(tickers, end, **_):
        asked.append(end)
        names = [tickers] if isinstance(tickers, str) else tickers
        close = pd.DataFrame({("Close", t): np.arange(100.0, 121.0) for t in names}, index=idx)
        if names != [app.BENCHMARK_TICKER]:
            close.loc[idx[-8], close.columns[0]] = np.nan      # the window's own first session
        return close

    monkeypatch.setattr(app.yf, "download", download)
    prices, bench = app.fetch_analysis_data(symbols, TODAY - dt.timedelta(days=7))
    assert list(prices.columns) == symbols
    assert prices.index[0].date() == TODAY - dt.timedelta(days=7)
    assert prices.notna().all().all()
    assert len(prices) == len(bench) == 8
    assert all(e > TODAY.isoformat() for e in asked)      # yfinance leaves the end day out


def test_bad_prints_go_and_real_moves_stay():
    p = pd.DataFrame({"BAD": [100, 101, 10.1, 10.4, 103, 104.0], "FELL": [100, 101, 15, 14, 15, 16.0],
                      "SPLITLIKE": [35, 34, 12, 12.5, 13, 13.0]}, index=days(6))
    out, repaired = app._drop_bad_prints(p)
    assert out["BAD"].isna().tolist() == [False, False, True, True, False, False]
    assert len(repaired) == 1
    assert out[["FELL", "SPLITLIKE"]].equals(p[["FELL", "SPLITLIKE"]])
    assert {m.split()[0] for m in app._large_moves(out.ffill())} == {"FELL", "SPLITLIKE"}


# ── metrics ─────────────────────────────────────────────────────────────────
def test_a_week_states_its_benchmark_and_dashes_the_rest():
    idx = days(4)
    m = app.compute_metrics(pd.Series([.01, -.02, .01, -.01], idx), pd.Series([.01, .01, -.01, 0.], idx))
    assert m["benchmark_return"] == pytest.approx((1.01 * 1.01 * .99 - 1) * 100)
    for key in ("beta", "alpha", "up_capture", "down_capture", "r_squared", "info_ratio"):
        assert np.isnan(m[key]), key
    assert app._stat(m["beta"], ".2f") == "—"


def test_no_invented_ratios_without_a_loss():
    m = app.compute_metrics(pd.Series([.01, .02, .005, .01, .02], days(5)))
    assert all(np.isnan(m[k]) for k in ("sortino", "calmar", "profit_factor"))


def test_regression_metrics_against_numpy():
    rng = np.random.default_rng(7)
    b = pd.Series(rng.normal(0, .01, 300), days(300))
    p = 1.3 * b + pd.Series(rng.normal(0, .004, 300), days(300))
    m = app.compute_metrics(p, b)
    assert m["beta"] == pytest.approx(np.polyfit(b, p, 1)[0])
    assert m["r_squared"] == pytest.approx(np.corrcoef(p, b)[0, 1] ** 2)
    curve = np.r_[1, np.cumprod(1 + p)]
    assert m["max_drawdown"] == pytest.approx((curve / np.maximum.accumulate(curve) - 1).min() * 100)


def test_capture_does_not_drift_with_the_window():
    rng = np.random.default_rng(3)
    b = pd.Series(rng.normal(.0004, .01, 2500), days(2500))
    m = app.compute_metrics(0.75 * b, b)
    assert m["up_capture"] == pytest.approx(75, abs=1)
    assert m["down_capture"] == pytest.approx(75, abs=1)
