import asyncio
import json
from collections.abc import Callable

import httpx2
import pytest

from app.models.gemini import GeminiProvider
from app.models.provider import InvalidOutputError, Prompt, ProviderError
from app.schemas.analysis import SlideAnalysis

PROMPT = Prompt("instructions", "slide text", b"png")
ANSWER = {
    "slide": 1,
    "title": "Traction",
    "key_points": [],
    "chart_descriptions": [],
    "claims": [
        {
            "metric": "users",
            "value": {"kind": "number", "number": 12000},
            "unit": None,
            "period": "2025",
            "slide": 1,
            "quote": "12,000 users",
        }
    ],
}


def run(handler: Callable[[httpx2.Request], httpx2.Response], call):
    async def main():
        transport = httpx2.MockTransport(handler)
        client = httpx2.AsyncClient(transport=transport)
        provider = GeminiProvider("secret", "test-model", client)
        try:
            return await call(provider)
        finally:
            await provider.aclose()

    return asyncio.run(main())


def completion(content: str | None, finish_reason: str = "stop") -> httpx2.Response:
    message = {"role": "assistant", "content": content}
    choice = {"index": 0, "finish_reason": finish_reason, "message": message}
    body = {"id": "1", "object": "chat.completion", "created": 0, "model": "m"}
    return httpx2.Response(200, json={**body, "choices": [choice]})


def generate(handler):
    return run(handler, lambda provider: provider.generate(PROMPT, SlideAnalysis))


def count(handler):
    return run(handler, lambda provider: provider.count_tokens(PROMPT))


def test_count_tokens() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1beta/models/test-model:countTokens"
        assert request.headers["x-goog-api-key"] == "secret"
        parts = json.loads(request.content)["contents"][0]["parts"]
        assert parts[:2] == [{"text": "instructions"}, {"text": "slide text"}]
        assert parts[2] == {"inlineData": {"mimeType": "image/png", "data": "cG5n"}}
        return httpx2.Response(200, json={"totalTokens": 42})

    assert count(handler) == 42


@pytest.mark.parametrize(
    "response", [httpx2.Response(400), httpx2.Response(200, json={})]
)
def test_count_failure(response: httpx2.Response) -> None:
    with pytest.raises(ProviderError):
        count(lambda request: response)


def test_generate_sends_image_and_schema() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1beta/openai/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        image = body["messages"][1]["content"][1]["image_url"]["url"]
        assert image == "data:image/png;base64,cG5n"
        schema = body["response_format"]["json_schema"]["schema"]
        assert "period" in schema["$defs"]["Claim"]["required"]
        # Gemini ignores "const" and would make up its own kinds without the enum
        for name, kind in (("NumberValue", "number"), ("DateValue", "date")):
            value = schema["$defs"][name]
            assert "kind" in value["required"]
            assert value["properties"]["kind"]["enum"] == [kind]
        return completion(json.dumps(ANSWER))

    assert generate(handler) == SlideAnalysis.model_validate(ANSWER)


@pytest.mark.parametrize(
    "response",
    [
        completion("not json"),
        completion(json.dumps({**ANSWER, "slide": 0})),
        completion(None),
        completion('{"slide": 1', "length"),
    ],
)
def test_invalid_output(response: httpx2.Response) -> None:
    with pytest.raises(InvalidOutputError):
        generate(lambda request: response)


@pytest.mark.parametrize(
    "response",
    [httpx2.Response(400, json={}), completion(None, "content_filter")],
)
def test_generate_failure(response: httpx2.Response) -> None:
    with pytest.raises(ProviderError):
        generate(lambda request: response)
