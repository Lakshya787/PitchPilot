import asyncio

import pytest

from app.services.budget import TokenBudget, TokenBudgetError, prepare_slide
from tests.fakes import FakeProvider


def test_long_text_is_trimmed_to_the_slide_budget() -> None:
    text = "start " + "x" * 5000
    slide = asyncio.run(prepare_slide(FakeProvider(), 1, text, b"png", 1500))
    assert slide.trimmed
    assert 1300 < slide.tokens <= 1500
    assert "start" in slide.prompt.text
    assert slide.prompt.image == b"png"


def test_image_over_the_slide_budget_is_rejected() -> None:
    with pytest.raises(TokenBudgetError, match="Slide 1"):
        asyncio.run(prepare_slide(FakeProvider(), 1, "text", b"png", 900))


def test_deck_budget() -> None:
    budget = TokenBudget(100)
    budget.spend(60)
    with pytest.raises(TokenBudgetError):
        budget.spend(41)
    budget.spend(40)
    assert budget.spent == 100
