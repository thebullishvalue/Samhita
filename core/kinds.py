"""What kind of thing a holding is: a company, or a fund, and of what."""

from __future__ import annotations

import re

from core import tax

COMPANY, BROAD, THEME, ABROAD, METAL, DEBT = KINDS = ("Single companies", "Broad market funds", "Sector and theme funds", "Overseas funds", "Gold and silver", "Debt and cash funds")

_FROM = re.compile(r"\b(nifty|bse|sensex|s\s?&\s?p|nasdaq|nyse|hang\s?seng|cpse|bharat|gold|silver)", re.I)
_PLAIN = re.compile(r"\betfs?\b|\bbees\b|\bfund\b|\bexchange traded\b|\bindex\b|\btotal returns?\b|\btri\b|\bgrowth\b|\bplan\b|\bdirect\b|\bregular\b|\boption\b|[()\[\]]|\s-\s", re.I)
_BROAD = re.compile(r"(nifty|bse)?\s*(sensex(\s*next\s*\d+)?|(next\s*)?(50|100|150|200|500)|(large\s?)?mid\s?cap(\s*select)?(\s*\d+)?|small\s?cap(\s*\d+)?|micro\s?cap(\s*\d+)?|total market|multi\s?cap.*)"
                    r"(\s*equal weight)?", re.I)
_METAL = re.compile(r"\bgold|\bsilver|commodit", re.I)


def follows(name: str, index: str = "") -> str:
    """The index a fund follows, in few words; its own name when that cannot be told."""
    for said in (name, index):
        if m := _FROM.search(said):
            out = re.sub(r"(?i)(nifty)(\d)", r"\1 \2", _PLAIN.sub(" ", said[m.start():]))
            out = re.sub(r"(?i)^(s\s?&\s?p\s+)?bse\s+(?=sensex)", "", " ".join(out.split()).strip(" -"))
            return out[:1].upper() + out[1:]
    return name


def kind_of(name: str, isin: str = "", index: str = "", chosen: str = "") -> str:
    cls = tax.class_of(name, isin, index, chosen)
    if tax.is_company(name, isin, index):
        return COMPANY
    if cls == "DEBT":
        return DEBT
    if cls == "OTHER":
        return METAL if _METAL.search(f"{name} {index}") else ABROAD
    return BROAD if _BROAD.fullmatch(follows(name, index)) else THEME
