"""What the money is made of, and how much rides on any one thing. It states what is so, and advises nothing."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from core import tax
from core.engine import ZERO
from core.ledger import Holding

COMPANY, BROAD, THEME, ABROAD, METAL, DEBT = KINDS = ("Single companies", "Broad market funds", "Sector and theme funds", "Overseas funds", "Gold and silver", "Debt and cash funds")

_FROM = re.compile(r"\b(nifty|bse|sensex|s\s?&\s?p|nasdaq|nyse|hang\s?seng|cpse|bharat|gold|silver)", re.I)
_PLAIN = re.compile(r"\betfs?\b|\bbees\b|\bfund\b|\bexchange traded\b|\bindex\b|\btotal returns?\b|\btri\b|\bgrowth\b|\bplan\b|\bdirect\b|\bregular\b|\boption\b|[()\[\]]|\s-\s", re.I)
_BROAD = re.compile(r"(nifty|bse)?\s*(sensex(\s*next\s*\d+)?|(next\s*)?(50|100|150|200|500)|(large\s?)?mid\s?cap(\s*select)?(\s*\d+)?|small\s?cap(\s*\d+)?|micro\s?cap(\s*\d+)?|total market|multi\s?cap.*)"
                    r"(\s*equal weight)?", re.I)
_METAL = re.compile(r"\bgold|\bsilver|commodit", re.I)


def follows(name: str, index: str = "") -> str:
    """The index a fund follows, in few words, so that two funds of one index are seen to be alike; its own name when that cannot be told."""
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


@dataclass
class Part:
    """One line: a kind, a portfolio or a holding, and what it is of the whole."""
    name: str
    value: Decimal = ZERO
    cost: Decimal = ZERO
    asset: int = 0
    symbol: str = ""
    inside: list["Part"] = field(default_factory=list)

    def of(self, value: Decimal, cost: Decimal) -> tuple[float, float]:
        """Its part of what everything is worth, and of what everything cost, in per cent."""
        return float(self.value / value * 100) if value else 0.0, float(self.cost / cost * 100) if cost else 0.0


def gather(lines: list[tuple[str, Holding]]) -> list[Part]:
    """(what it stands under, holding) → the parts, largest first, each with its holdings inside."""
    out: dict[str, Part] = {}
    for under, h in lines:
        p = out.setdefault(under, Part(under))
        p.value, p.cost = p.value + h.value, p.cost + h.cost
        p.inside.append(Part(h.name, h.value, h.cost, h.asset, h.symbol))
    for p in out.values():
        p.inside.sort(key=lambda x: -x.value)
    return sorted(out.values(), key=lambda p: -p.value)


def whole(parts: list[float]) -> list[int]:
    """Per cents in whole numbers that still add up: those cut the most are raised."""
    out = [int(p) for p in parts]
    for i in sorted(range(len(parts)), key=lambda i: out[i] - parts[i])[:round(sum(parts)) - sum(out)]:
        out[i] += 1
    return out


def alike(held: list[Holding], index: dict[int, str]) -> list[tuple[str, list[Holding]]]:
    """Indices followed by more than one fund held, by how much is in them. ``index``: fund → what it follows."""
    out = defaultdict(list)
    for h in held:
        if h.asset in index:
            out[" ".join(re.findall(r"\w+", index[h.asset].casefold()))].append(h)
    some = [(index[hs[0].asset], sorted(hs, key=lambda h: -h.value)) for hs in out.values() if len(hs) > 1]
    return sorted(some, key=lambda x: -sum(h.value for h in x[1]))
