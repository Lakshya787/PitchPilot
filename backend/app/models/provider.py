"""The interface every LLM provider implements."""

from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar

from pydantic import BaseModel

from app.schemas.analysis import TokenUsage

T = TypeVar("T", bound=BaseModel)


class ProviderError(Exception):
    """The provider could not answer, for example because the key was rejected.

    The message is shown to the user.
    """


class TransientError(ProviderError):
    """A rate limit or an outage. Worth retrying after a wait."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        # Seconds, if the provider said how long to wait
        self.retry_after = retry_after


class InvalidOutputError(Exception):
    """The model answered, but not in the requested schema. Worth retrying."""

    def __init__(self, message: str, usage: TokenUsage = TokenUsage()) -> None:
        super().__init__(message)
        self.usage = usage


@dataclass(frozen=True)
class Prompt:
    instructions: str
    text: str
    # PNG bytes
    image: bytes | None = None


@dataclass(frozen=True)
class Answer(Generic[T]):
    value: T
    usage: TokenUsage


class Provider(Protocol):
    async def count_tokens(self, prompt: Prompt) -> int:
        """Count the prompt's input tokens without generating anything."""
        ...

    async def generate(self, prompt: Prompt, schema: type[T]) -> Answer[T]:
        """Answer in the given schema, or raise InvalidOutputError.

        Makes one request. Retrying is up to the caller.
        """
        ...

    async def aclose(self) -> None: ...
