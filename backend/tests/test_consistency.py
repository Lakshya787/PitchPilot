from datetime import date

import pytest

from app.schemas.analysis import Claim, ConsistencyIssue, SlideAnalysis
from app.services.consistency import find_issues
from app.services.normalize import metric_key, parse_period


def number(slide, metric, value, unit=None, period=None, quote=None) -> Claim:
    return Claim(
        metric=metric,
        value={"kind": "number", "number": value},
        unit=unit,
        period=period,
        slide=slide,
        quote=quote or str(value),
    )


def dated(slide: int, metric: str, start: str, end: str) -> Claim:
    value = {"kind": "date", "start": start, "end": end}
    return Claim(metric=metric, value=value, slide=slide, quote=start)


def check(*claims: Claim) -> list[ConsistencyIssue]:
    slides = {}
    for claim in claims:
        slides.setdefault(claim.slide, []).append(claim)
    return find_issues(
        [
            SlideAnalysis(
                slide=slide,
                title="",
                key_points=[],
                chart_descriptions=[],
                claims=claims,
            )
            for slide, claims in slides.items()
        ]
    )


def test_conflicting_numbers() -> None:
    [issue] = check(
        number(3, "active users", 12000, "users"),
        number(5, "Active users", 12000, "users"),
        number(8, "active users", 15000, "users"),
    )
    assert issue.slides == [3, 5, 8]
    assert issue.message == (
        "“Active users” is 12,000 on slides 3 and 5 and 15,000 on slide 8."
    )
    assert [claim.slide for claim in issue.claims] == [3, 5, 8]


def test_conflicting_dates() -> None:
    [issue] = check(
        dated(1, "launch date in Europe", "2027-07-01", "2027-09-30"),
        dated(4, "European launch", "2028-01-01", "2028-03-31"),
    )
    assert issue.kind == "date"
    assert issue.message.endswith("is Q3 2027 on slide 1 and Q1 2028 on slide 4.")


def test_overlapping_dates_agree() -> None:
    assert not check(
        dated(1, "Europe launch", "2027-07-01", "2027-09-30"),
        dated(4, "Europe launch", "2027-08-01", "2027-08-31"),
    )


def test_periods_are_compared_separately() -> None:
    [issue] = check(
        number(1, "Revenue", 400000, "USD", "2024"),
        number(1, "Revenue", 800000, "USD", "2025"),
        number(1, "Revenue", 1200000, "USD", "2026"),
        number(6, "Revenue for 2025", 900000, "$"),
        number(7, "revenue", 1200000, "USD", "FY2026"),
        number(8, "revenue", 5000000, "USD"),
    )
    assert issue.message == "“Revenue” (2025) is $800,000 on slide 1 and $900,000 on slide 6."


@pytest.mark.parametrize(
    ("first", "second", "conflict"),
    [
        # Rounding
        ((1200000, "$1.2M"), (1234567, "$1,234,567"), False),
        ((40, "40%"), (40.4, "40.4%"), False),
        ((40, "40%"), (41, "41%"), True),
        ((10000, "10,000"), (12000, "12,000"), True),
        ((2000000, "$2M"), (2100000, "$2.1M"), True),
        ((0, "0"), (5, "5"), True),
        # Bounds
        ((10000, "over 10,000 users"), (12400, "12,400"), False),
        ((10000, "10k+ users"), (12400, "12,400"), False),
        ((10000, "10,000+"), (9000, "9,000"), True),
        ((50, "up to 50%"), (30, "30%"), False),
        ((50, "less than 50"), (60, "60"), True),
        ((500, "Over 90 cities and 500 customers"), (700, "700"), True),
        ((40, "growing 40% year over year"), (50, "50%"), True),
    ],
)
def test_when_numbers_agree(first, second, conflict: bool) -> None:
    issues = check(
        number(1, "metric", first[0], quote=first[1]),
        number(2, "metric", second[0], quote=second[1]),
    )
    assert bool(issues) == conflict


@pytest.mark.parametrize(
    ("first", "second", "conflict"),
    [
        ((1, "year"), (12, "months"), False),
        ((1, "year"), (18, "months"), True),
        ((90, "minutes"), (1.5, "hours"), False),
        ((100, "USD"), (90, "EUR"), False),
        ((100, "USD"), (40, "%"), False),
        ((100, None), (200, "USD"), True),
        ((100, "users"), (200, "active users"), True),
        ((10, "USD/month"), (120, "USD/year"), False),
        ((10, "GB"), (2, "TB"), False),
    ],
)
def test_units(first, second, conflict: bool) -> None:
    issues = check(number(1, "metric", *first), number(2, "metric", *second))
    assert bool(issues) == conflict


def test_name_without_words_is_not_compared() -> None:
    assert not check(number(1, "%", 1), number(2, "$", 2))


def test_one_slide_does_not_contradict_itself() -> None:
    tiers = [number(2, "price", 10, "USD"), number(2, "price", 50, "USD")]
    assert not check(*tiers)
    assert not check(*tiers, number(7, "price", 50, "USD"))
    assert check(*tiers, number(7, "price", 60, "USD"))


@pytest.mark.parametrize(
    "names",
    [
        # All seen in real answers about the same slides
        ["raising", "Raising", "fundraising amount", "fundraising target"],
        ["Europe launch", "launch date in Europe", "European launch"],
        ["user growth", "user growth rate"],
        ["active users growth", "active users year-over-year growth"],
        ["Revenue", "Revenue for 2024", "2024 revenue"],
        ["ARR", "Annual Recurring Revenue"],
        ["TAM", "total addressable market"],
        ["number of customers", "Total customers", "clients"],
    ],
)
def test_same_metric(names: list[str]) -> None:
    assert len({metric_key(name)[0] for name in names}) == 1


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("active users", "registered users"),
        ("active users", "active users growth"),
        ("revenue", "revenue target"),
        ("raising", "raised to date"),
        ("gross margin", "net margin"),
        ("TAM", "SAM"),
        ("MRR", "ARR"),
    ],
)
def test_different_metrics(first: str, second: str) -> None:
    assert metric_key(first)[0] != metric_key(second)[0]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2025", (date(2025, 1, 1), date(2025, 12, 31))),
        ("FY2025", (date(2025, 1, 1), date(2025, 12, 31))),
        ("FY'25", (date(2025, 1, 1), date(2025, 12, 31))),
        ("2025E", (date(2025, 1, 1), date(2025, 12, 31))),
        ("2025 (projected)", (date(2025, 1, 1), date(2025, 12, 31))),
        ("Q1 2024", (date(2024, 1, 1), date(2024, 3, 31))),
        ("2024 H2", (date(2024, 7, 1), date(2024, 12, 31))),
        ("in February 2024", (date(2024, 2, 1), date(2024, 2, 29))),
        ("2024–2026", (date(2024, 1, 1), date(2026, 12, 31))),
        ("Year-over-year", "year over year"),
        ("YoY", "year over year"),
        ("today", None),
        (None, None),
        ("last 30 days", "last 30 days"),
    ],
)
def test_parse_period(text: str | None, expected) -> None:
    assert parse_period(text) == expected


def test_period_in_the_metric_name() -> None:
    year = (date(2024, 1, 1), date(2024, 12, 31))
    assert metric_key("Revenue for 2024")[1] == year
    assert metric_key("Q3 2025 revenue")[1] == (date(2025, 7, 1), date(2025, 9, 30))
    assert metric_key("user growth YoY")[1] == "year over year"
