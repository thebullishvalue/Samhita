"""Settings: a form is one save, a list of changes that reads in words, and what may be done by whom."""

import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.access import AccessError  # noqa: E402
from core.ledger import EntryError  # noqa: E402
from test_ledger import buy, member, owner, rec, two  # noqa: E402, F401
from views import marks, tools  # noqa: E402


def test_several_changes_are_one_save_or_none(owner, two):  # noqa: F811
    family, p, *_ = two
    version, lines = owner.record.version, len(owner.audit())

    def work():
        owner.save_portfolio(family, "Renamed", pid=p)
        owner.set_benchmark("portfolio", p, "^NSEBANK")
    owner.together("portfolio saved", work)
    assert owner.record.version == version + 1 and len(owner.audit()) == lines + 2 and owner.portfolio(p)["name"] == "Renamed"

    def broken():
        owner.save_portfolio(family, "Half done", pid=p)
        owner.set_benchmark("portfolio", p, "no such index")
    with pytest.raises(EntryError):
        owner.together("portfolio saved", broken)
    assert owner.portfolio(p)["name"] == "Renamed" and owner.record.version == version + 1
    owner.rename_family(family, "Again")            # and the next save stands by itself
    assert owner.record.version == version + 2


def test_a_portfolios_groups_are_set_from_its_own_form(owner, two):  # noqa: F811
    family, p, *_ = two
    q = owner.save_portfolio(family, "Q")
    g, h = owner.save_group(family, "First", [q]), owner.save_group(family, "Second", [p])
    owner.set_groups(p, [g])
    assert {x["name"]: sorted(x["members"]) for x in owner.groups(family)} == {"First": sorted([p, q]), "Second": []}
    other = owner.save_group(owner.add_family("Elsewhere"), "Not its own", [])
    owner.set_groups(p, [h, other])
    assert [p in x["members"] for x in owner.groups(family)] == [False, True]
    assert tools._change(owner, owner.audit()[0]) == "groups: First → Second"


def test_what_an_adviser_advised_is_put_in_place_of_what_stood(owner, two):  # noqa: F811
    p = two[1]
    for name in ("Alpha", "Beta"):
        buy(owner, p, asset=name)
    ids = {a["name"]: k for k, a in owner.assets().items()}
    one, other = owner.save_adviser("One"), owner.save_adviser("Other")
    owner.advise(one, p, True, [ids["Alpha"]])
    owner.tag(p, [ids["Beta"]], other)
    version = owner.record.version
    owner.advise(one, p, True, [ids["Alpha"]])                      # as it stands: nothing is saved
    assert owner.record.version == version
    owner.advise(one, p, False, [ids["Beta"]])
    assert owner.advised() == {(p, ids["Beta"]): one}


def test_the_list_of_changes_reads_in_words(owner, two):  # noqa: F811
    family, p, *_ = two
    owner.save_portfolio(family, "New name", pid=p, broker="A broker", trading=True)
    assert tools._change(owner, owner.audit()[0]) == "name: P1 → New name, person: E1 → none, broker: B1 → A broker, for trading: no → yes"
    n = len(owner.audit())
    owner.save_portfolio(family, "New name", pid=p, broker="A broker", trading=True)
    owner.set_settings({"firm": ""})
    assert len(owner.audit()) == n                                  # nothing was changed, so nothing is told
    a = owner.save_adviser("Someone")
    owner.delete_adviser(a)
    assert owner.audit()[0]["what"] == "Someone"
    owner.set_benchmark("portfolio", p, "^NSEBANK")
    assert owner.audit()[0]["what"] == "New name: Nifty Bank"
    buy(owner, p)
    t = owner.txns(p)[0]
    owner.edit(t.id, day=date(2024, 1, 5), qty=t.qty, price=t.price, amount=t.amount + 1)
    line = owner.audit()[0]
    assert tools._about(owner, line) == "Alpha" and "amount: " in tools._change(owner, line)


def test_access_is_told_by_name(owner, two):  # noqa: F811
    family, p, *_ = two
    owner.add_user("x@example.com", "user", [{"family_id": family, "can_read": 1}])
    uid = next(u["id"] for u in owner.users() if u["email"] == "x@example.com")
    owner.set_access(uid, "user", [{"portfolio_id": p, "can_read": 1, "can_write": True}])
    said = tools._change(owner, owner.audit()[0])
    assert said.endswith(": see, change") and "all of it: see → " in said
    owner.delete_portfolio(p)
    assert "since deleted" in tools._change(owner, next(r for r in owner.audit() if r["action"] == "Access changed"))
    json.dumps(owner.audit())


def test_a_deleted_portfolios_number_is_never_used_again(owner, two):  # noqa: F811
    family, *_ = two
    last = owner.save_portfolio(family, "Last")
    owner.delete_portfolio(last)
    new = owner.save_portfolio(family, "Newer")
    assert new > last and {r["portfolio"] for r in owner.audit() if r["portfolio_id"] == last} == {None}


def test_where_a_benchmark_comes_from(owner, two):  # noqa: F811
    family, p, *_ = two
    assert marks.standing(owner, "portfolio", p, family) == ("Nifty 50", "")
    owner.set_benchmark("family", family, "^NSEBANK")
    g = owner.save_group(family, "G", [p])
    assert marks.standing(owner, "portfolio", p, family) == ("Nifty Bank", "from the family") == marks.standing(owner, "group", g, family)
    owner.set_benchmark("group", g, "^CNXIT")
    name, source = marks.standing(owner, "portfolio", p, family)
    assert source == "from G" and owner.measures()[owner.benchmark(("portfolio", p), family)] == name
    owner.set_benchmark("portfolio", p, "^NSEI")
    assert marks.standing(owner, "portfolio", p, family) == ("Nifty 50", "its own")
    assert marks.wider(owner, "portfolio", p, family) == (name, "from G")


def test_a_group_needs_the_family(rec, owner, two):  # noqa: F811
    family, p, *_ = two
    g = owner.save_group(family, "G", [])
    m = member(rec, owner, [{"portfolio_id": p, "can_read": 1, "can_write": 1}])
    with pytest.raises(AccessError):
        m.set_groups(p, [g])
