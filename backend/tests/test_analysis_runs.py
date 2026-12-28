"""Whole decks, through the API with a fake model client."""

import time
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.models.provider import ProviderError, TransientError
from app.processing.pdf import process_pdf
from app.services import analysis, analysis_runs
from app.services.analysis_runs import AnalysisRunner
from tests.fakes import USAGE, FakeProvider
from tests.fakes import analysis as fake_analysis
from tests.test_presentations import make_pdf

SLIDES = 5


@pytest.fixture(autouse=True)
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GEMINI_MODEL", "models/fake")
    monkeypatch.setenv("ANALYSIS_CONCURRENCY", "2")
    monkeypatch.setenv("ANALYSIS_REQUESTS_PER_MINUTE", "1000")
    monkeypatch.setattr(analysis, "FIRST_BACKOFF_SECONDS", 0.01)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


@pytest.fixture
def provider(client: TestClient) -> FakeProvider:
    provider = FakeProvider()
    use(provider)
    return provider


@pytest.fixture
def url(tmp_path: Path) -> str:
    deck, _ = process_pdf(make_pdf(SLIDES), tmp_path)
    return f"/presentations/{deck.id}/analysis"


def use(provider: FakeProvider) -> None:
    """Start over with a new runner, as after a restart."""
    app.state.analysis = AnalysisRunner(get_settings(), lambda: provider)


def wait_for(client: TestClient, url: str, condition) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if condition(status := client.get(url).json()):
            return status
        time.sleep(0.01)
    raise AssertionError(f"Timed out: {status}")


def run(client: TestClient, url: str) -> dict:
    assert client.post(url).status_code == 202
    return wait_for(client, url, lambda status: not status["running"])


def states(status: dict) -> list[str]:
    return [slide["state"] for slide in status["slides"]]


def test_analyzes_the_deck_in_parallel(
    client: TestClient, provider: FakeProvider, url: str
) -> None:
    before = client.get(url).json()
    assert states(before) == ["pending"] * SLIDES
    assert not before["running"]

    provider.delay = 0.02
    status = run(client, url)
    assert (status["done"], status["failed"], status["total"]) == (SLIDES, 0, SLIDES)
    titles = [slide["analysis"]["title"] for slide in status["slides"]]
    assert titles == [f"Title {number}" for number in range(1, SLIDES + 1)]
    assert status["slides"][0]["usage"] == USAGE.model_dump()
    assert status["usage"] == {"input_tokens": 500, "output_tokens": 50}
    assert provider.most_active == 2


def test_issues_between_finished_slides(
    client: TestClient, provider: FakeProvider, url: str
) -> None:
    different = fake_analysis(4)
    different.claims[0].value.number = Decimal(15000)
    provider.outcomes[4] = [different]
    provider.outcomes[5] = [ProviderError("rejected")]
    assert client.get(url).json()["issues"] == []
    [issue] = run(client, url)["issues"]
    assert issue["slides"] == [1, 2, 3, 4]
    assert "15,000 on slide 4" in issue["message"]


def test_second_start_joins_the_running_one(
    client: TestClient, provider: FakeProvider, url: str
) -> None:
    client.portal.call(provider.open.clear)
    assert client.post(url).status_code == 202
    status = wait_for(client, url, lambda status: "analyzing" in states(status))
    assert states(status).count("analyzing") == 2
    second = client.post(url)
    assert second.status_code == 202
    assert second.json()["running"]
    client.portal.call(provider.open.set)
    wait_for(client, url, lambda status: not status["running"])
    assert sorted(provider.calls) == [1, 2, 3, 4, 5]


def test_failed_slide_does_not_fail_the_deck_and_can_be_retried(
    client: TestClient, provider: FakeProvider, url: str
) -> None:
    provider.outcomes[1] = [TransientError("busy")]
    provider.outcomes[2] = [ProviderError("rejected")]
    provider.outcomes[3] = [ValueError("a bug")]
    status = run(client, url)
    assert states(status) == ["done", "failed", "failed", "done", "done"]
    assert status["slides"][1]["error"] == "rejected"
    assert status["slides"][2]["error"] == "Something went wrong."

    provider.calls.clear()
    status = run(client, url)
    assert states(status) == ["done"] * SLIDES
    assert sorted(provider.calls) == [2, 3]
    assert status["slides"][1]["error"] is None


def test_retry_adds_to_the_usage_of_the_failed_run(
    client: TestClient, provider: FakeProvider, url: str
) -> None:
    provider.outcomes[1] = [fake_analysis(2)] * analysis.MAX_ATTEMPTS
    assert run(client, url)["failed"] == 1
    status = run(client, url)
    assert status["slides"][0]["usage"]["input_tokens"] == 500


def test_nothing_to_do(client: TestClient, provider: FakeProvider, url: str) -> None:
    run(client, url)
    again = client.post(url)
    assert again.status_code == 200
    assert not again.json()["running"]
    assert len(provider.calls) == SLIDES


def test_restart_keeps_results_and_resumes_the_rest(
    client: TestClient, provider: FakeProvider, url: str, tmp_path: Path
) -> None:
    run(client, url)
    results = sorted(tmp_path.glob("*/analysis/*/*"))
    assert [path.name for path in results] == [f"{n}.json" for n in range(1, 6)]
    results[1].unlink()
    results[3].write_text("{ cut off")

    after = FakeProvider()
    use(after)
    assert client.get(url).json()["done"] == 3
    assert run(client, url)["done"] == SLIDES
    assert sorted(after.calls) == [2, 4]


@pytest.mark.parametrize("changed", ["model", "prompt"])
def test_other_model_or_prompt_outdates_results(
    client: TestClient,
    provider: FakeProvider,
    url: str,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    run(client, url)
    if changed == "model":
        monkeypatch.setenv("GEMINI_MODEL", "other")
        get_settings.cache_clear()
    else:
        monkeypatch.setattr(analysis_runs, "prompt_version", lambda: "other")
    use(provider)
    assert client.get(url).json()["done"] == 0
    assert run(client, url)["done"] == SLIDES
    assert len(provider.calls) == 2 * SLIDES


def test_shutdown_stops_a_run(url: str) -> None:
    provider = FakeProvider()
    with TestClient(app) as client:
        use(provider)
        client.portal.call(provider.open.clear)
        client.post(url)
        wait_for(client, url, lambda status: "analyzing" in states(status))
    assert provider.closed
    assert provider.active == 0


def test_missing_key(client: TestClient, url: str) -> None:
    response = client.post(url)
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]
    assert client.get(url).status_code == 200


def test_unknown_deck(client: TestClient) -> None:
    url = f"/presentations/{'0' * 64}/analysis"
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 404
