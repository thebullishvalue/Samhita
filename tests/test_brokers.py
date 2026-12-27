"""Broker accounts and file templates: whose file is whose, and how it is told. Every name, code and figure here is invented."""

import sqlite3
import sys
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import importers, schema  # noqa: E402
from core.access import AccessError  # noqa: E402
from core.importers import broker  # noqa: E402
from core.ledger import Desk, EntryError, Row, create_owner, join  # noqa: E402
from core.schema import migrate  # noqa: E402
from core.store import Record  # noqa: E402
from test_store_access import Memory  # noqa: E402

DAY = date(2025, 5, 5)


@pytest.fixture
def desk():
    rec = Record(Memory(), migrate)
    rec.open()
    d = Desk(rec, create_owner(rec, "owner@example.com", "a long password"))
    fam = d.add_family("Rao")
    d.save_portfolio(fam, "Asha"), d.save_portfolio(fam, "Ravi")
    return d


def held(desk, pid):
    return [(c["broker"], c["code"]) for c in desk.clients(pid)]


def test_a_portfolio_has_accounts_with_several_brokers_and_a_code_has_one_portfolio(desk):
    desk.set_clients(1, [("Zerodha", "ab 1234"), ("Religare", "RX100"), ("", ""), ("Zerodha", "AB1234")])
    assert held(desk, 1) == [("Religare", "RX100"), ("Zerodha", "AB1234")]
    assert desk.account("zerodha", "ab1234") == 1 and desk.account("", "RX100") == 1 and desk.account("Religare", "AB1234") is None
    with pytest.raises(EntryError, match="Asha's already"):
        desk.add_client(2, "Zerodha", "AB1234")
    assert held(desk, 2) == [] and len(held(desk, 1)) == 2          # refused whole
    desk.add_client(2, "Third", "AB1234")                           # another broker may use the same code
    assert desk.account("Third", "AB1234") == 2 and desk.account("Zerodha", "AB1234") == 1 and desk.account("", "AB1234") is None
    for wrong in ([("", "Q9")], [("Zerodha", "a*b")]):
        with pytest.raises(EntryError):
            desk.set_clients(2, wrong)
    desk.set_clients(1, [("Religare", "RX100")])
    assert desk.account("Zerodha", "AB1234") is None


def test_a_broker_without_its_code_gives_way_to_the_code(desk):
    desk.set_clients(1, [("Zerodha", "")])
    assert held(desk, 1) == [("Zerodha", "")] and desk.account("Zerodha", "") is None
    desk.import_rows(1, [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))], "a", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    assert held(desk, 1) == [("Zerodha", "AB1234")]


def test_an_import_neither_moves_nor_forgets_what_was_registered(desk):
    desk.set_clients(1, [("Zerodha", "AB1234")])
    n = desk.import_rows(2, [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))], "a", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    assert desk.account("Zerodha", "AB1234") == 1
    desk.undo_import(n)
    m = desk.import_rows(1, [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))], "a", "Zerodha tradebook", broker="Zerodha", account="AB1234")
    desk.undo_import(m)
    assert desk.account("Zerodha", "AB1234") == 1


def test_one_who_may_not_write_changes_no_account_and_sees_none_of_others(desk):
    desk.set_clients(1, [("Zerodha", "AB1234")])
    desk.set_clients(2, [("Religare", "RX100")])

    class Guard:
        def __getattr__(self, _):
            return lambda *a, **k: None
    code = desk.add_user("user@example.com", "user", [{"portfolio_id": 2, "can_read": 1, "can_write": 1}])
    user = Desk(desk.record, join(desk.record, Guard(), "user@example.com", code, "another password"))
    assert [c["code"] for c in user.clients()] == ["RX100"] and user.brokers() == ["Religare"] and user.account("Zerodha", "AB1234") is None
    with pytest.raises(AccessError):
        user.set_clients(1, [])
    with pytest.raises(EntryError, match="another portfolio's"):     # and is not told whose
        user.add_client(2, "Zerodha", "AB1234")


def test_what_was_remembered_before_is_carried_into_the_registry():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    for step in schema._STEPS[:6]:
        con.executescript(step)
    con.executescript("""PRAGMA user_version=6; INSERT INTO family VALUES (1,'F'); INSERT INTO broker VALUES (1,'Religare'),(2,'Old One');
        INSERT INTO portfolio (id,family_id,name,broker_id) VALUES (1,1,'A',1),(2,1,'B',2),(3,1,'C',NULL);
        INSERT INTO account VALUES ('Trade History Cash','RX1',1),('Religare trade book','RX1',1),('Zerodha tradebook','AB12',1),('Mine','M7',3);
        INSERT INTO asset (id,name) VALUES (1,'Alpha'); INSERT INTO alias VALUES ('Trade History Cash','ALPHA IND',1);
        INSERT INTO template VALUES ('a|b','Mine','{}');""")
    migrate(con)
    got = [(c["portfolio_id"], c["broker"], c["code"]) for c in Desk._clients(con)]
    assert sorted(got) == [(1, "Religare", "RX1"), (1, "Zerodha", "AB12"), (2, "Old One", ""), (3, "", "M7")]
    assert con.execute("SELECT source FROM alias").fetchone()[0] == "Religare trade book" and con.execute("SELECT broker FROM template").fetchone()[0] == ""


def test_the_code_is_found_in_the_files_name():
    find = broker.code_in_name
    assert find("0a1b2c3d-tradebook-AB1234-EQ.csv", "Zerodha tradebook", []) == "AB1234"
    assert find("RX7099_1798390968742.xlsx", "Religare trade book", []) == "RX7099"
    assert find("trades may q77 2026.csv", "Mine", ["Q77"]) == "Q77"
    assert find("trades 2026.csv", "Mine", ["Q77"]) == "" and find("Q77 and Q78.csv", "Mine", ["Q77", "Q78"]) == ""
    assert find("tradebook-EQUITY-EQ.csv", "Zerodha tradebook", []) == ""


def test_the_code_is_found_in_the_lines_and_two_clients_are_told_apart():
    def book(*codes):
        return pd.DataFrame([["Client Code", "Trade Date", "Symbol", "Buy/Sell", "Qty", "Price"],
                             *[[c, "05/05/2025", "ALPHA", "Buy", 1, 10] for c in codes]]).to_csv(index=False, header=False).encode()
    sheets = importers.trades("x.csv", book("q77", "Q77"))
    t = broker.read(sheets, broker.sense(sheets[0]), "Mine", "Third")
    assert (t.account, t.clients, t.broker, len(t.rows)) == ("Q77", ("Q77",), "Third", 2)
    sheets = importers.trades("x.csv", book("Q77", "Q78"))
    t = broker.read(sheets, broker.sense(sheets[0]))
    assert t.clients == ("Q77", "Q78") and t.account == ""


def test_a_template_keeps_its_broker(desk):
    desk.save_template("a|b", "Third trades", {"date": 0}, "Third")
    assert desk.templates() == {"a|b": ("Third trades", {"date": 0}, "Third")}
    desk.import_rows(1, [Row(1, DAY, "BUY", "Alpha", D(1), D(10), D(10))], "a", "Third trades", broker="Third", names={"ALPHA IND": "Alpha"})
    desk.save_template("a|b", "Third deals", {"date": 0}, "Third")          # its new name keeps what was learnt under the old
    assert desk.know("Third deals", [Row(1, DAY, "BUY", "ALPHA IND", D(1), D(10), D(10))], [])["ALPHA IND"][0] == "Alpha"
    assert desk.imports()[0]["kind"] == "Third deals"


def test_a_statement_of_two_columns_is_read_with_its_client():
    s = broker.open_sheet("h.csv", b"Client Code,Q77\n\nSymbol,Quantity\nALPHA,5\nBETA,2\n")
    assert broker.client(s[0]) == "Q77" and [(r.asset, r.qty) for r in broker.read_holdings(s)] == [("ALPHA", 5), ("BETA", 2)]
