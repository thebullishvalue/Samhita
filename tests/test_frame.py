"""The frame: every address leads somewhere, Back opens what was open, and nobody is offered what would refuse them. All names are invented."""

import re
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


ROOT = Path(__file__).resolve().parent.parent


def test_nobody_meets_an_empty_rail():
    """The rail is drawn for someone who has signed in, and hidden while the form stands."""
    app = (ROOT / "samhita.py").read_text("utf-8")
    ledger = app[app.index("def _ledger("):app.index("def main(")]
    assert ledger.index("desk is None") < ledger.index("with st.sidebar")
    css = (ROOT / "ui" / "ledger.css").read_text("utf-8")
    hidden = next(line for line in css.splitlines() if line.startswith(".stApp:has(.st-key-gate)"))
    assert "stSidebar" in hidden and "stExpandSidebarButton" in hidden and "display: none" in hidden


def test_words_are_in_one_face_and_in_sentence_case():
    """Docs, EXPERIENCE rule 11: a panel's note is not typed in capitals, nor put into them."""
    for f in (ROOT / "views").glob("*.py"):
        text = f.read_text("utf-8")
        assert not re.search(r"""context=[^,\n]*\.upper\(\)""", text), f.name
        assert not re.search(r"""(context|title|label)=f?["'][^"']*[A-Z]{3,} [A-Z]{2,}""", text), f.name


def test_every_weight_asked_for_is_loaded():
    for sheet, uses in (("theme.css", ("theme.css", "ledger.css")), ("ledger_table/index.html", ("ledger_table/index.html",))):
        low, high = map(int, re.search(r"family=Inter:wght@(\d+)\.\.(\d+)", (ROOT / "ui" / sheet).read_text("utf-8")).groups())
        for f in uses:
            asked = {int(w) for w in re.findall(r"font(?:-weight)?: *(\d{3})\b(?! \d)", (ROOT / "ui" / f).read_text("utf-8"))}
            assert all(low <= w <= high for w in asked), (f, asked)


def test_a_rule_for_fields_lies_in_the_familys_layer():
    """Among rules marked important a layer wins over what is outside it: written outside, this one did nothing."""
    css = (ROOT / "ui" / "ledger.css").read_text("utf-8")
    assert css.index("@layer family-inputs") < css.index('[data-testid="stSelectboxVirtualDropdown"] *')


@pytest.mark.parametrize("name, letter", [("Mehta family", "M"), (" asha", "A"), ("7 Hills", "7"), ("'} body{", ""), ("\\0", ""), ("", ""), ("आशा", "आ")])
def test_the_mark_is_a_letter_and_never_a_sign_that_could_end_its_rule(name, letter):
    assert frame.initial(name) == letter


def test_a_tab_s_old_name_in_an_address_leads_to_a_tab_that_is_there():
    from views.common import TABS, slug
    now = {slug(t) for some in TABS.values() for t in some}
    assert set(frame._ONCE.values()) <= now and not set(frame._ONCE) & now


def test_a_count_carries_its_noun():
    from views.common import n_of
    assert (n_of(1, "file"), n_of(4, "file"), n_of(1, "entry", "entries"), n_of(1200, "entry", "entries")) == ("1 file", "4 files", "1 entry", "1,200 entries")


def test_a_panels_head_shows_names_as_they_are_written():
    from views.common import heading
    head = heading("A <b>", context="<i>x</i>", meta="1 & 2", marks=[("<u>", "red", "dash")])
    assert "A &lt;b&gt;" in head and "&lt;i&gt;x" in head and "1 &amp; 2" in head and "&lt;u&gt;" in head and "<b>" not in head


def test_the_list_that_was_open_is_in_the_address_and_a_share_does_not_forget_it(browser):
    visit(browser, "holdings", show="sold-out")
    assert browser.session_state["held_or_sold"] == "Sold out" and browser.query_params.to_dict()["show"] == "sold-out"
    visit(browser, "holdings", link=False, share="7")
    assert browser.session_state["held_or_sold"] == "Sold out"
    visit(browser, "holdings", link=False, show="<b>")
    assert browser.session_state["held_or_sold"] == "Held"


def test_the_lists_of_holdings_are_steps_that_back_undoes(browser):
    visit(browser, "holdings")
    browser.session_state["held_or_sold"] = "Sold out"
    frame.leave("holdings", '""')
    assert browser.query_params["show"] == "sold-out"
    browser.session_state["_left"] -= 5
    browser.query_params.from_dict({"at": "portfolio-1"})
    frame.arrive(DESK, "holdings")
    assert browser.session_state["held_or_sold"] == "Held"


def test_pressing_the_marked_button_again_keeps_it_and_what_is_not_offered_falls_to_the_first(browser):
    s = browser.session_state
    assert common.settled("k", ("A", "B", "C")) == "A"
    s["k"] = "B"
    assert common.settled("k", ("A", "B", "C")) == "B"
    s["k"] = None
    assert common.settled("k", ("A", "B", "C")) == s["k"] == "B"
    assert common.settled("k", ("A", "C"), "C") == "C"


def test_no_row_of_buttons_answers_for_the_reader_when_none_is_marked():
    """Pressing the marked one clears it. ``or "Buy"`` then made a purchase of a sale: ``settled`` keeps what was chosen."""
    import ast
    from pathlib import Path
    found = 0
    for f in (Path(__file__).resolve().parents[1] / "views").glob("*.py"):
        tree = ast.parse(f.read_text())
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "segmented_control":
                given = {k.arg: ast.unparse(k.value) for k in n.keywords}
                if given.get("selection_mode") == "'multi'" or "tabs_" in given["key"]:      # ``tabs`` draws its own anew
                    continue
                found += 1
                assert "default" not in given, f"{f.name}:{n.lineno}"
    assert found >= 9


def test_a_thing_is_made_in_the_family_on_screen_and_asked_for_where_none_is(browser):
    seen = {}
    browser.selectbox = lambda label, options, index, **k: seen.update(index=index) or (None if index is None else options[index])
    desk, may = SimpleNamespace(portfolio=lambda p: {"family_id": 2}), {1: "Rao", 2: "Iyer"}
    assert common.family_box(desk, {1: "Rao"}, "k") == 1 and not seen
    for at, family in ((("family", 2), 2), (("portfolio", 9), 2), (("all", 0), None), (("family", 5), None)):
        browser.session_state["scope"] = at
        assert common.family_box(desk, may, "k") == family
