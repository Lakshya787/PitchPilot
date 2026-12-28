import asyncio
from pathlib import Path

import pytest

from app.config import get_settings
from app.models.provider import InvalidOutputError, Prompt
from app.processing.pdf import process_pdf
from app.schemas.analysis import SlideAnalysis
from app.services.analysis import (
    MAX_ATTEMPTS,
    AnalysisError,
    TokenBudgetError,
    analyze_deck,
    prepare_slide,
)
from tests.test_presentations import make_pdf

IMAGE_TOKENS = 1000


def analysis(slide: int, claim_slide: int | None = None) -> SlideAnalysis:
    claim = {
        "metric": "users",
        "value": {"kind": "number", "number": 12000},
        "slide": claim_slide or slide,
        "quote": "12,000 users",
    }
    return SlideAnalysis(
        slide=slide, title="T", key_points=[], chart_descriptions=[], claims=[claim]
    )


class FakeProvider:
    """One token per character of prompt text, plus a fixed cost per image."""

    def __init__(self, answers: list[SlideAnalysis | Exception] = ()) -> None:
        self.answers = list(answers)
        self.prompts: list[Prompt] = []

    async def count_tokens(self, prompt: Prompt) -> int:
        return len(prompt.text) + IMAGE_TOKENS

    async def generate(self, prompt: Prompt, schema: type[SlideAnalysis]):
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def deck_id(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield process_pdf(make_pdf(2), tmp_path)[0].id
    get_settings.cache_clear()


def set_deck_budget(monkeypatch: pytest.MonkeyPatch, tokens: int) -> None:
    monkeypatch.setenv("DECK_TOKEN_BUDGET", str(tokens))
    get_settings.cache_clear()


def test_analyzes_every_slide(deck_id: str) -> None:
    provider = FakeProvider([analysis(1), analysis(2)])
    result = asyncio.run(analyze_deck(deck_id, provider))
    assert result.slides == [analysis(1), analysis(2)]
    assert result.trimmed_slides == []
    assert "Slide 2" in provider.prompts[1].text
    assert provider.prompts[0].image.startswith(b"\x89PNG")
    assert result.input_tokens == sum(
        len(prompt.text) + IMAGE_TOKENS for prompt in provider.prompts
    )


def test_unknown_deck(deck_id: str) -> None:
    assert asyncio.run(analyze_deck("0" * 64, FakeProvider())) is None


@pytest.mark.parametrize(
    "bad", [InvalidOutputError("bad"), analysis(2), analysis(1, claim_slide=2)]
)
def test_invalid_answer_is_retried_and_counted(deck_id: str, bad) -> None:
    provider = FakeProvider([bad, analysis(1), analysis(2)])
    result = asyncio.run(analyze_deck(deck_id, provider))
    assert [slide.slide for slide in result.slides] == [1, 2]
    assert len(provider.prompts) == 3
    assert result.input_tokens > 3 * IMAGE_TOKENS


def test_gives_up_after_max_attempts(deck_id: str) -> None:
    provider = FakeProvider([InvalidOutputError("bad")] * MAX_ATTEMPTS)
    with pytest.raises(AnalysisError, match="Slide 1"):
        asyncio.run(analyze_deck(deck_id, provider))
    assert len(provider.prompts) == MAX_ATTEMPTS


def test_deck_over_budget_generates_nothing(
    deck_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_deck_budget(monkeypatch, 2 * IMAGE_TOKENS)
    provider = FakeProvider()
    with pytest.raises(TokenBudgetError):
        asyncio.run(analyze_deck(deck_id, provider))
    assert provider.prompts == []


def test_retries_stay_inside_the_deck_budget(
    deck_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_deck_budget(monkeypatch, 2 * IMAGE_TOKENS + 500)
    provider = FakeProvider([InvalidOutputError("bad"), analysis(1)])
    with pytest.raises(TokenBudgetError):
        asyncio.run(analyze_deck(deck_id, provider))
    assert len(provider.prompts) == 2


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
