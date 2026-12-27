"""The ledger's screens and reports, run without a browser or the network. All names and figures are invented."""

import io
import sys
from pathlib import Path

import openpyxl
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import reports                                                     # noqa: E402
from core import access
from core.ledger import create_owner                                    # noqa: E402
from core.schema import migrate                                               # noqa: E402
from core.store import FileStore, Record, StoreError                                      # noqa: E402


def test_rupees_are_grouped_the_indian_way():
    assert reports.indian(1234567.891) == "12,34,567.89"
    assert reports.indian(-1234567, 0).endswith("12,34,567") and reports.indian(999, 0) == "999"


def test_the_excel_report_keeps_a_name_that_looks_like_a_formula():
    table = (["Asset name", "Value"], [["=1+1", 10.5], ["Total", 10.5]])
    book = openpyxl.load_workbook(io.BytesIO(reports.excel("Portfolio summary", ["Family: One"], {}, table, ["@", "#,##0.00"])))
    cells = [c for row in book.active.iter_rows() for c in row if c.value == "=1+1"]
    assert cells and cells[0].data_type == "s"


def test_the_pdf_report_is_a_pdf_even_with_markup_in_a_name():
    table = (["Asset name", "Value"], [["A & <b>B", 10.5], ["Total", 10.5]])
    assert reports.pdf("Portfolio summary", ["Family: One"], {"firm": "R&D <Co>"}, table, [0, 2]).startswith(b"%PDF")


@pytest.fixture
def app(tmp_path):
    """The app itself, on a record of its own."""
    at = AppTest.from_file(str(ROOT / "samhita.py"), default_timeout=60)
    at.secrets["store"] = {"file": str(tmp_path / "ledger.db"), "setup_code": "a test phrase"}
    at.file = tmp_path / "ledger.db"
    return at


def press(app):
    """Press the form's button. Streamlit's test runner cannot replay a single-choice button group, so its state is kept out."""
    for group in app.get("button_group"):
        group.__dict__["_value"] = []
    app.button[0].click().run()


def test_nothing_is_shown_before_signing_in(app):
    rec = Record(FileStore(app.file), migrate)
    rec.open()
    create_owner(rec, "owner@example.com", "a long password")
    app.run()
    assert not app.exception
    assert {i.label for i in app.text_input} == {"Email", "Password"} and not app.radio


def test_setting_up_needs_the_phrase_from_the_secrets(app):
    app.run()
    assert not app.exception
    by = {i.label: i for i in app.text_input}
    by["Set-up code"].input("a wrong phrase")
    by["Your email"].input("owner@example.com")
    by["Choose a password"].input("a long password")
    by["The same password again"].input("a long password")
    press(app)
    assert app.error and not app.exception
    {i.label: i for i in app.text_input}["Set-up code"].input("a test phrase")
    press(app)
    assert not app.exception and not any(i.label == "Set-up code" for i in app.text_input)


@pytest.mark.parametrize("ticked", [False, True])
def test_a_sign_in_outlives_a_lost_connection(app, ticked, monkeypatch):
    """A phone put aside loses its session. The browser has a cookie to come back with, ticked or not; it is on the page long enough to be written."""
    rec = Record(FileStore(app.file), migrate)
    rec.open()
    create_owner(rec, "owner@example.com", "a long password")
    app.run()
    by = {i.label: i for i in app.text_input}
    by["Email"].input("owner@example.com")
    by["Password"].input("a long password")
    if ticked:
        app.checkbox[0].check()
    press(app)
    put = app.session_state["_stay_cookie"]
    keep, days, whose = put["token"], put["days"], put["whose"]
    assert whose is None                                 # a new sign-in is written whatever is there
    if not ticked:
        keep = access.token(rec.con, 1, .25)             # half used up
    assert access.user_of(rec.con, keep) and days == (access.STAY_DAYS if ticked else access.VISIT_DAYS)

    from streamlit.runtime.context import ContextProxy
    monkeypatch.setattr(ContextProxy, "cookies", property(lambda self: {"samhita_stay": keep}))
    again = AppTest.from_file(str(ROOT / "samhita.py"), default_timeout=60)
    again.secrets["store"] = {"file": str(app.file), "setup_code": "a test phrase"}
    again.run()
    assert not again.exception and not any(i.label == "Password" for i in again.text_input)
    put = again.session_state["_stay_cookie"]
    now = put["token"]
    assert put["whose"] == 1 and put["longer"]          # and renewed only over one's own, and never over one that lasts longer
    assert now == keep if ticked else access.days_left(now) > .49   # thirty days end on the same day; the half day begins anew with use


def test_an_update_while_a_page_loads_is_ridden_out(app):
    """Streamlit unloads the app's modules while a page is reading them."""
    import sys
    kept = {n: m for n, m in sys.modules.items() if n.partition(".")[0] in ("core", "views", "ui")}
    try:
        for n in ("core", "core.engine", "core.ledger", "views", "ui.components", "ui.ledger_table"):
            sys.modules.pop(n, None)
        sys.modules["core.tax"] = None                               # importing it fails, as of a file half written
        app.run()
        assert not app.exception and app.text_input
    finally:
        for n in [n for n in sys.modules if n.partition(".")[0] in ("core", "views", "ui")]:
            del sys.modules[n]
        sys.modules.update(kept)


def test_an_update_lets_go_of_what_the_old_code_made_and_keeps_the_prices(app):
    from types import SimpleNamespace

    from views import common
    app.run()
    old = common._opened
    closes = common._closes()
    closes["a day"] = 1
    before = SimpleNamespace(_opened=old, _record=common._record, _guard=common._guard)
    try:
        common.take_over(before)
        assert before._shut and common._closes().get("a day") == 1
        with pytest.raises(StoreError, match="updated"):
            old.save(lambda con: None, "x")
        app.run()
        assert not app.exception and common._opened is not old
    finally:
        closes.pop("a day", None)
