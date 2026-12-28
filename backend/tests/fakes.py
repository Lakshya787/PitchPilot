"""A stand-in for the model client, so tests make no API calls."""

import asyncio
import re
from collections import defaultdict

from app.models.provider import Answer, Prompt
from app.schemas.analysis import SlideAnalysis, TokenUsage

USAGE = TokenUsage(input_tokens=100, output_tokens=10)
IMAGE_TOKENS = 1000


def analysis(slide: int, claim_slide: int | None = None) -> SlideAnalysis:
    claim = {
        "metric": "users",
        "value": {"kind": "number", "number": 12000},
        "slide": claim_slide or slide,
        "quote": "12,000 users",
    }
    return SlideAnalysis(
        slide=slide,
        title=f"Title {slide}",
        key_points=[],
        chart_descriptions=[],
        claims=[claim],
    )


class FakeProvider:
    """Answers correctly, unless a slide has other outcomes queued in `outcomes`."""

    def __init__(self) -> None:
        self.outcomes: dict[int, list[SlideAnalysis | Exception]] = defaultdict(list)
        self.calls: list[int] = []
        self.active = 0
        self.most_active = 0
        self.delay = 0.0
        # Clear this to hold every call
        self.open = asyncio.Event()
        self.open.set()
        self.closed = False

    async def count_tokens(self, prompt: Prompt) -> int:
        # One token per character, plus a fixed cost per image
        return len(prompt.text) + IMAGE_TOKENS

    async def generate(self, prompt: Prompt, schema: type[SlideAnalysis]):
        slide = int(re.search(r"Slide number: (\d+)", prompt.text)[1])
        self.calls.append(slide)
        self.active += 1
        self.most_active = max(self.most_active, self.active)
        try:
            await self.open.wait()
            await asyncio.sleep(self.delay)
        finally:
            self.active -= 1
        queued = self.outcomes[slide]
        outcome = queued.pop(0) if queued else analysis(slide)
        if isinstance(outcome, Exception):
            raise outcome
        return Answer(outcome, USAGE)

    async def aclose(self) -> None:
        self.closed = True
