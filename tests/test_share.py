"""One share's page: what is left of each purchase, what it brought in all, and the days marked on its price. All names are invented."""

import sys
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import samhita                                                              # noqa: E402
from core import engine                                                     # noqa: E402
from core.ledger import Desk, EntryError, Row, create_owner, today                      # noqa: E402
from core.schema import migrate                                             # noqa: E402
from core.store import Record                                               # noqa: E402
from test_store_access import Memory                                        # noqa: E402
from views import portfolio as page                                         # noqa: E402

AT = ("family", 1)


@pytest.fixture
def desk(monkeypatch):
    monkeypatch.setattr(page, "listed", lambda: pd.DataFrame())
    rec = Record(Memory(), migrate)
    rec.open()
    d = Desk(rec, create_owner(rec, "owner@example.com", "a long password"))
    d.add_family("Rao")
    a, b = d.save_portfolio(1, "Asha"), d.save_portfolio(1, "Ravi")
    far, near = date(2024, 5, 10), today() - timedelta(days=30)
    d.import_rows(a, [Row(1, far, "BUY", "Alpha Ltd", D(10), D(100), D(1000)), Row(2, near, "BUY", "Alpha Ltd", D(5), D(200), D(1000)),
                      Row(3, near + timedelta(days=5), "SELL", "Alpha Ltd", D(4), D(250), D(1000)), Row(4, near + timedelta(days=6), "DIVIDEND", "Alpha Ltd", amount=D(30))], "a.csv", "test")
    d.import_rows(b, [Row(1, far, "BUY", "Alpha Ltd", D(2), D(100), D(200)), Row(2, near, "SELL", "Alpha Ltd", D(2), D(150), D(300)),
                      Row(3, near, "BUY", "Beta Ltd", D(1), D(50), D(50))], "b.csv", "test")
    return d


def alpha(desk):
    return next(k for k, a in desk.assets().items() if a["name"] == "Alpha Ltd")


def test_what_is_left_of_each_purchase_adds_up_to_the_holding(desk):
    aid = alpha(desk)
    h, = [x for x in desk.holdings(AT, {}) if x.asset == aid]
    group, = page.lots(desk, AT, aid, D(210))
    assert [r["cells"]["qty"] for r in group["rows"]] == ["6", "5"] and group["cells"]["qty"] == "11" and h.qty == 11
    assert group["cells"]["cost"] == page.money(h.cost) and group["cells"]["value"] == "2,310.00"
    assert [r["cells"]["term"][0] for r in group["rows"]] == ["Long term", "Short term"]
    assert group["label"] == ""             # Ravi has none left: one portfolio needs no heading


def test_a_share_kept_for_trading_has_no_term(desk):
    aid = alpha(desk)
    desk.save_portfolio(1, "Asha", pid=1, trading=True)
    assert {r["cells"]["term"][0] for g in page.lots(desk, AT, aid, None) for r in g["rows"]} == {"Business income"}


def test_the_term_turns_on_the_day_after_a_full_year():
    assert page.term("EQUITY", date(2025, 3, 3), date(2026, 3, 3)) == ("Short term", "long from 04 Mar 2026")
    assert page.term("EQUITY", date(2025, 3, 3), date(2026, 3, 4)) == ("Long term", "since 04 Mar 2026")
    assert page.term("DEBT", date(2024, 1, 1), date(2030, 1, 1)) == ("Short term", "however long held")


def test_what_each_share_brought_adds_up_to_the_whole(desk):
    held = {h.asset: h for h in desk.holdings(AT, {})}
    each = {a: desk.returns(AT, held[a].value if a in held else D(0), asset=a) for a in desk.assets()}
    whole = desk.returns(AT, sum(h.value for h in held.values()))
    for k in ("gain", "realised", "income"):
        assert sum(r[k] for r in each.values()) == whole[k]
    a = alpha(desk)
    assert each[a]["gain"] == held[a].gain + each[a]["realised"] + each[a]["income"] == 600 + 100 + 30
    assert held[a].xirr == each[a]["xirr"]  # the list and the page say one thing, Ravi's sale counted in both


def test_a_day_is_one_bar_as_tall_as_its_amount_and_one_with_no_market_stands_at_the_next():
    closes = pd.Series([10.0, 11.0, 12.0], index=pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-05"]))
    done = [(date(2026, 1, 2), True, D(1), D(100)), (date(2026, 1, 2), True, D(3), D(200)), (date(2026, 1, 3), True, D(1), D(9)),
            (date(2025, 1, 1), True, D(1), D(1)), (date(2026, 1, 1), False, D(1), D(1))]
    x, y, words, _ = samhita._trades(closes, done, True)
    assert x == [closes.index[1], closes.index[2]] and y == [700.0, 9.0] and words[0] == "4 at ₹175.00<br>₹700 in all"
    assert samhita._trades(closes, done, False)[1] == [1.0]


def test_in_a_long_window_no_bar_covers_the_next_and_nothing_is_lost():
    closes = pd.Series(1.0, index=pd.bdate_range("2021-01-01", periods=1250))
    done = [(d.date(), True, D(1), D(10)) for d in closes.index[::4]]
    x, y, words, width = samhita._trades(closes, done, True)
    assert sum(y) == len(done) * 10 and " to " in words[0]
    assert min((b - a).total_seconds() * 1000 for a, b in zip(x, x[1:])) > width


def test_a_price_is_asked_for_only_where_the_market_gives_none_or_tax_needs_one(desk, monkeypatch):
    seen = {}
    monkeypatch.setattr(page, "kinds", lambda d: {k: "Single companies" for k in d.assets()})
    monkeypatch.setattr(page, "ledger_table", lambda columns, groups, **k: seen.update({r["id"]: r["can"] for g in groups for r in g["rows"]}))
    desk.import_rows(1, [Row(1, date(2017, 5, 5), "BUY", "Old Ltd", D(1), D(10), D(10))], "c.csv", "test")
    ids = {a["name"]: k for k, a in desk.assets().items()}
    held = desk.holdings(AT, {f"name:{n}": (100.0, 99.0) for n in ("Alpha Ltd", "Old Ltd")})
    page.table(desk, held, AT)
    assert {n: "price" in seen[str(k)] for n, k in ids.items()} == {"Alpha Ltd": False, "Beta Ltd": True, "Old Ltd": True}
    asked = []
    monkeypatch.setattr(page, "_ask", lambda **what: asked.append(what.get("for_tax")))
    page._act(desk, "price", str(ids["Old Ltd"]), held)
    page._act(desk, "price", str(ids["Beta Ltd"]), held)
    assert asked == [True, False]


def test_each_portfolio_says_how_much_is_of_the_long_term(desk):
    assert page.lots(desk, AT, alpha(desk), None)[0]["cells"]["term"] == ["6 long term", "5 short term"]


def test_what_is_sold_out_says_what_it_brought_and_makes_no_gain_of_what_was_never_bought(desk):
    from core import performance as pf
    desk.import_rows(1, [Row(1, date(2025, 1, 6), "BUY", "Gone Ltd", D(10), D(10), D(100)), Row(2, date(2025, 6, 6), "SELL", "Gone Ltd", D(10), D(13), D(130)),
                         Row(3, date(2025, 7, 7), "DIVIDEND", "Gone Ltd", D(0), D(0), D(5)), Row(4, date(2025, 8, 8), "SELL", "Never <b>", D(2), D(50), D(100))], "g.csv", "test")
    held = desk.holdings(AT, {})
    gone = {x.name: x for x in page.sold_out(desk, AT, held)}
    a, b = gone["Gone Ltd"], gone["Never <b>"]
    assert (a.cost, a.proceeds, a.gain, a.last, a.how) == (100, 130, 30, date(2025, 6, 6), "SELL")
    assert (b.cost, b.proceeds, b.gain, b.unmatched) == (0, 0, 0, 100) and "Alpha Ltd" not in gone
    line = pf.together([p for p in pf.pieces(desk, AT, date(2000, 1, 1), date(2030, 1, 1), [], held) if p.asset in {x.asset for x in gone.values()}], date(2000, 1, 1), date(2030, 1, 1))
    assert line.realised == sum(x.gain for x in gone.values())       # one figure, here and in Performance


def test_the_day_a_share_went_is_the_day_it_was_sold_and_a_write_off_is_called_one(desk, monkeypatch):
    desk.import_rows(1, [Row(1, date(2025, 1, 6), "BUY", "Paid Ltd", D(10), D(10), D(100)), Row(2, date(2025, 2, 6), "SELL", "Paid Ltd", D(10), D(12), D(120)),
                         Row(3, date(2025, 9, 1), "CAPITAL_RETURN", "Paid Ltd", D(0), D(0), D(5)),
                         Row(4, date(2025, 1, 6), "BUY", "Lost Ltd", D(10), D(10), D(100)), Row(5, date(2025, 3, 6), "WRITE_OFF", "Lost Ltd", D(10), D(0), D(0))], "w.csv", "test")
    gone = page.sold_out(desk, AT, desk.holdings(AT, {}))
    assert {x.name: (x.last, x.how) for x in gone} == {"Paid Ltd": (date(2025, 2, 6), "SELL"), "Lost Ltd": (date(2025, 3, 6), "WRITE_OFF")}
    seen = []
    monkeypatch.setattr(page, "ledger_table", lambda columns, groups, **k: seen.extend(groups[0]["rows"]))
    page.gone_table(desk, gone, AT)
    assert [r["cells"]["date"][1] for r in seen] == ["Written off", ""]


def test_pressing_the_open_list_again_keeps_it_and_with_nothing_held_what_was_sold_is_shown(monkeypatch):
    s = {"held_or_sold": "Sold out"}
    monkeypatch.setattr(page.st, "session_state", s)
    assert page.shown_now([1], [1]) == "Sold out"
    s["held_or_sold"] = None
    assert page.shown_now([1], [1]) == "Sold out"
    assert page.shown_now([], [1]) == "Sold out" and page.shown_now([1], []) == "Held"


def test_an_event_on_a_share_not_held_that_day_is_asked_about(desk):
    held, before = today(), date(2020, 1, 1)
    for kind in ("BONUS", "SPLIT", "DIVIDEND", "DISTRIBUTION", "REINVEST", "RIGHTS", "INSTALMENT", "CAPITAL_RETURN"):
        assert desk.doubt(1, kind, "alpha ltd", "1", held) == ""
        assert "was not held on 01 Jan 2020 in Asha" in desk.doubt(1, kind, "Alpha Ltd", "1", before)
        assert "New Ltd was not held" in desk.doubt(1, kind, "New Ltd", "", held)
    desk.import_rows(1, [Row(1, date(2025, 1, 6), "BUY", "Gone Ltd", D(10), D(10), D(100)), Row(2, date(2025, 6, 6), "SELL", "Gone Ltd", D(10), D(13), D(130))], "g.csv", "test")
    assert [bool(desk.doubt(1, "DIVIDEND", "Gone Ltd", "", date(2025, 6, d))) for d in (5, 6, 7)] == [False, False, True]     # sold on the ex-date, it is theirs
    assert desk.doubt(1, "BUYBACK", "Alpha Ltd", "11", held) == "" and "given back" in desk.doubt(1, "BUYBACK", "Alpha Ltd", "12", held)
    assert not any(desk.doubt(1, k, "New Ltd", "5", held) for k in ("IPO", "OPENING"))
    with pytest.raises(EntryError, match="None were held"):
        desk.add(1, "WRITE_OFF", "New Ltd", held, qty="1")


def test_a_change_that_leaves_a_sale_with_no_purchase_is_told_of_before_it_is_made(desk):
    R, d = Row, lambda m, n: date(2025, m, n)
    desk.import_rows(1, [R(1, d(1, 6), "BUY", "Tie Ltd", D(10), D(10), D(100)), R(2, d(3, 6), "BUY", "Tie Ltd", D(5), D(10), D(50)), R(3, d(6, 6), "SELL", "Tie Ltd", D(12), D(13), D(156)),
                         R(4, d(6, 7), "SELL", "Bare Ltd", D(3), D(5), D(15)), R(5, d(6, 9), "SELL", "Bare Ltd", D(3), D(5), D(15)), R(6, d(6, 8), "BUY", "Bare Ltd", D(1), D(5), D(5))], "t.csv", "test")
    aid = next(k for k, a in desk.assets().items() if a["name"] == "Tie Ltd")
    first, second, sale = [t for t in desk.txns(1) if t.asset == aid]
    from dataclasses import replace as put
    assert desk.stranded([sale.id]) == "" and desk.stranded([first.id, sale.id]) == ""
    assert desk.stranded([first.id]).startswith("7 of the Tie Ltd sold on 06 Jun 2025 would have no purchase")
    assert desk.stranded([first.id], [(1, put(first, qty=D(8)))]) == "" and desk.stranded([first.id], [(1, put(first, qty=D(6)))]).startswith("1 of")
    assert desk.stranded([first.id], [(1, put(first, date=d(7, 1)))]).startswith("7 of")
    assert desk.takes(1, d(4, 1), [("SELL", "tie ltd", "3")]) == "" and desk.takes(1, d(4, 1), [("SELL", "Tie Ltd", "4")]).startswith("1 of")
    assert desk.takes(1, d(4, 1), [("SELL", "Tie Ltd", "2"), ("SELL", "Tie Ltd", "2"), ("BUY", "Tie Ltd", "1")]) == ""
    assert desk.takes(1, d(4, 1), [("MERGER", "Tie Ltd", "")]).startswith("12 of")
    assert desk.takes(1, d(4, 1), [("SPLIT", "Tie Ltd", "")], D(2)) == "" and desk.takes(1, d(4, 1), [("SPLIT", "Tie Ltd", "")], D("0.5")).startswith("4.5 of")
    assert desk.takes(1, d(4, 1), [("SELL", "New Ltd", "4")]) == ""
    bare = [t for t in desk.txns(1) if desk.assets()[t.asset]["name"] == "Bare Ltd"]
    assert desk.stranded([bare[0].id]) == ""        # it had none before
    desk.import_rows(1, [R(1, d(5, 1), "BUY", "Bulk Ltd", D(1100), D(1), D(1100))], "b.csv", "test")
    desk.import_rows(1, [R(1, d(5, 9), "SELL", "Bulk Ltd", D(1100), D(2), D(2200))], "s.csv", "test")
    bought, sold = sorted(r["id"] for r in desk.imports() if r["file"] in ("b.csv", "s.csv") and r["portfolio_id"] == 1)
    assert desk.stranded(desk.brought("import", bought)).startswith("1,100 of the Bulk") and desk.stranded(desk.brought("import", sold)) == ""
    assert desk.brought("task", 99) == []
    assert len(desk.txns(1)) == 12 and desk.stranded([first.id])        # and nothing was changed by asking


def test_a_bonus_left_on_nothing_is_told_of_and_so_is_an_event_moved_to_a_day_of_none(desk):
    d = lambda m, n: date(2025, m, n)                                            # noqa: E731
    desk.import_rows(1, [Row(1, d(1, 6), "BUY", "Tie Ltd", D(10), D(10), D(100)), Row(2, d(3, 6), "BONUS", "Tie Ltd", D(10)), Row(3, d(4, 6), "BUY", "Tie Ltd", D(1), D(9), D(9)),
                         Row(4, d(5, 6), "DIVIDEND", "Tie Ltd", amount=D(5))], "t.csv", "test")
    buy, bonus, late, paid = [t for t in desk.txns(1) if desk.assets()[t.asset]["name"] == "Tie Ltd"]
    assert desk.stranded([buy.id]) == "The Tie Ltd bonus of 06 Mar 2025 would stand as shares that cost nothing."
    assert desk.stranded([late.id]) == desk.stranded([paid.id]) == desk.stranded([bonus.id]) == desk.stranded([buy.id, bonus.id]) == ""
    assert "was not held on 01 Jan 2025" in desk.doubt(1, "BONUS", "Tie Ltd", "10", d(1, 1), bonus.id)
    assert desk.doubt(1, "BONUS", "Tie Ltd", "10", d(3, 7), bonus.id) == "" and "not held" in desk.doubt(1, "DIVIDEND", "Tie Ltd", "", d(1, 2), paid.id)
    desk.delete([buy.id])
    assert "not held" in desk.doubt(1, "BONUS", "Tie Ltd", "10", d(3, 8), bonus.id)             # what it brought itself does not speak for it


def test_shares_moved_on_a_day_they_were_traded_go_after_its_trades(desk):
    day, held = date(2025, 3, 3), lambda p, a: desk.book(p).held(a)
    desk.add(1, "BUY", "Tie Ltd", day, qty=10, amount=100)
    desk.add(1, "TRANSFER_OUT", "Tie Ltd", day, qty=10, to=2)
    desk.add(1, "BUY", "Old Ltd", date(2025, 1, 1), qty=10, amount=100)
    desk.add(1, "BUY", "Old Ltd", date(2025, 2, 1), qty=10, amount=300)
    desk.add(1, "SELL", "Old Ltd", day, qty=10, amount=500)
    desk.add(1, "TRANSFER_OUT", "Old Ltd", day, qty=10, to=2)
    ids = {a["name"]: k for k, a in desk.assets().items()}
    assert held(1, ids["Tie Ltd"])[0] == 0 and held(2, ids["Tie Ltd"]) == (10, 100)         # it stood in both
    assert [m.gain for m in desk.book(1).matches if m.asset == ids["Old Ltd"]] == [400] and held(1, ids["Old Ltd"])[0] == 0 and held(2, ids["Old Ltd"]) == (10, 300)
    assert not desk.book(1).shorts
    buy = next(t for t in desk.txns(1) if t.asset == ids["Tie Ltd"])
    assert desk.stranded([buy.id]) == "10 of the Tie Ltd moved out on 03 Mar 2025 would have no purchase behind them."
    desk.delete([buy.id])
    left, = desk.unmatched(("portfolio", 1))
    assert (left["kind"], left["proceeds"]) == ("TRANSFER_OUT", 0)
    assert sum(a for _, a in engine.flows(desk.txns(1), desk.book(1), ids["Tie Ltd"])) == 0         # nor is what never came counted as money taken out


def test_an_event_counts_what_was_held_as_its_day_began(desk):
    day = date(2025, 3, 3)
    desk.add(1, "BUY", "New Ltd", day, qty=10, amount=100)
    for kind in ("MERGER", "DEMERGER"):
        with pytest.raises(EntryError, match="bought on that day itself"):
            desk.add(1, kind, "New Ltd", day, other="Other Ltd", other_qty=5, kept=60)
    assert "would change nothing" in desk.doubt(1, "SPLIT", "New Ltd", "", day) and desk.doubt(1, "BONUS", "New Ltd", "1", day) == ""
    desk.add(1, "BUY", "Gone Ltd", date(2025, 1, 1), qty=10, amount=100)
    desk.add(1, "SELL", "Gone Ltd", day, qty=4, amount=100)
    desk.add(1, "DEMERGER", "Gone Ltd", day, other="Child Ltd", other_qty=10, kept=60)
    child = next(k for k, a in desk.assets().items() if a["name"] == "Child Ltd")
    assert desk.book(1).held(child) == (10, 40)
