"""Puts metric names, units and periods in a common form, so claims can be matched.

When in doubt, two names stay different: a missed match is better than an issue
about two unrelated numbers.
"""

import re
from calendar import monthrange
from datetime import date
from decimal import Decimal

# A date range, or the wording if it isn't one, such as "year over year"
Period = tuple[date, date] | str

_PHRASES = {
    r"annual(ized)? recurring revenue": "arr",
    r"monthly recurring revenue": "mrr",
    r"monthly active users?": "mau",
    r"daily active users?": "dau",
    r"total addressable market": "tam",
    r"service?able (addressable|available) market": "sam",
    r"service?able obtainable market": "som",
    r"customer acquisition costs?": "cac",
    r"(customer )?life ?time value": "ltv",
    r"gross merchandise (value|volume)": "gmv",
}
_SYNONYMS = {
    "raising": "raise",
    "fundraise": "raise",
    "fundraising": "raise",
    "launching": "launch",
    "launches": "launch",
    "european": "europe",
    "clients": "customer",
    "client": "customer",
}
_FILLER = set(
    "a an the of in for to on by at our we is are total overall number count amount "
    "value size rate date current currently".split()
)
# "Fundraising target" and "raising" are the same ask
_RAISE_FILLER = {"target", "goal", "round", "ask"}

_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_YEAR = r"(?:fy|cy)?\s*'?(?P<year>(?:20)?\d\d)"
_FULL_YEAR = r"(?:fy\s*'?(?:20)?\d\d|20\d\d)"
_PERIODS = [
    re.compile(pattern)
    for pattern in (
        r"(?:fy|cy)\s*'?(?P<year>(?:20)?\d\d)|(?P<year2>20\d\d)",
        rf"(?P<part>[qh])(?P<index>[1-4])\s*{_YEAR}",
        r"(?P<year>20\d\d)\s*(?P<part>[qh])(?P<index>[1-4])",
        rf"(?P<month>{'|'.join(_MONTHS)})[a-z]*\.?\s*(?P<year>20\d\d)",
    )
]
_COMPARISONS = {
    r"year (over|on) year|yoy|y/y": "year over year",
    r"month (over|on) month|mom|m/m": "month over month",
    r"quarter (over|on) quarter|qoq|q/q": "quarter over quarter",
}
_PERIOD_FILLER = (
    r"\b(in|for|during|as of|projected|projection|forecast|expected|estimated"
    r"|actual|calendar year)\b|[()]|(?<=\d)[ea]\b"
)
_NOW = {"", "now", "today", "current", "currently", "to date", "present"}

_CURRENCIES = {
    "$": "usd", "us$": "usd", "usd": "usd", "dollar": "usd", "dollars": "usd",
    "us dollars": "usd", "€": "eur", "eur": "eur", "euro": "eur", "euros": "eur",
    "£": "gbp", "gbp": "gbp", "₹": "inr", "inr": "inr", "rs": "inr",
    "rupees": "inr",
}  # fmt: skip
CURRENCY_SYMBOLS = {"usd": "$", "eur": "€", "gbp": "£", "inr": "₹"}
_PERCENT = {"%", "percent", "pct", "percentage"}
_MULTIPLE = {"x", "×", "times"}
# Months and days don't convert exactly, so they stay separate
_TIME = {
    "year": ("months", 12), "month": ("months", 1),
    "week": ("minutes", 10080), "day": ("minutes", 1440),
    "hour": ("minutes", 60), "hr": ("minutes", 60),
    "minute": ("minutes", 1), "min": ("minutes", 1),
}  # fmt: skip


def metric_key(metric: str) -> tuple[frozenset[str], Period | None]:
    """The words that identify a metric, and the period if the name includes one."""
    name = " ".join(re.sub(r"[-–—_]", " ", metric.casefold()).split())
    name, period = _split_period(name)
    for pattern, short in _PHRASES.items():
        name = re.sub(rf"\b{pattern}\b", short, name)
    words = {_word(word) for word in re.findall(r"[^\W_]+", name)}
    key = words - _FILLER
    if "raise" in key:
        key -= _RAISE_FILLER
    # A name made of filler only, such as "total", still has to match itself
    return frozenset(key or words), period


def _word(word: str) -> str:
    if word in _SYNONYMS:
        return _SYNONYMS[word]
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _split_period(name: str) -> tuple[str, Period | None]:
    for pattern, period in _COMPARISONS.items():
        rest, found = re.subn(rf"\b({pattern})\b", " ", name)
        if found:
            return rest, period
    # "revenue for 2024", "q3 2025 revenue"
    part = rf"(?:[qh][1-4]\s*)?{_FULL_YEAR}"
    match = re.search(rf"^{part}\b|\b(?:(?:in|for)\s+)?({part})$", name)
    if match and (period := parse_period(match[0])):
        return name[: match.start()] + name[match.end() :], period
    return name, None


def parse_period(text: str | None) -> Period | None:
    """A date range where possible, so "2025" and "FY2025" are equal.

    Fiscal years are taken as calendar years. None means no period, or now.
    """
    if text is None:
        return None
    text = re.sub(r"[–—]", "-", text.casefold())
    text = re.sub(_PERIOD_FILLER, " ", text)
    text = " ".join(text.split())
    if text in _NOW:
        return None
    for pattern, period in _COMPARISONS.items():
        if re.fullmatch(pattern, text.replace("-", " ")):
            return period
    if single := _single_period(text):
        return single
    ends = [_single_period(end.strip()) for end in re.split(r"-|\bto\b", text)]
    if len(ends) == 2 and ends[0] and ends[1]:
        return ends[0][0], ends[1][1]
    return text


def _single_period(text: str) -> tuple[date, date] | None:
    for pattern in _PERIODS:
        match = pattern.fullmatch(text)
        if match is None:
            continue
        found = match.groupdict()
        year = int(found.get("year") or found.get("year2"))
        year += 2000 if year < 100 else 0
        if found.get("month"):
            first = last = _MONTHS.index(found["month"]) + 1
        elif found.get("part"):
            length = 3 if found["part"] == "q" else 6
            last = int(found["index"]) * length
            first = last - length + 1
            if last > 12:
                return None
        else:
            first, last = 1, 12
        return date(year, first, 1), date(year, last, monthrange(year, last)[1])
    return None


def normalize_unit(unit: str | None) -> tuple[str | None, Decimal]:
    """What a unit measures, and the factor that converts a value to it."""
    if unit is None or not (name := " ".join(unit.casefold().split())):
        return None, Decimal(1)
    if name in _CURRENCIES:
        return _CURRENCIES[name], Decimal(1)
    if name in _PERCENT:
        return "%", Decimal(1)
    if name in _MULTIPLE:
        return "x", Decimal(1)
    word = _word(name)
    if word in _TIME:
        base, factor = _TIME[word]
        return base, Decimal(factor)
    return " ".join(_word(part) for part in name.split()), Decimal(1)


def same_unit(first: str | None, second: str | None) -> bool:
    """Whether two normalized units can be compared."""
    if first is None or second is None or first == second:
        return True
    known = {*_CURRENCIES.values(), "%", "x", "months", "minutes"}
    if first in known or second in known:
        return False
    # "users" and "active users", but not "requests" and "requests/day"
    words = set(first.split()), set(second.split())
    is_rate = any("/" in unit or "per" in unit.split() for unit in (first, second))
    return not is_rate and (words[0] <= words[1] or words[1] <= words[0])
