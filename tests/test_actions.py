"""Corporate actions as the exchange words them. The words are the exchange's own; companies and days are invented."""

import io
import sys
import zipfile
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import actions  # noqa: E402

DAY = date(2024, 5, 2)


@pytest.mark.parametrize("said, trust, want", [
    ("DIV - RS 3.25 PER SH", False, [("DIVIDEND", "3.25")]), ("AGM/DIV-RE 0.50 PER SHARE", False, [("DIVIDEND", "0.50")]),
    ("DIV-RS25/-&SPLDIV-RS25/-", False, [("DIVIDEND", "50")]), ("DIV-3.5/SPLDIV-2.5PER SH", False, [("DIVIDEND", "6.0")]),
    ("AGM/SPLDIV-RS416/DIVRS24", False, [("DIVIDEND", "440")]), ("DIV/SPDV-RS 525 & RS 131", False, [("DIVIDEND", "656")]),
    ("DIV/SPDIV RE 0.50 & 0.50", False, [("DIVIDEND", "1.00")]), ("AGMDIV/SPDV RE 0.25&0.25", False, [("DIVIDEND", "0.50")]),
    ("INTERIM DIVIDEND", False, [("DIVIDEND?", "0")]), ("INTDIV-RS12.5/SPLDIV-RS15", False, [("DIVIDEND?", "0")]),
    ("BONUS 3:7", False, [("BONUS", str(D(3) / 7))]), ("BONUS 1:1/DIV-RS 2 PER SH", False, [("BONUS", "1"), ("DIVIDEND", "2")]),
    ("FVSPLT FRM RS 10 TO RE 1", False, [("SPLIT", "10")]), ("FV SPLT FRM RS 10/- TO RS", False, [("SPLIT?", "0")]),
    ("CONSOLIDATION-RE1 TO RS10", False, [("SPLIT", "0.1")]), ("CNSLDATNRE1 TO RS10", False, [("SPLIT", "0.1")]),
    ("RIGHTS 3:19 @PRM RS 18/-", False, [("RIGHTS", "0")]), ("INT DIV-RS 3/RGHTS @ 1:16", False, [("DIVIDEND", "3"), ("RIGHTS", "0")]),
    ("MERGER", False, [("MERGER", "0")]), ("DE-MERGER", False, [("DEMERGER", "0")]), ("DEMERGER", False, [("DEMERGER", "0")]),
    ("BUY BACK", False, [("BUYBACK", "0")]), ("ANNUAL GENERAL MEETING", False, []), ("CAP RED RS 10 TO RS 2", False, [("CAPITAL REDUCTION", "0")]),
    ("DISTRIBUTION - RS 2.45", True, [("DISTRIBUTION", "2.45")]), ("INT RS2.20/RET CAP RE0.90", True, [("DISTRIBUTION", "3.10")]),
    ("DSTRBTN 4.8376 PR UT", True, [("DISTRIBUTION", "4.8376")]), ("DIV/DISTRIBUTION", True, [("DISTRIBUTION?", "0")]),
])
def test_the_exchange_s_words(said, trust, want):
    assert [(a.kind, a.value) for a in actions.read_purpose("X", DAY, said, trust)] == [(k, D(v)) for k, v in want]


HEAD = "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"


class Archive:
    """The exchange's archive: day → its list. Serves parts of a file, as it does."""

    def __init__(self, days):
        self.files = {}
        for d, rows in days.items():
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(f"Pd{d:%d%m%y}.csv", "filler\n" * 3000)
                z.writestr(f"bc{d:%d%m%Y}.csv", HEAD + "".join(f"{s},{n},Name,{rec},,,{ex},,,{p}\n" for s, n, rec, ex, p in rows))
            self.files[f"{d:%d%m%y}"] = out.getvalue()

    def get(self, url, headers, timeout):
        body = self.files.get(url[-10:-4])
        r = type("R", (), {"status_code": 404 if body is None else 206, "content": b""})()
        if body:
            a, _, b = headers["Range"].removeprefix("bytes=").partition("-")
            r.content = body[-int(b):] if not a else body[int(a):int(b) + 1]
        return r


@pytest.fixture(autouse=True)
def fresh():
    actions._READ.clear()
    yield
    actions._READ.clear()


def test_the_last_list_before_the_day_decides():
    http = Archive({
        date(2024, 4, 30): [("EQ", "MOVED", "", "03/05/2024", "DIV - RS 1 PER SH"), ("EQ", "KEPT", "", "2024-05-03", "BONUS 1:2"),
                            ("GB", "BOND", "", "03/05/2024", "INTEREST"), ("BE", "GONE", "03/05/2024", "", "MERGER")],
        date(2024, 5, 2): [("EQ", "KEPT", "", "03/05/2024", "BONUS 1:2"), ("EQ", "MOVED", "", "06/05/2024", "DIV - RS 1 PER SH"),
                           ("BE", "GONE", "03/05/2024", "", "MERGER")],
        date(2024, 5, 3): [("EQ", "MOVED", "", "06/05/2024", "DIV - RS 1 PER SH")],
        date(2024, 5, 6): [("EQ", "LATER", "", "08/05/2024", "DIV - RS 1 PER SH")]})
    got, bad = actions.between(date(2024, 5, 1), date(2024, 5, 7), http)
    assert [(a.symbol, a.day, a.kind) for a in got] == [("GONE", date(2024, 5, 3), "MERGER"), ("KEPT", date(2024, 5, 3), "BONUS"),
                                                       ("MOVED", date(2024, 5, 6), "DIVIDEND")]
    assert not bad


def test_a_day_that_cannot_be_read_is_told_and_asked_again():
    class Down:
        def get(self, *a, **k):
            return type("R", (), {"status_code": 503})()
    actions.time.sleep, was = lambda n: None, actions.time.sleep
    try:
        assert actions.between(date(2024, 5, 2), date(2024, 5, 3), Down())[1] == [date(2024, 5, 2), date(2024, 5, 3)]
    finally:
        actions.time.sleep = was
    http = Archive({date(2024, 5, 2): [("EQ", "A", "", "02/05/2024", "BONUS 1:1")]})
    assert len(actions.between(date(2024, 5, 2), date(2024, 5, 3), http)[0]) == 1


def test_a_symbol_is_followed_to_its_present_name():
    name = actions.now_called([(date(2020, 1, 1), "A", "B"), (date(2022, 1, 1), "B", "C"), (date(2023, 1, 1), "D", "A")])
    assert (name("A", date(2019, 1, 1)), name("B", date(2021, 1, 1)), name("B", date(2022, 6, 1)), name("A", date(2023, 6, 1))) == ("C", "C", "B", "A")


def test_a_day_that_was_moved_counts_once():
    def a(day, kind, value, said):
        return actions.Action("X", date(2023, 9, day), kind, D(value), said)
    was, now = a(5, "BONUS", 2, "BONUS 2:1"), a(15, "BONUS", 2, "BONUS 2:1")
    assert actions._kept([was, now]) == [now]
    assert actions._kept([a(5, "SPLIT", 10, "FVSPLT"), a(15, "SPLIT", 10, "FV SPLT")])[0].day.day == 15
    assert len(actions._kept([a(1, "DIVIDEND", 1, "DIV - RE 1"), a(4, "DIVIDEND", 1, "DIV - RE 1")])) == 1
    assert len(actions._kept([a(1, "DIVIDEND", 1, "INTDIV - RE 1"), a(4, "DIVIDEND", 1, "AGM/DIV - RE 1")])) == 2
    assert len(actions._kept([a(1, "DIVIDEND", 1, "DIV - RE 1"), a(14, "DIVIDEND", 1, "DIV - RE 1")])) == 2


def test_a_trust_s_sum_without_the_rupee_sign():
    assert actions.read_purpose("X", date(2024, 1, 1), "DISTRIBUTION - 3.35", True)[0].value == D("3.35")


def test_a_dividend_is_written_as_a_price():
    from types import SimpleNamespace as N

    from views.actions import _terms
    assert [_terms(N(terms=t, note="n")) for t in ("₹6.5 a share", "₹5 a share", "₹5.25 a share", "1 for 2", "")] == \
        ["₹6.50 a share", "₹5 a share", "₹5.25 a share", "1 for 2", "n"]
