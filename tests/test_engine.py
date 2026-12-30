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


def test_after_the_session_the_price_is_the_official_close(monkeypatch):
    """A quote service states the last trade; the exchange's file states the close."""
    monkeypatch.setattr(app, "_nse_open", lambda: False)
    for source in ("yahoo:quote", "yahoo:history"):
        app.st.cache_data.clear()
        app._BHAV_MEMO.clear()
        sources(monkeypatch, {"AAA": app.Quote(111.0, 100.0, source, EARLIER)}, nse=({"AAA": (110.0, 100.0)}, EARLIER))
        q = app.resolve_quotes(("AAA",))[0]["AAA"]
        assert (q.last, q.prev_close, q.asof, q.source) == (110.0, 100.0, EARLIER, "nse:bhavcopy")


def test_a_quote_newer_than_the_exchanges_file_stands_and_a_live_one_asks_for_no_file(monkeypatch):
    monkeypatch.setattr(app, "_nse_open", lambda: False)
    sources(monkeypatch, {"AAA": app.Quote(111.0, 100.0, "yahoo:quote", TODAY)}, nse=({"AAA": (100.0, 95.0)}, EARLIER))
    q = app.resolve_quotes(("AAA",))[0]["AAA"]
    assert (q.last, q.prev_close) == (111.0, 100.0)
    app.st.cache_data.clear()
    monkeypatch.setattr(app, "_nse_open", lambda: True)
    sources(monkeypatch, {"AAA": app.Quote(111.0, 100.0, "yahoo:quote", TODAY, True)})
    monkeypatch.setattr(app, "_nse_bhavcopy", lambda: pytest.fail("no file is needed while it trades"))
    assert app.resolve_quotes(("AAA",))[0]["AAA"].last == 111.0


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

    monkeypatch.setattr(app, "_before_open", lambda: False)      # before the open today is left out, rightly: this failed at night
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


# ── what the pages say ──────────────────────────────────────────────────────
def test_nothing_under_a_year_is_annualised():
    rng = np.random.default_rng(5)
    for n, a_year in ((60, False), (260, True)):
        b = pd.Series(rng.normal(0, .01, n), days(n))
        m = app.compute_metrics(1.1 * b, b)
        assert m["annualised"] is a_year
        assert all(pd.isna(m[k]) != a_year for k in ("cagr", "calmar", "info_ratio", "treynor"))
        assert pd.notna(m["alpha"])


def test_alpha_of_the_index_itself_is_zero_at_any_length():
    rng = np.random.default_rng(6)
    for n in (30, 260):
        b = pd.Series(rng.normal(0, .01, n), days(n))
        assert app.compute_metrics(b, b)["alpha"] == pytest.approx(0, abs=1e-9)


def test_a_week_has_no_sharpe():
    m = app.compute_metrics(pd.Series([.01, -.02, .01, .01], days(4)))
    assert np.isnan(m["sharpe"]) and np.isnan(m["sortino"])


def test_attribution_sums_to_the_return_when_a_holding_joins_late():
    rng = np.random.default_rng(1)
    value = pd.DataFrame(100 * np.cumprod(1 + rng.normal(0, .02, (120, 3)), axis=0), days(120), list("ABC"))
    value.loc[value.index[:50], "C"] = np.nan
    prev = value.shift(1)
    both = value.notna() & prev.notna()
    returns = (value.where(both).sum(axis=1) / prev.where(both).sum(axis=1) - 1).iloc[1:]
    linked, _ = app.attribute_returns(value, returns)
    assert linked.sum() == pytest.approx(((1 + returns).prod() - 1) * 100)


def test_every_window_is_cut_from_one_download(monkeypatch):
    idx = pd.bdate_range(end=TODAY, periods=300)
    calls = []

    def download(tickers, **_):
        calls.append(tickers)
        names = [tickers] if isinstance(tickers, str) else tickers
        return pd.DataFrame({("Close", t): np.arange(100.0, 400.0) for t in names}, index=idx)

    monkeypatch.setattr(app.yf, "download", download)
    monkeypatch.setattr(app, "_epoch", lambda: "closed:1")
    for back in (7, 90, 300):
        prices, bench = app.fetch_analysis_data(["AAA"], TODAY - dt.timedelta(days=back))
        assert prices.index[0].date() <= TODAY - dt.timedelta(days=back)
        assert prices.index.equals(bench.index)
    assert len(calls) == 2                                 # the index and the holdings, once


def test_an_outage_leaves_an_empty_history(monkeypatch):
    monkeypatch.setattr(app.yf, "download", lambda **_: pd.DataFrame())
    prices, bench = app.fetch_analysis_data(["AAA"], TODAY)
    assert prices.empty and bench.empty


def test_market_data_falls_due_on_the_clock(monkeypatch):
    clock = {"now": dt.datetime(2026, 12, 24, 10, 1, tzinfo=app.IST)}
    monkeypatch.setattr(app, "_now_ist", lambda: clock["now"])
    first = app._epoch()
    clock["now"] += dt.timedelta(minutes=3)
    assert app._epoch() == first
    clock["now"] += dt.timedelta(minutes=2)
    assert app._epoch() != first and app._epoch().startswith("open")
    clock["now"] = dt.datetime(2026, 12, 24, 15, 31, tzinfo=app.IST)
    assert app._epoch().startswith("closed")


def test_today_in_words():
    df = pd.DataFrame({"SYMBOL": ["AAA", "BBB", "CCC", "AAA"], "TODAY CHANGE": [-60.0, 40.0, 0.0, -60.0]})
    text = app.today_read(df)
    assert text.startswith("1 holding rose, 1 fell and 1 did not move.")
    assert "<strong>AAA</strong> cost the most, \u2212₹120." in text      # two rows, one holding
    assert "<strong>BBB</strong> added the most, +₹40." in text
    assert app.today_read(df.assign(**{"TODAY CHANGE": 0.0})) == "No holding has moved in this session."


def test_a_window_in_words():
    m = {"total_return": -4.0, "benchmark_return": 1.5, "max_drawdown": -9.0}
    text = app.window_read(m, pd.Series({"AAA": -5.0, "BBB": 1.0}), "1Y")
    assert "5.50 points behind" in text and "AAA" in text and "BBB" in text
    assert "NIFTY" not in app.window_read(m | {"benchmark_return": np.nan}, pd.Series(dtype=float), "1W")
    assert "since 24 Dec 2025" in app.window_read(m, pd.Series(dtype=float), "SINCE 24 DEC 2025")


def test_the_export_reads_back_as_a_portfolio(monkeypatch):
    sources(monkeypatch, {"AAA": app.Quote(110.0, 100.0, "yahoo:quote", TODAY)})
    df, _ = app.calculate_metrics(book(("a", "AAA", 3, 90.5)))
    back = pd.read_excel(app.BytesIO(app.to_excel(df)))
    kept, skipped = app.clean_holdings(back)
    assert not skipped and kept["QUANTITY"].tolist() == [3] and kept["AVERAGE PRICE"].tolist() == [90.5]
    assert back["GAIN"].tolist() == [pytest.approx(58.5)]


def test_a_visit_restores_what_was_chosen_and_ignores_the_rest(monkeypatch):
    from types import SimpleNamespace
    state = {}
    query = SimpleNamespace(to_dict=lambda: {"window": "3m", "from": "1999-01-01", "theme": "<script>"})
    cookie = {app.VIEW_COOKIE: "theme%3Dslate%26window%3D5Y%26symbol%3DM%2526M"}
    monkeypatch.setattr(app, "st", SimpleNamespace(session_state=state, query_params=query,
                                                   context=SimpleNamespace(cookies=cookie)))
    app._restore_from_url()
    assert state["tf_selected"] == "3M"                     # the address wins over the cookie
    assert state["position"] == "M&M"
    assert "anchor_date" not in state and app._THEME_CHOICE not in state
    assert app._view_state("dashboard")[0] == {}
    assert app._view_state("position")[0] == {"window": "3M", "symbol": "M&M"}
    assert app._view_state("analytics")[1] == {"window": "3M", "symbol": "M&M"}


@pytest.mark.parametrize("clock, day, last, before", [((9, 5), EARLIER, 100.0, None), ((9, 20), TODAY, 104.0, 100.0)])
def test_a_price_tried_out_before_the_market_opens_is_not_a_session(monkeypatch, clock, day, last, before):
    """From 9:00 to 9:15 the exchange tries out its opening prices, and Yahoo passes some on as today's."""
    from yfinance.data import YfData
    now = dt.datetime(TODAY.year, TODAY.month, TODAY.day, *clock, tzinfo=app.IST)
    monkeypatch.setattr(app, "_now_ist", lambda: now)
    monkeypatch.setattr(app, "_today_ist", lambda: TODAY)
    def row(name, day, price):
        return {"symbol": f"{name}.NS", "regularMarketPrice": price, "regularMarketPreviousClose": 100.0, "marketState": "PRE",
                "regularMarketTime": dt.datetime(day.year, day.month, day.day, 9, 4, tzinfo=app.IST).timestamp()}
    monkeypatch.setattr(YfData, "get_raw_json", lambda *a, **k: {"quoteResponse": {"result": [row("AAA", TODAY, 104.0), row("BBB", EARLIER, 50.0)]}})
    q = app._tier1_yahoo_quote(["AAA", "BBB"])["AAA"]
    assert (q.last, q.asof) == (last, day)
    assert q.prev_close == before if before else q.prev_close != q.prev_close
    bars = pd.DataFrame({("Close", "AAA.NS"): [99.0, 100.0, 104.0]}, index=pd.to_datetime([TODAY - dt.timedelta(days=2), EARLIER, TODAY]))
    monkeypatch.setattr(app.yf, "download", lambda **k: bars)
    q = app._tier2_yahoo_history(["AAA"])["AAA"]
    assert (q.last, q.asof) == (last, day)
