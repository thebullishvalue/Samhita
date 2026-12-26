"""The ledger's screens and reports, run without a browser or the network. All names and figures are invented."""

import io
import sys
from datetime import date
from pathlib import Path

import openpyxl
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import reports                                                     # noqa: E402
from core.ledger import Desk, create_owner                                    # noqa: E402
from core.schema import migrate                                               # noqa: E402
from core.store import FileStore, Record                                      # noqa: E402


def test_rupees_are_grouped_the_indian_way():
    assert reports.indian(1234567.891) == "12,34,567.89"
    assert reports.indian(-1234567, 0).endswith("12,34,567") and reports.indian(999, 0) == "999"


def test_the_excel_report_keeps_a_name_that_looks_like_a_formula():
    table = (["Asset name", "Value"], [["=1+1", 10.5], ["Net worth", 10.5]])
    book = openpyxl.load_workbook(io.BytesIO(reports.excel("Portfolio summary", ["Family: One"], {}, table, ["@", "#,##0.00"])))
    cells = [c for row in book.active.iter_rows() for c in row if c.value == "=1+1"]
    assert cells and cells[0].data_type == "s"


def test_the_pdf_report_is_a_pdf_even_with_markup_in_a_name():
    table = (["Asset name", "Value"], [["A & <b>B", 10.5], ["Net worth", 10.5]])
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
