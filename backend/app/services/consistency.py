"""Finds claims that contradict each other across slides.

The model only extracted the claims. The comparison is plain Python, so the same
claims always give the same issues.
"""

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import combinations

from app.schemas.analysis import Claim, ConsistencyIssue, DateValue, SlideAnalysis
from app.services.normalize import (
    CURRENCY_SYMBOLS,
    Period,
    metric_key,
    normalize_unit,
    parse_period,
    same_unit,
)

# "$1.2M" and "$1,234,567" agree, but rounding can't explain a larger gap
MAX_ROUNDING = Decimal("0.03")

_SCALES = {
    "k": 3, "thousand": 3, "m": 6, "mm": 6, "mn": 6, "million": 6,
    "b": 9, "bn": 9, "billion": 9, "t": 12, "trillion": 12,
}  # fmt: skip
_NUMBER = re.compile(
    r"(?:(?P<low>\b(?:over|more than|at least|above)|>|≥)"
    r"|(?P<high>\b(?:up to|under|less than|fewer than|below|at most)|<|≤))?"
    r"\s*(?:us)?[$€£₹]?\s*(?P<number>\d[\d,]*(?:\.\d+)?)"
    rf"\s*(?P<scale>(?:{'|'.join(sorted(_SCALES, key=len, reverse=True))})\b)?"
    r"\s*%?(?P<plus>\s*\+)?"
)


@dataclass(frozen=True)
class _Entry:
    claim: Claim
    unit: str | None
    # Converted to the unit. Unused for dates.
    number: Decimal = Decimal(0)
    # Half of the last digit shown
    rounding: Decimal = Decimal(0)
    # "low" for "over 10,000", "high" for "up to 10,000"
    bound: str | None = None


def find_issues(slides: list[SlideAnalysis]) -> list[ConsistencyIssue]:
    """Compare claims about the same metric and period on different slides."""
    groups: dict[tuple, list[_Entry]] = defaultdict(list)
    for slide in slides:
        for claim in slide.claims:
            groups[_group(claim)].append(_entry(claim))

    issues = []
    for (_, words, period), entries in groups.items():
        # A name without any words, such as "%", doesn't identify a metric
        conflicting = _conflicting(entries) if words else []
        if conflicting:
            issues.append(_issue(conflicting, period))
    return sorted(issues, key=lambda issue: issue.slides)


def _group(claim: Claim) -> tuple[str, frozenset[str], Period | None]:
    words, period_in_name = metric_key(claim.metric)
    # For a date, the date itself is what gets compared
    period = None
    if claim.value.kind == "number":
        period = parse_period(claim.period) or period_in_name
    return claim.value.kind, words, period


def _entry(claim: Claim) -> _Entry:
    unit, factor = normalize_unit(claim.unit)
    if claim.value.kind == "date":
        return _Entry(claim, unit=None)
    number = claim.value.number
    return _Entry(
        claim,
        unit,
        number * factor,
        _last_digit(number) / 2 * factor,
        _bound(claim.quote, number),
    )


def _conflicting(entries: list[_Entry]) -> list[_Entry]:
    """The entries on slides that disagree with another slide.

    A slide can give several values for one metric, such as price tiers. Two slides
    only disagree if none of their values agree.
    """
    by_slide: dict[int, list[_Entry]] = defaultdict(list)
    for entry in entries:
        by_slide[entry.claim.slide].append(entry)

    found = set()
    for first, second in combinations(sorted(by_slide), 2):
        pairs = [
            (a, b)
            for a in by_slide[first]
            for b in by_slide[second]
            if same_unit(a.unit, b.unit)
        ]
        if pairs and not any(_agree(a, b) for a, b in pairs):
            found.update(id(entry) for pair in pairs for entry in pair)
    return [entry for entry in entries if id(entry) in found]


def _agree(a: _Entry, b: _Entry) -> bool:
    if a.claim.value.kind == "date":
        first, second = a.claim.value, b.claim.value
        return first.start <= second.end and second.start <= first.end
    if a.number == b.number:
        return True
    if a.bound or b.bound:
        low, high = sorted((a, b), key=lambda entry: entry.number)
        return low.bound == "low" or high.bound == "high"
    gap = abs(a.number - b.number)
    larger = max(abs(a.number), abs(b.number))
    return gap <= max(a.rounding, b.rounding) and gap <= larger * MAX_ROUNDING


def _last_digit(number: Decimal) -> Decimal:
    """The place of the last digit shown: 100,000 for 1,200,000 and 0.1 for 4.5."""
    if number == 0:
        return Decimal(1)
    exponent = number.normalize().as_tuple().exponent
    # 40 is exact, while 40,000 may be rounded
    if exponent > 0 and abs(number) < 1000:
        exponent = 0
    return Decimal(10) ** exponent


def _bound(quote: str, number: Decimal) -> str | None:
    for match in _NUMBER.finditer(quote.casefold()):
        value = Decimal(match["number"].replace(",", ""))
        value *= Decimal(10) ** _SCALES.get(match["scale"], 0)
        if value == number:
            if match["low"] or match["plus"]:
                return "low"
            return "high" if match["high"] else None
    return None


def _issue(entries: list[_Entry], period: Period | None) -> ConsistencyIssue:
    claims = sorted((entry.claim for entry in entries), key=lambda claim: claim.slide)
    metric = claims[0].metric
    slides_by_value: dict[str, list[int]] = {}
    for claim in claims:
        slides = slides_by_value.setdefault(_format(claim), [])
        if claim.slide not in slides:
            slides.append(claim.slide)
    values = [
        f"{value} on {'slide' if len(slides) == 1 else 'slides'} {_join(slides)}"
        for value, slides in slides_by_value.items()
    ]
    label = _format_range(*period) if isinstance(period, tuple) else period
    # Don't say "Revenue for 2024 (2024)"
    suffix = f" ({label})" if label and metric_key(metric)[1] is None else ""
    return ConsistencyIssue(
        kind=claims[0].value.kind,
        metric=metric,
        slides=sorted({claim.slide for claim in claims}),
        message=f"“{metric[:1].upper()}{metric[1:]}”{suffix} is {_join(values)}.",
        claims=claims,
    )


def _format(claim: Claim) -> str:
    value = claim.value
    if isinstance(value, DateValue):
        return _format_range(value.start, value.end)
    number = f"{value.number:,f}"
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    unit, _ = normalize_unit(claim.unit)
    if unit in CURRENCY_SYMBOLS:
        sign = "-" if value.number < 0 else ""
        return f"{sign}{CURRENCY_SYMBOLS[unit]}{number.lstrip('-')}"
    if unit in ("%", "x"):
        return number + unit
    # "Active users is 12,000 users" says it twice
    if unit is None or set(unit.split()) <= metric_key(claim.metric)[0]:
        return number
    return f"{number} {claim.unit}"


def _format_range(start: date, end: date) -> str:
    if start == end:
        return start.isoformat()
    after = end + timedelta(days=1)
    if start.day == after.day == 1:
        months = (after.year - start.year) * 12 + after.month - start.month
        if months == 12 and start.month == 1:
            return str(start.year)
        if months == 6 and start.month in (1, 7):
            return f"H{start.month // 6 + 1} {start.year}"
        if months == 3 and start.month % 3 == 1:
            return f"Q{start.month // 3 + 1} {start.year}"
        if months == 1:
            return f"{start:%B} {start.year}"
        if start.month == after.month == 1:
            return f"{start.year}–{end.year}"
    return f"{start.isoformat()} to {end.isoformat()}"


def _join(items: list) -> str:
    items = [str(item) for item in items]
    if len(items) < 3:
        return " and ".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"
