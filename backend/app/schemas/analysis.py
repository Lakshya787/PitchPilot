"""What the vision model extracts from a slide."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


class NumberValue(BaseModel):
    """A number with its scale written out: "$1.2M" is 1200000, "40%" is 40."""

    # Gemini ignores "const", which is all Pydantic emits, so repeat it as an enum
    kind: Literal["number"] = Field("number", json_schema_extra={"enum": ["number"]})
    number: Decimal


class DateValue(BaseModel):
    """A period, since decks rarely give exact days.

    "Q3 2025" is 2025-07-01 to 2025-09-30. A single day has start == end.
    """

    kind: Literal["date"] = Field("date", json_schema_extra={"enum": ["date"]})
    start: date
    end: date

    @model_validator(mode="after")
    def ends_after_start(self) -> "DateValue":
        if self.end < self.start:
            raise ValueError("end is before start")
        return self


class Claim(BaseModel):
    metric: str = Field(min_length=1)
    value: Annotated[NumberValue | DateValue, Field(discriminator="kind")]
    unit: str | None = None
    # When the value applies, such as "2025". Keeps yearly figures from looking
    # like contradictions.
    period: str | None = None
    slide: int = Field(ge=1)
    # Exact wording on the slide, since value is normalized
    quote: str = Field(min_length=1)


class SlideAnalysis(BaseModel):
    slide: int = Field(ge=1)
    title: str
    key_points: list[str]
    chart_descriptions: list[str]
    claims: list[Claim]


class TokenUsage(BaseModel):
    """Tokens reported by the provider, including failed attempts."""

    input_tokens: int = 0
    # Includes thinking tokens
    output_tokens: int = 0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


class SlideRecord(BaseModel):
    """The stored outcome of one slide: an analysis, or an error."""

    slide: int
    analysis: SlideAnalysis | None = None
    # Shown to the user
    error: str | None = None
    usage: TokenUsage = TokenUsage()


class SlideStatus(SlideRecord):
    state: Literal["pending", "analyzing", "done", "failed"]


class ConsistencyIssue(BaseModel):
    """Claims about the same metric that disagree across slides."""

    kind: Literal["number", "date"]
    metric: str
    slides: list[int]
    # Shown to the user
    message: str
    claims: list[Claim]


class DeckAnalysis(BaseModel):
    """Progress and results so far."""

    id: str
    model: str
    prompt_version: str
    running: bool
    total: int
    done: int
    failed: int
    usage: TokenUsage
    slides: list[SlideStatus]
    # Between the slides done so far
    issues: list[ConsistencyIssue]
