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


def test_no_two_choices_of_benchmark_read_the_same(owner, two, monkeypatch):  # noqa: F811
    """The box tells its choices apart by their words: "Nifty 50" twice, and a portfolio that follows the rest would get one of its own on every save."""
    family, p, *_ = two
    said = []
    monkeypatch.setattr(marks.st, "selectbox", lambda label, options, format_func, **kw: said.append([format_func(o) for o in options]))
    for kind, place in (("portfolio", p), ("family", family), ("all", 0)):
        marks.benchmark_box(owner, kind, place, family, "k")
    owner.set_benchmark("family", family, "^NSEBANK")
    marks.benchmark_box(owner, "portfolio", p, family, "k")
    assert all(len(set(words)) == len(words) for words in said) and said[0][0] == "Nifty 50, as for everything" and said[3][0] == "Nifty Bank, from the family"


def test_only_someone_who_was_never_in_is_taken_off_the_list(rec, owner, two):  # noqa: F811
    owner.add_user("typo@example.com", "user", [{"family_id": two[0], "can_read": 1}])
    m = member(rec, owner, [{"portfolio_id": two[1], "can_read": 1, "can_write": 1}])
    ids = {u["email"]: u["id"] for u in owner.users()}
    owner.new_code(m.user_id)                       # their password is gone, but they have been in
    for uid in (m.user_id, owner.user_id, 999):
        assert not owner.never_here(uid)
        with pytest.raises((EntryError, AccessError)):
            owner.remove_user(uid)
    assert owner.never_here(ids["typo@example.com"])
    owner.remove_user(ids["typo@example.com"])
    assert "typo@example.com" not in {u["email"] for u in owner.users()} and owner.audit()[0]["what"] == "typo@example.com"
    owner.add_user("typo@example.com", "user", [])  # and may be added again
    assert not next(u for u in owner.users() if u["email"] == "typo@example.com")["access"]


def test_what_someone_else_deleted_is_not_said_to_be_saved(owner, two):  # noqa: F811
    family = owner.add_family("Third")
    g, a = owner.save_group(family, "G", []), owner.save_adviser("A")
    b, s = owner.save_blend("B", {"^NSEI": 50, "^NSEBANK": 50}), owner.save_strategy(family, "S")
    gone = (lambda: owner.delete_group(family, g), lambda: owner.delete_adviser(a), lambda: owner.delete_blend(b), lambda: owner.delete_strategy(s), lambda: owner.delete_family(family))
    for delete in gone:
        delete()
    lines = len(owner.audit())
    for change in (*gone, lambda: owner.save_group(family, "G2", [], g), lambda: owner.save_adviser("A2", aid=a), lambda: owner.save_blend("B2", {"^NSEI": 50, "^NSEBANK": 50}, b),
                   lambda: owner.save_strategy(family, "S2", sid=s), lambda: owner.rename_family(family, "F2")):
        with pytest.raises((EntryError, AccessError)):
            change()
    assert len(owner.audit()) == lines
