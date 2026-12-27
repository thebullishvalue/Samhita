"""The record: who may see and change it, that a file read twice adds nothing, and that an import can be undone exactly.
Every name and figure here is invented."""

import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import importers, listing  # noqa: E402
from core.access import AccessError, Guard  # noqa: E402
from core.ledger import Desk, EntryError, create_owner, join  # noqa: E402
from core.schema import migrate  # noqa: E402
from core.store import Record  # noqa: E402
from test_store_access import Memory  # noqa: E402

HEAD = "Date,Trans. Type,Asset Type,Asset,Qty,Price,Amount,Bank Narration,Bank Cheque / Ref #,Folio / Ref #\r\n"
FILE = (HEAD + """12/11/2025,DeMerger,Stocks & ETFs,Alpha,100,95.32,9532.00,,,
12/11/2025,DeMerger (New),Stocks & ETFs,Alpha New,100,4.68,468.00,,,
01/10/2025,Sell,Stocks & ETFs,Beta,8,200.00,"1,596.00",,,
01/09/2025,Buy,NCD/Debentures,9.00% GAMMA 01/01/2030,1,1000.00,1000.00,,,INE000000000
01/08/2025,Dividend Payout,Stocks & ETFs,Alpha,0,0.00,250.00,,,
01/07/2025,Buy,Stocks & ETFs,Beta,5,100.00,501.25,,,
01/07/2025,Buy,Stocks & ETFs,Beta,5,100.00,501.25,,,
01/07/2024,Buy,Stocks & ETFs,Alpha,100,100.00,"10,000.00",,,
""").encode()


@pytest.fixture
def rec():
    r = Record(Memory(), migrate)
    r.open()
    return r


@pytest.fixture
def owner(rec):
    return Desk(rec, create_owner(rec, "owner@example.com", "a long password"))


@pytest.fixture
def two(owner):
    """Two families with a portfolio each."""
    one, other = owner.add_family("One"), owner.add_family("Other")
    return one, owner.save_portfolio(one, "P1", entity="E1", broker="B1"), other, owner.save_portfolio(other, "P2")


def member(rec, owner, grid, email="user@example.com"):
    code = owner.add_user(email, "user", grid)
    return Desk(rec, join(rec, Guard(), email, code, "another password"))


def tables(rec, *names):
    return {n: [tuple(r) for r in rec.con.execute(f"SELECT * FROM {n}")] for n in names}


def buy(desk, pid, asset="Alpha", qty=10, price=100, day=date(2024, 1, 1), side="BUY"):
    desk.add_note(pid, day, [{"side": side, "asset": asset, "qty": qty, "price": price}])


# ── rights ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_new_user_sees_nothing(rec, owner, two):
    buy(owner, two[1])
    u = member(rec, owner, [])
    assert (u.families(), u.portfolios(), u.assets(), u.brokers(), u.imports()) == ([], [], {}, [], [])


def test_a_user_reaches_only_what_was_ticked(rec, owner, two):
    one, p1, other, p2 = two
    buy(owner, p1, "Alpha")
    buy(owner, p2, "Secret")
    u = member(rec, owner, [{"family_id": one, "can_read": 1}])
    assert [f["name"] for f in u.families()] == ["One"] and [p["name"] for p in u.portfolios()] == ["P1"]
    assert [a["name"] for a in u.assets().values()] == ["Alpha"]
    secret = next(k for k, a in owner.assets().items() if a["name"] == "Secret")
    for reach in (lambda: u.txns(p2), lambda: u.book(p2), lambda: u.register(("portfolio", p2)), lambda: u.plan(p2, []),
                  lambda: u.holdings(("portfolio", p2), {}), u.users, u.audit, u.versions, u.copy, lambda: u.restore("0")):
        with pytest.raises(AccessError):
            reach()
    assert u.members(("family", other)) == [] and u.groups(other) == [] and u.entities(other) == [] and u.prices(secret) == []
    t1, t2 = owner.txns(p1)[0].id, owner.txns(p2)[0].id
    for change in (lambda: buy(u, p1), lambda: buy(u, p2), lambda: u.delete([t1]), lambda: u.delete([t2]),
                   lambda: u.edit(t2, day=date(2024, 1, 1), qty=1, price=1, amount=1), lambda: u.add_family("X"),
                   lambda: u.save_portfolio(one, "X"), lambda: u.set_price(secret, date(2024, 1, 1), 5),
                   lambda: u.set_symbols({secret: ("X", "")}), lambda: u.add_user("x@example.com", "user", []),
                   lambda: u.set_access(u.user_id, "admin", []), lambda: u.delete_portfolio(p1), lambda: u.lock_portfolio(p1, True),
                   lambda: u.save_group(one, "G", [p1]), lambda: u.set_settings({"firm": "X"}), lambda: u.hand_over(u.user_id)):
        with pytest.raises(AccessError):
            change()


def test_a_right_taken_away_ends_at_once(rec, owner, two):
    u = member(rec, owner, [{"family_id": two[0], "can_read": 1, "can_write": 1}])
    buy(u, two[1])
    owner.set_access(u.user_id, "user", [])
    with pytest.raises(AccessError):
        buy(u, two[1])
    assert u.portfolios() == []
    owner.set_active(u.user_id, False)
    with pytest.raises(AccessError):
        Desk(rec, u.user_id)


def test_one_portfolio_can_be_shared_to_read(rec, owner, two):
    owner.save_portfolio(two[0], "P1b")
    owner.save_group(two[0], "G", [two[1]])
    u = member(rec, owner, [{"portfolio_id": two[1], "can_read": 1}])
    assert [p["name"] for p in u.portfolios()] == ["P1"] and u.groups(two[0]) == []
    assert [f["name"] for f in u.families()] == ["One"]


def test_an_admin_cannot_touch_the_owner_or_make_admins(rec, owner):
    code = owner.add_user("admin@example.com", "admin", [])
    admin = Desk(rec, join(rec, Guard(), "admin@example.com", code, "another password"))
    for act in (lambda: admin.set_active(owner.user_id, False), lambda: admin.new_code(owner.user_id),
                lambda: admin.add_user("b@example.com", "admin", []), lambda: admin.hand_over(admin.user_id)):
        with pytest.raises((AccessError, EntryError)):
            act()
    owner.hand_over(admin.user_id)
    assert (Desk(rec, admin.user_id).role, Desk(rec, owner.user_id).role) == ("owner", "admin")


def test_the_second_owner_is_refused_and_a_code_works_once(rec, owner):
    with pytest.raises(AccessError):
        create_owner(rec, "b@example.com", "a long password")
    code = owner.add_user("u@example.com", "user", [])
    join(rec, Guard(), "u@example.com", code, "another password")
    with pytest.raises(AccessError):
        join(rec, Guard(), "u@example.com", code, "another password")


# ── import ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_mprofit_file_in_twice_and_out_again(rec, owner, two):
    pid = two[1]
    before = tables(rec, "txn", "asset", "price", "portfolio")
    kind, rows, aside = importers.read("x.csv", FILE)
    assert kind == "MProfit transactions" and len(rows) == 7
    assert [a.why for a in aside] == ["NCD/Debentures: not held in Samhita yet"]
    iid = owner.import_rows(pid, rows, "x.csv", kind, len(aside))
    held = {h.name: (h.qty, h.cost) for h in owner.holdings(("portfolio", pid), {})}
    assert held == {"Alpha": (100, 9532), "Alpha New": (100, 468), "Beta": (2, D("200.5"))}
    new = next(a for a, x in owner.assets().items() if x["name"] == "Alpha New")
    assert owner.book(pid).lots[new][0].acquired == date(2024, 7, 1)
    plan = owner.plan(pid, rows)
    assert (len(plan.fresh), plan.already) == (0, 7)
    with pytest.raises(EntryError):
        owner.import_rows(pid, rows, "x.csv", kind)
    owner.undo_import(iid)
    assert tables(rec, "txn", "asset", "price", "portfolio") == before
    with pytest.raises(EntryError):
        owner.undo_import(iid)


def test_a_longer_file_adds_only_what_is_new(owner, two):
    lines = FILE.decode().splitlines(keepends=True)
    owner.import_rows(two[1], importers.read("a.csv", "".join([lines[0], *lines[4:]]).encode())[1], "a.csv", "m")
    plan = owner.plan(two[1], importers.read("b.csv", FILE)[1])
    assert (len(plan.fresh), plan.already) == (3, 4)


def test_an_edited_row_is_not_brought_back_by_its_file(owner, two):
    rows = importers.read("x.csv", FILE)[1]
    owner.import_rows(two[1], rows, "x.csv", "m")
    t = next(t for t in owner.txns(two[1]) if t.kind == "DIVIDEND")
    owner.edit(t.id, day=t.date, qty=0, price=0, amount=999)
    assert owner.plan(two[1], rows).fresh == []


def test_a_row_typed_by_hand_is_pointed_out(owner, two):
    buy(owner, two[1], "Alpha", 100, 100, date(2024, 7, 1))
    plan = owner.plan(two[1], importers.read("x.csv", FILE)[1])
    assert len(plan.alike) == 1 and len(plan.fresh) == 6


def test_the_preview_shows_sales_with_no_purchase_and_odd_amounts(owner, two):
    text = HEAD + "01/10/2025,Sell,Stocks & ETFs,Beta,8,200.00,8.00,,,\r\n01/10/2025,Split,Stocks & ETFs,Beta,8,0,0,,,\r\n"
    _, rows, aside = importers.read("x.csv", text.encode())
    plan = owner.plan(two[1], rows)
    assert plan.shorts == [(date(2025, 10, 1), "Beta", 8, 8)] and len(plan.odd) == 1 and not aside and len(plan.aside) == 1


def test_a_split_in_mprofits_export(owner, two):
    """It is written as all that is held after it, and what that cost."""
    was = "02/01/2025,Buy,Stocks & ETFs,Beta,6,500.00,3010.50,,,\r\n01/01/2025,Buy,Stocks & ETFs,Beta,4,400.00,1605.25,,,\r\n"
    split = "01/06/2025,Split,Stocks & ETFs,Beta,100,46.16,4615.75,,,\r\n"

    def give(text, pid):
        return owner.plan(pid, importers.read("x.csv", (HEAD + text).encode())[1])
    p, q = two[1], owner.save_portfolio(two[0], "Second")
    for plan in (give("01/07/2025,Sell,Stocks & ETFs,Beta,100,70,7000,,,\r\n" + split + was, p),):
        assert [r.ratio for r, _ in plan.fresh if r.kind == "SPLIT"] == [10] and not plan.shorts and not plan.aside
    rows = importers.read("x.csv", (HEAD + was).encode())[1]
    owner.import_rows(p, rows, "a.csv", "MProfit")
    late = importers.read("x.csv", (HEAD + split).encode())[1]          # a later file, with the split alone
    owner.import_rows(p, late, "b.csv", "MProfit")
    assert [(h.qty, h.cost) for h in owner.holdings(("portfolio", p), {})] == [(100, D("4615.75"))]
    assert owner.plan(p, late).already == 1
    for wrong in (was.splitlines(True)[0], ""):         # a purchase is missing: nothing is guessed
        plan = give(split + wrong, q)
        assert not [r for r, _ in plan.fresh if r.kind == "SPLIT"] and len(plan.aside) == 1
    owner.import_rows(q, rows, "a.csv", "MProfit")
    owner.add(q, "SPLIT", "Beta", date(2025, 5, 30), ratio=10)          # typed already, by its record date
    assert not give(split, q).fresh and "already" in give(split, q).aside[0].why


def test_two_demergers_on_a_day_are_asked_about():
    text = FILE.decode() + "12/11/2025,DeMerger,Stocks & ETFs,Delta,1,1,1,,,\r\n12/11/2025,DeMerger (New),Stocks & ETFs,Delta New,1,1,1,,,\r\n"
    _, rows, aside = importers.read("x.csv", text.encode())
    assert not [r for r in rows if "DEMERGER" in r.kind] and len(aside) == 5


def test_a_list_of_holdings(tmp_path, owner, two):
    f = tmp_path / "h.xlsx"
    pd.DataFrame({"SR. NO.": [1, 2, 3], "ASSET NAME": ["Alpha", "Beta", "Bad"], "SYMBOL": ["ALPHA", "BETA", "X"],
                  "QUANTITY": [10, 4, 0], "AVERAGE PRICE": [12.5, 3, 1]}).to_excel(f, index=False)
    kind, rows, aside = importers.read("h.xlsx", f.read_bytes(), date(2024, 1, 1))
    assert kind == "Opening balances" and [(r.kind, r.amount) for r in rows] == [("OPENING", 125), ("OPENING", 12)] and len(aside) == 1
    owner.import_rows(two[1], rows, "h.xlsx", kind)
    h = owner.holdings(("portfolio", two[1]), {"ALPHA": (20.0, 19.0), "BETA": (5.0, float("nan"))})
    assert [(x.value, x.today, x.source) for x in h] == [(200, 10, "market"), (20, 0, "market")]
    with pytest.raises(EntryError, match="date"):
        importers.read("h.xlsx", f.read_bytes())


def test_a_list_of_trades_is_never_read_as_holdings():
    with pytest.raises(EntryError, match="transactions"):
        importers.read("t.csv", b"Trade Type,Asset,Qty,Price\nBUY,Alpha,1,1\n")


@pytest.mark.parametrize("file,name", [("MProfit_Transaction_Export_Main_A_C.csv", "Main A C"), ("other.csv", "")])
def test_the_portfolios_name_from_the_file(file, name):
    assert importers.mprofit.portfolio_name(file) == name


# ── entry ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_charges_join_the_cost_and_leave_the_proceeds(owner, two):
    owner.add_note(two[1], date(2024, 3, 1), [{"side": "BUY", "asset": "A", "qty": 100, "price": 1200, "brokerage": 0},
                                              {"side": "SELL", "asset": "B", "qty": 100, "price": 900, "brokerage": 10}],
                   charges=500, stt=100)
    got = {r["asset"]: r["amount"] for r in owner.register(("portfolio", two[1]))}
    assert got == {"A": "120285.71", "B": "89775.71"}


@pytest.mark.parametrize("line", [{"qty": -1}, {"qty": 0}, {"price": -1}, {"qty": "abc"}, {"asset": " "}, {"qty": "nan"}])
def test_a_wrong_line_is_refused(owner, two, line):
    with pytest.raises(EntryError):
        owner.add_note(two[1], date(2024, 1, 1), [{"side": "BUY", "asset": "A", "qty": 1, "price": 1, **line}])


def test_no_future_dates(owner, two):
    with pytest.raises(EntryError):
        buy(owner, two[1], day=date(2090, 1, 1))


def test_demerger_merger_and_transfer_by_hand(owner, two):
    one, p1, other, p2 = two
    buy(owner, p1, "Old", 100, 100, date(2020, 1, 1))
    owner.add(p1, "DEMERGER", "Old", date(2023, 7, 20), other="New", other_qty=100, kept="95.32")
    owner.add(p1, "MERGER", "New", date(2023, 8, 1), other="Big", other_qty=10)
    owner.add(p1, "TRANSFER_OUT", "Old", date(2024, 1, 1), qty=40, to=p2)
    assert {h.name: (h.qty, h.cost) for h in owner.holdings(("portfolio", p1), {})} == {"Old": (60, D("5719.2")), "Big": (10, 468)}
    lot = owner.book(p2).lots[next(iter(owner.book(p2).lots))][0]
    assert (lot.acquired, lot.qty, lot.cost) == (date(2020, 1, 1), 40, D("3812.8"))
    first = next(t for t in owner.txns(p2))
    with pytest.raises(EntryError):
        owner.edit(first.id, day=first.date, qty=1, price=1, amount=1)
    assert owner.delete([first.id]) == 2                      # both ends of the move
    assert owner.book(p1).holdings() and not owner.txns(p2)


def test_no_more_is_written_off_than_is_held(owner, two):
    _, p1, _, _ = two
    buy(owner, p1, "Old", 100, 100, date(2020, 1, 1))
    with pytest.raises(EntryError, match="Only 100 were held"):
        owner.add(p1, "WRITE_OFF", "Old", date(2024, 1, 1), qty=1000)
    owner.add(p1, "WRITE_OFF", "Old", date(2024, 1, 1), qty=100)
    assert not owner.book(p1).holdings()


def test_a_sale_beyond_what_is_held_is_named(owner, two):
    buy(owner, two[1], "Alpha", 10)
    assert owner.short_after(two[1], [("Alpha", D(6)), ("alpha", D(5)), ("None", D(1))], date(2024, 2, 1)) == ["Alpha", "None"]
    assert owner.short_after(two[1], [("Alpha", D(10))], date(2024, 2, 1)) == []


def test_a_locked_portfolio(owner, two):
    owner.lock_portfolio(two[1], True)
    with pytest.raises(EntryError, match="locked"):
        buy(owner, two[1])
    owner.lock_portfolio(two[1], False)
    buy(owner, two[1])


def test_names_are_used_once_and_a_family_with_portfolios_stays(owner, two):
    with pytest.raises(EntryError, match="already"):
        owner.add_family("one")
    with pytest.raises(EntryError, match="Move or delete"):
        owner.delete_family(two[0])
    owner.delete_portfolio(two[1])
    owner.delete_family(two[0])
    assert [f["name"] for f in owner.families()] == ["Other"]


# ── what is held ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_family_group_entity_and_a_portfolio_kept_aside(owner, two):
    one, p1, _, _ = two
    p3 = owner.save_portfolio(one, "P3", aside=True)
    buy(owner, p1, "Alpha", 10)
    buy(owner, p3, "Alpha", 5)
    group = owner.save_group(one, "G", [p1, p3])
    entity = owner.entities(one)[0]["id"]
    held = lambda s: sum(h.qty for h in owner.holdings(s, {}))        # noqa: E731
    assert [held(s) for s in (("family", one), ("group", group), ("entity", entity), ("portfolio", p3))] == [10, 15, 10, 5]
    assert [len(h.parts) for h in owner.holdings(("group", group), {})] == [2]


def test_value_by_hand_when_there_is_no_market(owner, two):
    buy(owner, two[1], "Alpha", 10)
    aid = next(iter(owner.assets()))
    assert owner.holdings(("portfolio", two[1]), {})[0].source == "cost"
    owner.set_price(aid, date(2024, 5, 1), "130.5")
    h = owner.holdings(("portfolio", two[1]), {})[0]
    assert (h.value, h.gain, h.source) == (1305, 305, "hand")
    assert owner.holdings(("portfolio", two[1]), {}, date(2024, 4, 1))[0].source == "cost"


def test_total_gain_as_in_mprofits_example(owner, two):
    pid = two[1]
    owner.add_note(pid, date(2020, 1, 1), [{"side": "BUY", "asset": "A", "qty": 1000, "price": 100}])
    owner.add_note(pid, date(2021, 1, 1), [{"side": "SELL", "asset": "A", "qty": 250, "price": 160}])
    owner.add_note(pid, date(2022, 1, 1), [{"side": "SELL", "asset": "A", "qty": 50, "price": 200}])
    r = owner.returns(("portfolio", pid), D(75000))
    assert (r["in"], r["gain"]) == (100000, 25000)


def test_a_sale_with_no_purchase_adds_nothing_to_the_return(owner, two):
    buy(owner, two[1], "Alpha", 10, 100)
    buy(owner, two[1], "Ghost", 5, 1000, side="SELL")
    assert owner.returns(("portfolio", two[1]), D(1000))["gain"] == 0
    assert [u["asset"] for u in owner.unmatched(("portfolio", two[1]))] == ["Ghost"]


def test_names_are_matched_only_when_certain():
    listed = pd.DataFrame([("ALPHA", "Alpha Industries Limited", "INE1", ""), ("BETA", "Beta & Co Limited", "INE2", ""),
                           ("AUTOX", "Nifty Auto Index", "INF109AAAA", "Nifty Auto Index"), ("M50", "Nifty 50", "INF247A", "Nifty 50"),
                           ("M500", "Nifty 500", "INF247B", "Nifty 500"), ("OGC", "Oil & Gas Company Limited", "INE3", ""),
                           ("DELTA", "Dee Works Limited", "INE4", ""), ("DELTACORP", "Delta Corp Limited", "INE5", "")], columns=["SYMBOL", "NAME", "ISIN", "INDEX"])
    got = listing.match(["Alpha Industries Ltd", "Beta and Co", "ICICI Prudential Nifty Auto ETF", "Motilal Oswal Nifty 50 ETF",
                         "Kotak Nifty Auto ETF", "Alpha", "OGC Limited", "Delta Limited"], listed)
    assert {k: v[0] for k, v in got.items()} == {"Alpha Industries Ltd": "ALPHA", "Beta and Co": "BETA", "OGC Limited": "OGC",
                                                 "ICICI Prudential Nifty Auto ETF": "AUTOX", "Motilal Oswal Nifty 50 ETF": "M50"}


def test_an_earlier_version_brings_back_the_record_and_not_the_people(rec, owner, two):
    one, p1, _, p2 = two
    user = member(rec, owner, [{"portfolio_id": p1, "can_read": 1}, {"portfolio_id": p2, "can_read": 1}])
    before = str(len(rec.store.files) - 1)
    owner.set_access(user.user_id, "user", [{"portfolio_id": p1, "can_read": 1}])
    owner.add(p1, "OPENING", "Alpha", date(2025, 1, 1), qty=1, amount=1)
    owner.set_active(user.user_id, False)
    trail = len(owner.audit())
    owner.restore(before)
    assert not owner.txns(p1) and len(owner.audit()) == trail + 1
    with pytest.raises(AccessError):
        Desk(rec, user.user_id)
    owner.set_active(user.user_id, True)
    assert set(Desk(rec, user.user_id).rights()) == {p1}


def test_a_right_does_not_pass_to_another_portfolio_of_the_same_number(rec, owner):
    f = owner.add_family("One")
    owner.save_portfolio(f, "Private")
    before = str(len(rec.store.files) - 1)
    owner.delete_portfolio(owner.portfolios()[0]["id"])
    user = member(rec, owner, [{"portfolio_id": owner.save_portfolio(f, "Shared"), "can_read": 1}])
    owner.restore(before)
    assert [p["name"] for p in owner.portfolios()] == ["Private"] and not Desk(rec, user.user_id).portfolios()


def test_a_deleted_portfolios_transfers_are_not_tied_to_later_entries(owner, two):
    _, p1, _, p2 = two
    owner.add(p2, "OPENING", "Alpha", date(2025, 1, 1), qty=5, amount=50)
    owner.add(p2, "TRANSFER_OUT", "Alpha", date(2025, 1, 2), qty=5, to=p1)
    owner.delete_portfolio(p2)
    row, = owner.register(("portfolio", p1))
    assert row["kind"] == "TRANSFER_IN" and row["pair"] is None


@pytest.mark.parametrize("value", ["1e999999", "1e-999999", "9" * 40])
def test_absurd_numbers_are_refused(value):
    from core.ledger import dec
    with pytest.raises(EntryError):
        dec(value)


def test_an_open_page_ends_when_the_password_changes(rec, owner):
    from core import access
    mark = access.session_mark(rec.con, owner.user_id)
    owner.change_password("a long password", "another long one")
    assert access.session_mark(rec.con, owner.user_id) != mark
