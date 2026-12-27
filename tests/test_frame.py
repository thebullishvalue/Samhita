"""The frame: every address leads somewhere, Back opens what was open, and nobody is offered what would refuse them. All names are invented."""

import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from views import common, frame                                              # noqa: E402


class Params(dict):
    def to_dict(self):
        return dict(self)

    def from_dict(self, d):
        self.clear()
        self.update(d)


@pytest.fixture
def browser(monkeypatch):
    """A visit: what the session keeps, what the address says, and which page the browser says it is on."""
    st = SimpleNamespace(session_state={}, query_params=Params())
    monkeypatch.setattr(frame, "st", st)
    monkeypatch.setattr(common, "st", st)
    monkeypatch.setattr(frame, "components_html", lambda *a, **k: None)
    return st


DESK = SimpleNamespace(assets=lambda: {7: {"symbol": "ALPHA"}, 8: {"symbol": ""}})


def visit(st, path, link=True, **asked):
    """Go to an address: by a button of the app's own, which marks the step, or by Back and Forward, which do not."""
    if link and "_place" in st.session_state:
        frame._open(path, False)
        assert st.session_state.pop("_go") == path
        st.session_state["_sent"] = True
    st.query_params.from_dict(asked)
    place = frame.arrive(DESK, path)
    frame.leave(place, '""')
    return place


@pytest.mark.parametrize("path, place, tab", [
    ("", "overview", None), ("portfolio", "overview", None), ("dashboard", "overview", None), ("analytics", "performance", "Risk"),
    ("import", "update", "Trades"), ("actions", "update", "Corporate actions"), ("tools", "settings", "Portfolios")])
def test_an_address_of_before_leads_to_what_it_showed(browser, path, place, tab):
    assert visit(browser, path, at="portfolio-3") == place
    assert browser.session_state["scope"] == ("portfolio", 3)
    assert tab is None or common.tab_now(place) == tab


def test_a_position_kept_somewhere_opens_that_share(browser):
    assert visit(browser, "position", symbol="alpha") == "holdings"
    assert browser.session_state["holding"] == 7 and common.tab_now("share") == "Overview"


def test_a_position_of_a_share_not_known_opens_the_list(browser):
    visit(browser, "position", symbol="")
    assert browser.session_state["holding"] is None


def test_an_address_opens_a_share_at_its_tab(browser):
    visit(browser, "holdings", share="7", tab="transactions")
    assert browser.session_state["holding"] == 7 and common.tab_now("share") == "Transactions"


@pytest.mark.parametrize("asked", [{"at": "family-x"}, {"at": "nobody-1"}, {"share": "7; drop"}, {"tab": "<script>"}, {"at": "-"}])
def test_an_address_that_means_nothing_does_no_harm(browser, asked):
    visit(browser, "holdings", **asked)
    assert "scope" not in browser.session_state and browser.session_state["holding"] is None and common.tab_now("share") == "Overview"


def test_a_link_opens_the_list_and_back_opens_the_share(browser):
    visit(browser, "holdings", share="7")
    visit(browser, "reports")
    visit(browser, "holdings", link=False)
    assert browser.session_state["holding"] == 7
    visit(browser, "reports")
    visit(browser, "holdings")
    assert browser.session_state["holding"] is None


def test_a_place_seen_before_shows_the_portfolio_chosen_since(browser):
    visit(browser, "holdings", at="portfolio-1")
    visit(browser, "overview")
    browser.session_state["scope"] = ("portfolio", 2)
    frame.leave("overview", '""')
    visit(browser, "holdings")
    assert browser.session_state["scope"] == ("portfolio", 2)


def test_opening_a_share_is_a_step_that_back_undoes(browser):
    visit(browser, "holdings")
    before = dict(browser.query_params)
    browser.session_state["holding"] = 7
    frame.leave("holdings", '""')
    assert browser.query_params["share"] == "7"
    browser.session_state["_left"] -= 5
    browser.query_params.from_dict(before | {"at": "portfolio-1"})
    frame.arrive(DESK, "holdings")
    assert browser.session_state["holding"] is None


def test_an_address_the_browser_has_not_yet_changed_undoes_nothing(browser):
    visit(browser, "holdings", at="portfolio-1")
    browser.session_state["scope"] = ("portfolio", 2)
    frame.leave("holdings", '""')
    browser.query_params.from_dict({"at": "portfolio-1"})
    frame.arrive(DESK, "holdings")
    assert browser.session_state["scope"] == ("portfolio", 2)


def test_every_old_address_has_a_place_and_every_tab_a_name(browser):
    assert {frame.place_of(k) for k in frame.OLD} <= set(frame.PLACES)
    assert all(not t or t in common.TABS[p] for p, t in frame.OLD.values())
    assert not set(frame.OLD) & set(frame.PLACES)
    for tabs in common.TABS.values():
        assert len({frame.slug(t) for t in tabs}) == len(tabs)


def test_a_name_is_shown_as_it_is_in_a_menu():
    assert frame.plain("A*B* [x](y) :red[z]") == r"A\*B\* \[x\]\(y\) \:red\[z\]"


def test_a_name_in_a_sentence_reads_as_it_is():
    """Its hyphens printed a backslash before a number, and an address was made a link that took a form's focus."""
    from ui.theme import typographic_minus
    from views.portfolio import _md
    assert typographic_minus(_md("huf-trades-2024.csv")) == "huf-trades-2024.csv"
    assert _md("a@example.com") == "a\u2060@example.com" and _md("- a *b*") == "\\- a \\*b\\*"


def test_the_familys_history_rule_leaves_the_ledgers_steps_alone():
    from ui import theme
    assert "!window.__ownHistory&&" in theme._POPOVER_GUARD_JS and "window.parent.__ownHistory = true" in (ROOT / "views" / "frame.py").read_text(encoding="utf-8")


def test_a_shares_lines_are_told_apart_on_a_phone():
    from core.statements import Report
    from views.reports import _apart, _show
    r = Report("x", ["Asset name", "Quantity", "Bought on", "Portfolio", "Gain"], [["A", 5, date(2025, 1, 2), "P", 1.0], ["A", 5, date(2025, 1, 2), "Q", 2.0], ["B", 1, date(2024, 1, 2), "P", 0.0], ["Total", None, None, None, 3.0]], [0, 0, 0, 0, 2])
    assert _apart(r, _show(r), 0) == ["P", "Q", "P", ""], "its date is the same: the portfolio tells"
    r.rows[1][2] = date(2025, 3, 4)
    assert _apart(r, _show(r), 0)[:2] == ["02 Jan 2025", "04 Mar 2025"]
    r.rows.pop(1)
    assert set(_apart(r, _show(r), 0)) == {""}, "one line a share needs nothing"


def test_a_chart_groups_as_the_page_does():
    from ui.theme import PLOTLY_CONFIG
    assert PLOTLY_CONFIG["locales"][PLOTLY_CONFIG["locale"]]["format"]["grouping"][:2] == [3, 2]
