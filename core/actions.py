"""Corporate actions as the NSE itself published them: dividends, bonuses, splits, and notice of what must be entered by hand.

Each trading day's archive lists the actions whose shares trade *ex* on that day or soon after. An action counts when the last list before
its ex-date still has it, or that day's own: what was only announced may have moved since. The archive is a large zip; its list alone is
fetched, by asking for that part of the file.
"""

from __future__ import annotations

import csv
import io
import re
import struct
import sys
import threading
import time
import zlib
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

import requests

_URL = "https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR{:%d%m%y}.zip"
_AGENT = {"User-Agent": "Mozilla/5.0"}
#: The archive's first year.
FIRST = date(2010, 1, 4)
_SERIES = {"EQ", "BE", "BZ", "SM", "ST", "RR", "IV"}
_local = threading.local()


@dataclass(frozen=True)
class Action:
    symbol: str
    day: date                           # the ex-date: who held at the end of the day before has it
    kind: str                           # DIVIDEND, DISTRIBUTION, BONUS, SPLIT; with a question mark, one whose figures are not given
    value: Decimal = Decimal(0)         # rupees a share; new shares for each one held
    said: str = ""                      # the exchange's words
    terms: str = ""                     # "1:2", "10 to 1"
    other: str = ""                     # the new share of a merger or demerger that a person has entered
    kept: Decimal | None = None         # and the part of the cost that stays with the old one, 0 to 1


_NUMBER = r"(\d+(?:\.\d+)?|\.\d+)"
_BONUS = re.compile(r"\bBONUS\s*-?\s*(\d+)\s*:\s*(\d+)")
_SPLIT = re.compile(r"\b(?:FV\s*SPLT|FVSPLT|FV\s*SPLIT|SPLIT|SPLT|SUB\s*-?DIVISION|CNSLDATN|CONSOLIDATION)\D*?" + _NUMBER + r"\D+?" + _NUMBER)
#: What the list gives no figures for, or what depends on whether the holder took part.
BY_HAND = {"DEMERGER": "Demerger", "MERGER": "Merger", "SCHEME": "Scheme of arrangement", "CAPITAL REDUCTION": "Capital reduction", "RIGHTS": "Rights",
           "BUYBACK": "Buyback", "DELISTING": "Delisting", "DIVIDEND?": "Dividend, amount not given", "SPLIT?": "Split, ratio not given",
           "DISTRIBUTION?": "Distribution, amount not given"}
_WORDS = (("DEMERGER", r"DE-?MERG|SPIN"), ("MERGER", r"(?<!DE)(?<!DE-)MERGER|AMALG"), ("RIGHTS", r"\bRI?GHTS"), ("BUYBACK", r"BUY\s*-?BACK"),
            ("CAPITAL REDUCTION", r"CAP(?:ITAL)?\s*RED|REDUCTION"), ("SCHEME", r"SCHEME|ARRANG"),
            ("DELISTING", r"DELIST|LIQUIDAT|NCLT"))


def _dividends(text: str) -> Decimal | None:
    """The rupees a share in words such as ``AGM/DIV-RS 5/SPLDIV-RS 2 PER SH``, all of them added. None when no sum is given."""
    total, found = Decimal(0), False
    marks = [m for m in re.finditer(r"SPL?\s*DI?V|INT\s*DIV|DIV", text)]
    for m, after in zip(marks, [*marks[1:], None]):
        part = text[m.end():after.start() if after else None]
        part = re.split(r"BONUS|FV\s*SP|RIGHTS|RGHTS|BUY", part)[0]
        if "%" in part:
            return None
        sums = re.findall(r"(?:R[SE]\s*[.\-]*\s*|^\W*|&\W*|\+\W*)" + _NUMBER, part)
        for x in sums:
            total, found = total + Decimal(x), True
    return total if found and total > 0 else None


def read_purpose(symbol: str, day: date, said: str, trust: bool = False) -> list[Action]:
    """What the exchange's words mean. Meetings mean nothing for the record. ``trust``: a REIT or InvIT, whose payments are interest, dividend
    and capital together; the list seldom says in what parts."""
    said = " ".join(said.split())
    text = said.upper().replace("DIVIDEND", "DIV").replace("DIVR", "DIV R")
    out = []
    if m := _BONUS.search(text):
        new, old = int(m[1]), int(m[2])
        if new and old:
            out.append(Action(symbol, day, "BONUS", Decimal(new) / old, said, f"{new}:{old}"))
    if m := _SPLIT.search(text):
        a, b = Decimal(m[1]), Decimal(m[2])
        if a and b and a != b:
            out.append(Action(symbol, day, "SPLIT", a / b, said, f"{a} to {b}"))
    elif re.search(r"\bFV\s*SPL?I?T|FVSPLT|\bCO?NSL?O?L?I?DA", text):
        out.append(Action(symbol, day, "SPLIT?", said=said))
    if trust and re.search(r"DI?ST|DIV|INT\b|RET\s*CAP", text) and "RIGHTS" not in text:
        each = sum(map(Decimal, re.findall(r"R[SE]\W*" + _NUMBER, text) or re.findall(_NUMBER + r"(?= PE?R)", text)
                              or re.findall(r"- ?" + _NUMBER + "$", text)), Decimal(0))
        out.append(Action(symbol, day, "DISTRIBUTION" if each else "DISTRIBUTION?", each, said))
    elif "DIV" in text or "SPDV" in text:
        each = _dividends(text.replace("SPDV", "SPLDIV"))
        if len(said) >= 25 and said[-1].isdigit() and "SP" in text:     # the list cuts long words off, perhaps inside the last figure
            each = None
        out.append(Action(symbol, day, "DIVIDEND" if each else "DIVIDEND?", each or Decimal(0), said))
    if not out or re.search(r"MERG|RI?GHTS", text):
        out += [Action(symbol, day, name, said=said) for name, words in _WORDS if re.search(words, text)][:2]
    return out


def _get(url: str, part: str, http=None):
    session = http or getattr(_local, "session", None)
    if session is None:
        session = _local.session = requests.Session()
    for n in range(3):
        try:
            r = session.get(url, headers={**_AGENT, "Range": f"bytes={part}"}, timeout=(8, 20))
            if r.status_code in (200, 206, 404):
                return r
        except requests.RequestException:
            pass
        time.sleep(n)
    return None


def _list_of(d: date, http=None) -> bytes | None:
    """The day's list of actions as the exchange wrote it: empty when there was no session, None when it could not be read."""
    url = _URL.format(d)
    r = _get(url, "-4096", http)
    if r is None:
        return None
    if r.status_code == 404:
        return b""
    try:
        tail = r.content
        end = tail.rfind(b"PK\x05\x06")
        size = struct.unpack("<I", tail[end + 12:end + 16])[0]
        index, at = tail[end - size:end], 0
        while end > size and at < len(index):
            method = struct.unpack("<H", index[at + 10:at + 12])[0]
            packed = struct.unpack("<I", index[at + 20:at + 24])[0]
            name, extra, note = struct.unpack("<HHH", index[at + 28:at + 34])
            start = struct.unpack("<I", index[at + 42:at + 46])[0]
            if index[at + 46:at + 48].lower() == b"bc":
                got = _get(url, f"{start}-{start + packed + name + 1000}", http)
                if got is None:
                    return None
                if got.status_code == 200:              # the server sent the whole file
                    got = got.content[start:]
                else:
                    got = got.content
                a, b = struct.unpack("<HH", got[26:30])
                body = got[30 + a + b:30 + a + b + packed]
                return zlib.decompress(body, -15) if method == 8 else body
            at += 46 + name + extra + note
    except (struct.error, zlib.error):
        pass
    return None


def _day(text: str) -> date | None:
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y"):
        try:
            return datetime.strptime(text.strip(), f).date()
        except ValueError:
            continue
    return None


def read_list(d: date, data: bytes) -> list[tuple[str, date, str, bool]]:
    """Symbol, ex-date, the exchange's words, and whether it is a trust, for what falls on the list's day or in the week after it."""
    out: dict[tuple[str, date, str, bool], None] = {}
    rows = csv.DictReader(io.StringIO(data.decode("cp1252", "replace")))
    rows.fieldnames = [c.strip().upper() for c in rows.fieldnames or []]
    if not {"SERIES", "SYMBOL", "RECORD_DT", "EX_DT", "PURPOSE"} <= set(rows.fieldnames):
        return []
    for r in rows:
        series, symbol, said = ((r[k] or "").strip() for k in ("SERIES", "SYMBOL", "PURPOSE"))
        if series not in _SERIES or not symbol:
            continue
        said, trust = " ".join(said.split()), series in ("RR", "IV")
        ex, record = _day(r["EX_DT"] or ""), _day(r["RECORD_DT"] or "")
        day = ex or record              # a share that has stopped trading, as in a merger, has no ex-date
        if day and d <= day <= d + timedelta(days=9) and (
                got := read_purpose("", day, said, trust)) and (ex or any(a.kind in BY_HAND for a in got)):
            out[sys.intern(symbol), day, sys.intern(said), trust] = None
    return list(out)


#: A past day's list never changes, so each is read once in the life of the server.
_READ: dict[date, list[tuple[str, date, str, bool]]] = {}


def _lists(days: list[date], http, told: Callable[[float], None] | None) -> list[date]:
    """Read what has not been read yet. Returns the days that could not be."""
    want, bad = [d for d in days if d not in _READ], []
    with ThreadPoolExecutor(12) as pool:
        if len(want) > 12 and all(data is None for data in pool.map(lambda d: _list_of(d, http), want[:3])):
            return want                 # the exchange does not answer at all: the rest would only be waited for
        for n, (d, data) in enumerate(zip(want, pool.map(lambda d: _list_of(d, http), want)), 1):
            if data is None:
                bad.append(d)
            elif data or d < date.today() - timedelta(days=4):      # a recent day's may only not be out yet
                _READ[d] = read_list(d, data)
            if told and n % 40 == 0:
                told(n / len(want))
    return bad


def between(since: date, until: date, http=None, told: Callable[[float], None] | None = None) -> tuple[list[Action], list[date]]:
    """Every action in effect from ``since`` to ``until``, oldest first, and the days whose list could not be read."""
    since = max(since, FIRST)
    start = since - timedelta(days=8)
    days = [d for i in range((until - start).days + 1) if (d := start + timedelta(i)).weekday() < 5]
    bad = _lists(days, http, told)
    sessions = [d for d in days if _READ.get(d)]
    last: dict[tuple[str, date, str, bool], date] = {}
    for d in sessions:
        last.update(dict.fromkeys(_READ[d], d))
    out: dict[tuple, Action] = {}
    for (symbol, ex, said, trust), seen in last.items():
        if since <= ex and (ex > until or seen >= sessions[max(0, bisect_left(sessions, ex) - 1)]):
            for a in read_purpose(symbol, ex, said, trust):
                out[symbol, ex, a.kind, a.value] = a
    kept = _kept(sorted(out.values(), key=lambda a: (a.day, a.symbol, a.kind)))     # one moved past ``until`` has not happened yet
    return [a for a in kept if a.day <= until], [d for d in bad if d >= since]


#: What was found lately, by its first and last day: (when, the actions, the days that could not be read).
_FOUND: dict[tuple[date, date], tuple[float, list[Action], list[date]]] = {}
_FRESH = 6 * 3600                       # the exchange adds a day's list in the evening
#: The same for a look that some days were missing from: told again for a minute, not asked for again at every click.
_MISSED: dict[tuple[date, date], tuple[float, list[Action], list[date]]] = {}
_BUSY: set[tuple[date, date]] = set()


def unread(since: date, until: date) -> int:
    """How many days' lists would have to be fetched to look through this time."""
    start = max(since, FIRST) - timedelta(days=8)
    return sum(1 for i in range((until - start).days + 1) if (d := start + timedelta(i)).weekday() < 5 and d not in _READ)


def known(since: date, until: date) -> tuple[list[Action], list[date]] | None:
    """What ``look`` found not long ago, without asking anyone."""
    got = _FOUND.get((since, until))
    return got[1:] if got and time.monotonic() - got[0] < _FRESH else None


def look(since: date, until: date, http=None, told: Callable[[float], None] | None = None) -> tuple[list[Action], list[date]]:
    """``between``, remembered for a few hours; for a minute when some days could not be read."""
    if got := known(since, until):
        return got
    if (got := _MISSED.get((since, until))) and time.monotonic() - got[0] < 60:
        return got[1:]
    found, bad = between(since, until, http, told)
    if bad:
        _MISSED.clear()
        _MISSED[since, until] = time.monotonic(), found, bad
    else:
        if len(_FOUND) > 12:
            _FOUND.clear()
        _FOUND[since, until] = time.monotonic(), found, bad
    return found, bad


def again() -> None:
    """The reader asks for the missing days now."""
    _MISSED.clear()


def look_behind(since: date, until: date) -> None:
    """Look while the reader does something else, so that the number is there when they come."""
    key = since, until
    if key in _BUSY or known(since, until):
        return
    _BUSY.add(key)

    def work():
        try:
            look(since, until)
            time.sleep(60)              # a list that could not be read is not asked for at every click
        finally:
            _BUSY.discard(key)
    threading.Thread(target=work, daemon=True).start()


def _kept(found: list[Action]) -> list[Action]:
    """Less those whose day was moved: the list keeps the old day too. No company gives one bonus or split twice in a month, or pays the same
    dividend, in the same words, twice in ten days; so the later one counts."""
    out: list[Action] = []
    later: dict[tuple, date] = {}
    for a in reversed(found):
        whole = a.kind in ("BONUS", "SPLIT")
        key = a.symbol, a.kind, a.value, "" if whole else a.said
        if key in later and (later[key] - a.day).days <= (30 if whole else 10):
            continue
        later[key] = a.day
        out.append(a)
    return out[::-1]


# ── symbols that changed ─────────────────────────────────────────────────────────────────────────────────────────────
def renamed(http=requests) -> list[tuple[date, str, str]]:
    """Every change of symbol, oldest first: the day, the old one, the new."""
    try:
        r = http.get("https://nsearchives.nseindia.com/content/equities/symbolchange.csv", timeout=20, headers=_AGENT)
        r.raise_for_status()
    except requests.RequestException:
        return []
    out = []
    for row in csv.reader(io.StringIO(r.content.decode("cp1252", "replace"))):
        if len(row) >= 4 and (d := _day(row[-1])):
            out.append((d, row[-3].strip(), row[-2].strip()))
    return sorted(out)


def now_called(changes: list[tuple[date, str, str]]) -> Callable[[str, date], str]:
    """What a symbol of a past day is today."""
    by_old: dict[str, list[tuple[date, str]]] = defaultdict(list)
    for d, old, new in changes:
        by_old[old].append((d, new))

    def name(symbol: str, day: date) -> str:
        for _ in range(12):
            later = next(((d, new) for d, new in by_old.get(symbol, ()) if d > day), None)
            if later is None:
                break
            day, symbol = later
        return symbol
    return name
