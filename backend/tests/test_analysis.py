"""One slide: retries, waits, timeouts and token usage."""

import asyncio

import pytest

from app.models.provider import InvalidOutputError, ProviderError, TransientError
from app.schemas.analysis import SlideAnalysis, SlideRecord
from app.services import analysis as service
from app.services.analysis import MAX_ATTEMPTS, analyze_slide, prompt_version
from app.services.rate_limit import RateLimiter
from tests.fakes import USAGE, FakeProvider, analysis


def analyze(outcomes: list, delay: float = 0) -> tuple[SlideRecord, int, list[float]]:
    waits = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    async def main():
        provider = FakeProvider()
        provider.outcomes[1] = outcomes
        provider.delay = delay
        limiter = RateLimiter(100)
        limiter.pause = lambda seconds: None
        record = await analyze_slide(provider, limiter, 1, "text", b"", 0.05, sleep)
        return record, len(provider.calls), waits

    return asyncio.run(main())


def test_success() -> None:
    record, calls, waits = analyze([])
    assert record == SlideRecord(slide=1, analysis=analysis(1), usage=USAGE)
    assert (calls, waits) == (1, [])


@pytest.mark.parametrize(
    "bad", [InvalidOutputError("bad", USAGE), analysis(2), analysis(1, claim_slide=2)]
)
def test_invalid_answer_is_retried_and_counted(bad) -> None:
    record, calls, waits = analyze([bad])
    assert record.analysis == analysis(1)
    assert record.usage == USAGE + USAGE
    assert (calls, waits) == (2, [])


def test_temporary_errors_back_off_longer_each_time() -> None:
    record, calls, waits = analyze([TransientError("busy")] * MAX_ATTEMPTS)
    assert record.analysis is None
    assert record.error == "busy"
    assert calls == MAX_ATTEMPTS
    assert len(waits) == MAX_ATTEMPTS - 1
    for wait, longest in zip(waits, (2, 4, 8)):
        assert longest / 2 <= wait <= longest


def test_waits_as_long_as_the_provider_asks() -> None:
    record, _, waits = analyze([TransientError("limit", retry_after=30)])
    assert record.analysis == analysis(1)
    assert waits == [30]


def test_gives_up_if_the_provider_asks_for_too_long() -> None:
    record, calls, waits = analyze([TransientError("limit", retry_after=3600)])
    assert record.error == "limit"
    assert (calls, waits) == (1, [])


def test_permanent_error_is_not_retried() -> None:
    record, calls, _ = analyze([ProviderError("rejected")])
    assert record.error == "rejected"
    assert calls == 1


def test_slow_call_times_out() -> None:
    record, calls, _ = analyze([], delay=5)
    assert "too long" in record.error
    assert calls == MAX_ATTEMPTS


def test_prompt_version_follows_prompt_and_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    version = prompt_version.__wrapped__
    first = version()
    assert version() == first
    with monkeypatch.context() as patch:
        patch.setattr(service, "INSTRUCTIONS", "Something else")
        assert version() != first
    with monkeypatch.context() as patch:
        patch.setattr(SlideAnalysis, "model_json_schema", lambda: {})
        assert version() != first
