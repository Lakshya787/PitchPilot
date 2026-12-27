from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.analysis import Claim


def claim(value: dict, quote: str) -> Claim:
    data = {"metric": "revenue", "value": value, "slide": 3, "quote": quote}
    return Claim.model_validate(data)


def test_number_keeps_precision_and_wording() -> None:
    parsed = claim({"kind": "number", "number": "0.1"}, "$0.1 per call")
    assert parsed.value.number + Decimal("0.2") == Decimal("0.3")
    assert Claim.model_validate_json(parsed.model_dump_json()) == parsed
    assert parsed.quote == "$0.1 per call"


def test_date_is_a_period() -> None:
    value = {"kind": "date", "start": "2025-07-01", "end": "2025-09-30"}
    assert claim(value, "Launch in Q3 2025").value.end == date(2025, 9, 30)


def test_date_must_not_end_before_it_starts() -> None:
    value = {"kind": "date", "start": "2025-09-30", "end": "2025-07-01"}
    with pytest.raises(ValidationError):
        claim(value, "Q3 2025")
