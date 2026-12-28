"""Gemini, through its OpenAI-compatible API."""

import base64

import httpx2
from openai import (
    AsyncOpenAI,
    ContentFilterFinishReasonError,
    LengthFinishReasonError,
    OpenAIError,
)
from pydantic import ValidationError

from app.config import get_settings
from app.models.provider import InvalidOutputError, Prompt, ProviderError, T

API_URL = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT_SECONDS = 120


class GeminiProvider:
    def __init__(
        self, api_key: str, model: str, http_client: httpx2.AsyncClient | None = None
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._http = http_client or httpx2.AsyncClient(timeout=TIMEOUT_SECONDS)
        self._openai = AsyncOpenAI(
            api_key=api_key,
            base_url=f"{API_URL}/openai/",
            timeout=TIMEOUT_SECONDS,
            http_client=self._http,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def count_tokens(self, prompt: Prompt) -> int:
        # The OpenAI-compatible API can't count tokens, so this is the native one.
        # The response schema is not part of the count.
        parts: list[dict] = [{"text": prompt.instructions}, {"text": prompt.text}]
        if prompt.image is not None:
            data = base64.b64encode(prompt.image).decode()
            parts.append({"inlineData": {"mimeType": "image/png", "data": data}})
        try:
            response = await self._http.post(
                f"{API_URL}/models/{self._model}:countTokens",
                headers={"x-goog-api-key": self._api_key},
                json={"contents": [{"role": "user", "parts": parts}]},
            )
            response.raise_for_status()
            return int(response.json()["totalTokens"])
        except (httpx2.HTTPError, KeyError, ValueError) as error:
            raise ProviderError("Gemini could not count tokens.") from error

    async def generate(self, prompt: Prompt, schema: type[T]) -> T:
        content: list[dict] = [{"type": "text", "text": prompt.text}]
        if prompt.image is not None:
            data = base64.b64encode(prompt.image).decode()
            url = f"data:image/png;base64,{data}"
            content.append({"type": "image_url", "image_url": {"url": url}})
        try:
            completion = await self._openai.chat.completions.parse(
                model=self._model,
                messages=[
                    {"role": "system", "content": prompt.instructions},
                    {"role": "user", "content": content},
                ],
                response_format=schema,
                reasoning_effort="low",
            )
        except (ValidationError, LengthFinishReasonError) as error:
            raise InvalidOutputError(str(error)) from error
        except ContentFilterFinishReasonError as error:
            raise ProviderError("Gemini refused to answer.") from error
        except OpenAIError as error:
            raise ProviderError("Gemini could not answer.") from error
        parsed = completion.choices[0].message.parsed if completion.choices else None
        if parsed is None:
            raise InvalidOutputError("The answer was empty.")
        return parsed


def create_gemini() -> GeminiProvider:
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise ProviderError("GEMINI_API_KEY is not set.")
    return GeminiProvider(
        settings.gemini_api_key.get_secret_value(), settings.gemini_model
    )
