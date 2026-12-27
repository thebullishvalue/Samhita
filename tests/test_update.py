"""Update: the four steps, what waits in them, and that what was settled stays settled. All names and figures are invented."""

import json
import sys
import time
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import actions as lists                                            # noqa: E402
from core.actions import Action                                              # noqa: E402
from core.ledger import AccessError, Desk, EntryError, Row, create_owner, today   # noqa: E402
from core.schema import migrate                                              # noqa: E402
from core.store import Record                                                # noqa: E402
from test_store_access import Memory                                        # noqa: E402
from views import actions, common, reconcile, update                         # noqa: E402

T = today()
FAR = T - timedelta(days=400)


@pytest.fixture
def desk(monkeypatch):
    empty = pd.DataFrame(columns=["SYMBOL", "NAME", "ISIN"])
    for m in (update, reconcile, sys.modules["views.portfolio"]):
        monkeypatch.setattr(m, "listed", lambda: empty)
    monkeypatch.setattr(actions, "symbol_changes", lambda: [])
    monkeypatch.setattr(common, "symbol_changes", lambda: [])
    monkeypatch.setattr(lists, "look_behind", lambda *a: pytest.fail("the network was asked"))
    lists._FOUND.clear()
    rec = Record(Memory(), migrate)
    rec.open()
    d = Desk(rec, create_owner(rec, "owner@example.com", "a long password"))
    d.add_family("Rao")
    a, b = d.save_portfolio(1, "Asha"), d.save_portfolio(1, "Ravi")
    d.import_rows(a, [Row(1, FAR, "BUY", "Alpha Ltd", D(10), D(100), D(1000), symbol="ALPHA"), Row(2, FAR + timedelta(days=9), "SELL", "Beta Ltd", D(4), D(50), D(200), symbol="BETA"),
                      Row(3, FAR + timedelta(days=20), "SELL", "Beta Ltd", D(6), D(50), D(300), symbol="BETA")], "a.csv", "test")
    d.import_rows(b, [Row(1, FAR, "BUY", "Alpha Ltd", D(2), D(100), D(400), symbol="ALPHA")], "b.csv", "test")
    return d


def tell(desk, *found, asked=None):
    """As though the exchange's lists had been read."""
    days = asked or actions.span(desk, [1, 2])
    lists._FOUND[days] = time.monotonic(), list(found), []
    return days


GAVE = Action("ALPHA", T - timedelta(days=100), "DIVIDEND", D(3), "DIV RS 3", "")
RIGHTS = Action("ALPHA", T - timedelta(days=90), "RIGHTS", D(0), "RIGHTS 1:4", "")
QUOTES = {"ALPHA": (110.0, 109.0)}


def test_what_waits_is_counted_once_it_is_known(desk, monkeypatch):
    monkeypatch.setattr(lists, "unread", lambda *a: 999)            # too much to read without asking
    s = update.state(desk, QUOTES)
    assert s.found is None and s.said["Corporate actions"] == "To be looked up" and s.waits == len(s.lines)
    tell(desk, GAVE, RIGHTS)
    s = update.state(desk, QUOTES)
    assert (len(s.found.new), len(s.found.hand), s.approve) == (2, 2, 4) and s.approve_in([1]) == 2 and s.waits == 4 + len(s.lines)


def test_what_is_left_out_does_not_wait_again_until_it_is_brought_back(desk):
    tell(desk, GAVE, RIGHTS)
    f = actions.waiting(desk)
    desk.set_let_be("action", [(d.portfolio, actions.mark(d)) for d in [f.new[0], *f.hand]])
    f = actions.waiting(desk)
    assert (len(f.new), len(f.hand), len(f.left)) == (1, 0, 3)
    desk.set_let_be("action", [(f.left[0].portfolio, actions.mark(f.left[0]))], False)
    f = actions.waiting(desk)
    assert len(f.new) + len(f.hand) == 2
    desk.apply_actions(f.new, f.actions, f.symbols, "test")
    assert not actions.waiting(desk).new


def test_a_time_dealt_with_is_not_looked_through_again_until_its_past_changes(desk):
    assert actions.span(desk, [1, 2]) == (FAR, T)
    desk.set_looked([1, 2], T)
    assert actions.span(desk, [1, 2]) == (T - timedelta(days=10), T)
    desk.add(1, "DIVIDEND", "Alpha Ltd", FAR + timedelta(days=5), amount=5)
    assert desk.looked()[1] == T                                    # a dividend entered changes nothing that others give
    desk.add(1, "BUY", "Alpha Ltd", FAR + timedelta(days=50), qty=1, price=100)
    assert desk.looked() == {1: FAR + timedelta(days=50), 2: T}
    desk.set_looked([1, 2], T)
    desk.undo_import(2)
    assert desk.looked()[2] == FAR
    desk.set_looked([1], T)
    aid = next(k for k, a in desk.assets().items() if a["name"] == "Beta Ltd")
    desk.set_symbols({aid: ("BETAX", "")})
    assert desk.looked()[1] == FAR + timedelta(days=9)              # under its new symbol there may be more


def test_one_purchase_settles_every_sale_of_the_share(desk):
    line, = [x for x in update.to_settle(desk, QUOTES) if x.group == update.SALES]
    assert line.name == "Beta Ltd" and "10 sold on 2 days" in line.say and line.left == 500
    do = line.do
    assert do["qty"] == 10 and do["by"] == FAR + timedelta(days=9)
    desk.add(do["pid"], "IPO", do["asset"], do["by"], qty=do["qty"], price=40)
    assert not [x for x in update.to_settle(desk, QUOTES) if x.group == update.SALES]


def test_an_amount_said_to_be_right_is_not_asked_about_until_it_changes(desk):
    line, = [x for x in update.to_settle(desk, QUOTES) if x.group == update.ODD]
    assert "₹200" in line.say and "₹400" in line.say
    desk.set_let_be(line.skip[0], [line.skip[1:]])
    assert not desk.odd([1, 2])
    desk.edit(line.do["txn"], day=FAR, qty=2, price=100, amount=500)
    assert len(desk.odd([1, 2])) == 1


def test_a_share_with_no_price_is_told_only_when_prices_can_be_read(desk):
    desk.add(2, "BUY", "Gamma Ltd", FAR, qty=1, price=10)
    blank = [x for x in update.to_settle(desk, {}) if x.group == update.BLANK]
    assert [(x.name, x.press) for x in blank] == [("Gamma Ltd", "Give symbol")]
    assert {x.name for x in update.to_settle(desk, {"OTHER": (1.0, 1.0)}) if x.group == update.BLANK} == {"Alpha Ltd", "Gamma Ltd"}


def said(**held):
    return [Row(i, T, "OPENING", f"{n} Ltd", D(q)) for i, (n, q) in enumerate(held.items(), 1)]


def test_what_the_broker_said_is_kept_and_a_difference_settled_is_gone(desk):
    desk.set_checked(1, T, "h.csv", said(Alpha=10, Gamma=3))
    c = reconcile.checks(desk)[1]
    assert [r[0] for r in c["off"]] == ["Gamma Ltd"] and update.state(desk, QUOTES).said["Check with broker"] == "1 differs"
    why, press, do = reconcile.cause(desk, 1, T, c["off"][0], c["off"])
    assert "not entered" in why and press == "Enter it" and do["qty"] == 3 and do["by"] == T
    desk.add(1, "BUY", "Gamma Ltd", FAR, qty=3, price=10)
    assert not reconcile.checks(desk)[1]["off"] and update.state(desk, QUOTES).said["Check with broker"] == "1 of 2 matched"
    desk.set_checked(2, T, "h2.csv", said(Alpha=2))
    assert update.state(desk, QUOTES).said["Check with broker"] == f"Matched on {T:%d %b %Y}"


@pytest.mark.parametrize("there, words", [(20, "bonus or a split"), (11, "Bought, or given"), (7, "Sold, or moved")])
def test_a_difference_has_its_likely_cause(desk, there, words):
    desk.set_checked(1, T, "h.csv", said(Alpha=there))
    c = reconcile.checks(desk)[1]
    assert words in reconcile.cause(desk, 1, T, c["off"][0], c["off"])[0]


def test_a_trade_of_the_last_days_may_only_not_have_settled(desk):
    desk.add(1, "BUY", "Alpha Ltd", T - timedelta(days=1), qty=5, price=100)
    desk.set_checked(1, T, "h.csv", said(Alpha=10))
    c = reconcile.checks(desk)[1]
    assert "a day or two later" in reconcile.cause(desk, 1, T, c["off"][0], c["off"])[0]


def test_a_statement_finds_its_portfolio_and_is_not_guessed_when_two_fit(desk):
    places = desk.portfolios()
    assert reconcile.whose(desk, places, said(Alpha=2), T) == 2
    assert reconcile.whose(desk, places, said(Omega=2, Sigma=1), T) is None
    desk.add(1, "SELL", "Alpha Ltd", T, qty=8, price=100)
    assert reconcile.whose(desk, places, said(Alpha=2), T) is None


def test_a_reader_and_a_locked_portfolio_change_nothing(desk):
    code = desk.add_user("reader@example.com", "user", [{"family_id": 1, "read": True, "write": False, "import": False}])
    assert code
    uid = desk.record.con.execute("SELECT id FROM user WHERE email='reader@example.com'").fetchone()[0]
    reader = Desk(desk.record, uid)
    for work in (lambda: reader.set_looked([1], T), lambda: reader.set_let_be("action", [(1, "x")]), lambda: reader.set_checked(1, T, "h", said(Alpha=1))):
        with pytest.raises(AccessError):
            work()
    assert update.to_settle(reader, QUOTES) == [] and update.rail_number(reader, QUOTES) == 0
    desk.lock_portfolio(1, True)
    with pytest.raises(EntryError):
        desk.set_checked(1, T, "h", said(Alpha=1))
    assert update.to_settle(desk, QUOTES) and all(x.place == "Ravi" for x in update.to_settle(desk, QUOTES))


def test_a_portfolio_deleted_takes_what_was_kept_of_it(desk):
    desk.set_looked([1], T)
    desk.set_checked(1, T, "h", said(Alpha=1))
    desk.set_let_be("action", [(1, json.dumps([1, T.isoformat(), "DIVIDEND", ""]))])
    desk.delete_portfolio(1)
    assert all(desk.record.con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] == 0 for t in ("looked", "checked", "let_be"))


def test_what_was_found_is_remembered_but_not_when_a_day_could_not_be_read(monkeypatch):
    lists._FOUND.clear()
    n = []
    monkeypatch.setattr(lists, "between", lambda *a: n.append(1) or ([], [date(2026, 1, 5)] if len(n) == 1 else []))
    lists._MISSED.clear()
    for _ in range(3):
        assert lists.look(date(2026, 1, 1), date(2026, 1, 9))[1]
    assert len(n) == 1 and lists.known(date(2026, 1, 1), date(2026, 1, 9)) is None      # told again, not asked again at every click
    lists.again()
    for _ in range(3):
        assert not lists.look(date(2026, 1, 1), date(2026, 1, 9))[1]
    assert len(n) == 2


def test_an_exchange_that_does_not_answer_is_soon_given_up(monkeypatch):
    asked = []
    monkeypatch.setattr(lists, "_READ", {})
    monkeypatch.setattr(lists, "_list_of", lambda d, http=None: asked.append(d))
    assert len(lists.between(date(2026, 1, 1), date(2026, 6, 30))[1]) > 100 and len(asked) == 3


def test_a_bonus_too_small_for_a_whole_share_asks_nothing_and_all_that_asks_can_be_entered(desk):
    tell(desk, Action("ALPHA", T - timedelta(days=80), "BONUS", D(1) / 20, "BONUS 1:20", "1:20"))
    f = actions.waiting(desk)
    assert not f.new and not f.hand and update.state(desk, QUOTES).said["Corporate actions"] == "None waits"
    assert set(actions.BY_HAND) <= set(actions._ENTER)


def test_many_short_sales_are_counted_alike_everywhere(desk):
    from views import overview
    words = overview.needs(desk, ("family", 1), [])[0][0]
    assert "was sold without a matching purchase" in words and len([x for x in update.to_settle(desk, QUOTES) if x.group == update.SALES]) == 1


def test_a_line_that_stands_twice_is_asked_about_until_it_is_said_to_be_right(desk):
    pid = next(p["id"] for p in desk.portfolios())
    for amount in (500, 500, 501):
        desk.add(pid, "BUY", "Twin Ltd", date(2025, 5, 5), qty=5, amount=amount)
    line, = [x for x in update.to_settle(desk, QUOTES) if x.group == update.AGAIN]
    assert "is here twice" in line.say and line.do["kind"] == "delete"
    desk.set_let_be(line.skip[0], [line.skip[1:]])
    assert not [x for x in update.to_settle(desk, QUOTES) if x.group == update.AGAIN]
    desk.add(pid, "BUY", "Twin Ltd", date(2025, 5, 5), qty=5, amount=500)              # a third is a new question
    line, = [x for x in update.to_settle(desk, QUOTES) if x.group == update.AGAIN]
    assert "3 times" in line.say
    desk.delete([line.do["txn"]])
    assert not [x for x in update.to_settle(desk, QUOTES) if x.group == update.AGAIN]
