"""Input token budgets per slide and per deck. Not used in deck runs yet."""

from dataclasses import dataclass

from app.models.provider import Prompt, Provider
from app.services.analysis import build_prompt

MAX_TRIMS = 3


class TokenBudgetError(Exception):
    """The slide or deck needs more input tokens than allowed."""


@dataclass(frozen=True)
class PreparedSlide:
    number: int
    prompt: Prompt
    tokens: int
    trimmed: bool


class TokenBudget:
    """Input tokens spent on one deck, including retries."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.spent = 0

    def spend(self, tokens: int) -> None:
        if self.spent + tokens > self.limit:
            raise TokenBudgetError(
                f"This deck needs more than its limit of {self.limit} tokens."
            )
        self.spent += tokens


async def prepare_slide(
    provider: Provider, number: int, text: str, image: bytes, limit: int
) -> PreparedSlide:
    """Count a slide's tokens, trimming its text layer if it is over the limit.

    The image is never trimmed, so the model still sees the whole slide.
    """
    prompt = build_prompt(number, text, image)
    tokens = await provider.count_tokens(prompt)
    if tokens <= limit:
        return PreparedSlide(number, prompt, tokens, trimmed=False)

    without_text = build_prompt(number, "", image)
    base = await provider.count_tokens(without_text)
    if base > limit:
        raise TokenBudgetError(
            f"Slide {number} needs {base} tokens. The limit is {limit}."
        )
    for _ in range(MAX_TRIMS):
        if tokens <= base:
            break
        # Tokens aren't spread evenly over the text, so aim a little low
        text = text[: int(len(text) * (limit - base) / (tokens - base) * 0.9)]
        if not text:
            break
        prompt = build_prompt(number, text, image)
        tokens = await provider.count_tokens(prompt)
        if tokens <= limit:
            return PreparedSlide(number, prompt, tokens, trimmed=True)
    return PreparedSlide(number, without_text, base, trimmed=True)
