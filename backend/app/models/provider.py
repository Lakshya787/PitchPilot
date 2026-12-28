"""The interface every LLM provider implements."""

from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class ProviderError(Exception):
    """The provider could not answer, for example a rejected key or an outage."""


class InvalidOutputError(Exception):
    """The model answered, but not in the requested schema. Worth retrying."""


@dataclass(frozen=True)
class Prompt:
    instructions: str
    text: str
    # PNG bytes
    image: bytes | None = None


class Provider(Protocol):
    async def count_tokens(self, prompt: Prompt) -> int:
        """Count the prompt's input tokens without generating anything."""
        ...

    async def generate(self, prompt: Prompt, schema: type[T]) -> T:
        """Answer in the given schema, or raise InvalidOutputError."""
        ...
