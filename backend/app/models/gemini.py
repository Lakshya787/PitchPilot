"""Gemini, through its OpenAI-compatible API."""

import base64
import json
import re

import httpx2
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    ContentFilterFinishReasonError,
    LengthFinishReasonError,
)
from pydantic import ValidationError

from app.config import get_settings
from app.models.provider import (
    Answer,
    InvalidOutputError,
    Prompt,
    ProviderError,
    T,
    TransientError,
)
from app.schemas.analysis import TokenUsage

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
            # Retries are done by the caller, where they count as requests
            max_retries=0,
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

    async def generate(self, prompt: Prompt, schema: type[T]) -> Answer[T]:
        content: list[dict] = [{"type": "text", "text": prompt.text}]
        if prompt.image is not None:
            data = base64.b64encode(prompt.image).decode()
            url = f"data:image/png;base64,{data}"
            content.append({"type": "image_url", "image_url": {"url": url}})
        try:
            response = await self._openai.chat.completions.with_raw_response.parse(
                model=self._model,
                messages=[
                    {"role": "system", "content": prompt.instructions},
                    {"role": "user", "content": content},
                ],
                response_format=schema,
                reasoning_effort="low",
            )
        except (APIConnectionError, APIStatusError) as error:
            raise _provider_error(error) from error

        # Read before parsing, because invalid answers use tokens too
        usage = _usage(response.content)
        try:
            completion = response.parse()
        except (ValidationError, LengthFinishReasonError) as error:
            raise InvalidOutputError(str(error), usage) from error
        except ContentFilterFinishReasonError as error:
            raise ProviderError("Gemini refused to answer.") from error
        parsed = completion.choices[0].message.parsed if completion.choices else None
        if parsed is None:
            raise InvalidOutputError("The answer was empty.", usage)
        return Answer(parsed, usage)


def _provider_error(error: APIConnectionError | APIStatusError) -> ProviderError:
    if isinstance(error, APIConnectionError):
        return TransientError("Gemini could not be reached.")
    if error.status_code == 429:
        return TransientError(
            "Gemini's rate limit or quota was reached.", _retry_after(error.response)
        )
    if error.status_code >= 500:
        return TransientError("Gemini is overloaded or unavailable.")
    if error.status_code in (401, 403) or "API_KEY_INVALID" in error.response.text:
        return ProviderError("Gemini rejected the API key.")
    return ProviderError(f"Gemini rejected the request ({error.status_code}).")


def _retry_after(response: httpx2.Response) -> float | None:
    # Gemini puts the wait in the body, such as "retryDelay": "34.5s"
    match = re.search(r'"retryDelay":\s*"([\d.]+)s"', response.text)
    value = match[1] if match else response.headers.get("retry-after", "")
    try:
        return float(value)
    except ValueError:
        return None


def _usage(body: bytes) -> TokenUsage:
    try:
        usage = json.loads(body)["usage"]
        input_tokens = usage["prompt_tokens"]
        # completion_tokens can leave out thinking tokens, the total doesn't
        output_tokens = usage["total_tokens"] - input_tokens
        return TokenUsage(input_tokens=input_tokens, output_tokens=output_tokens)
    except (KeyError, TypeError, ValueError):
        return TokenUsage()


def create_gemini() -> GeminiProvider:
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise ProviderError("GEMINI_API_KEY is not set.")
    return GeminiProvider(
        settings.gemini_api_key.get_secret_value(), settings.gemini_model
    )
