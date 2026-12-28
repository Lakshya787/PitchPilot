"""Deck analysis runs, and the stored result of every slide.

Runs live in this process, so the API has to run as a single worker. Results are
saved slide by slide, so after a restart a new run only does what is missing.
"""

import asyncio
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from app.config import Settings, get_settings
from app.models.provider import Provider
from app.schemas.analysis import (
    DeckAnalysis,
    SlideRecord,
    SlideStatus,
    TokenUsage,
)
from app.schemas.presentation import Presentation, PresentationPage
from app.services import presentations
from app.services.analysis import analyze_slide, prompt_version
from app.services.consistency import find_issues
from app.services.rate_limit import RateLimiter

logger = logging.getLogger(__name__)


@dataclass
class Run:
    # Slides not finished yet
    waiting: set[int]
    analyzing: set[int] = field(default_factory=set)
    task: asyncio.Task | None = None


class AnalysisRunner:
    """Runs analyses. The concurrency and rate limits are shared by all decks."""

    def __init__(
        self, settings: Settings, create_provider: Callable[[], Provider]
    ) -> None:
        self._model = settings.gemini_model
        self._timeout = settings.analysis_timeout_seconds
        self._slots = asyncio.Semaphore(settings.analysis_concurrency)
        self._limiter = RateLimiter(settings.analysis_requests_per_minute)
        self._create_provider = create_provider
        self._provider: Provider | None = None
        self._runs: dict[str, Run] = {}

    def start(self, deck: Presentation) -> bool:
        """Analyze missing, outdated and failed slides. Returns whether a run is going.

        There is no await in here, so two requests can't both start a run.
        """
        if deck.id in self._runs:
            return True
        records = self._load(deck)
        pages = [
            page
            for page in deck.pages
            if page.number not in records or records[page.number].analysis is None
        ]
        if not pages:
            return False
        if self._provider is None:
            self._provider = self._create_provider()
        run = Run(waiting={page.number for page in pages})
        self._runs[deck.id] = run
        run.task = asyncio.create_task(self._run(deck, pages, run, self._provider))
        return True

    def status(self, deck: Presentation) -> DeckAnalysis:
        run = self._runs.get(deck.id)
        records = self._load(deck)
        slides = []
        for page in deck.pages:
            record = records.get(page.number) or SlideRecord(slide=page.number)
            slides.append(_slide_status(record, run))
        return DeckAnalysis(
            id=deck.id,
            model=self._model,
            prompt_version=prompt_version(),
            running=run is not None,
            total=len(slides),
            done=sum(slide.state == "done" for slide in slides),
            failed=sum(slide.state == "failed" for slide in slides),
            usage=sum((slide.usage for slide in slides), TokenUsage()),
            slides=slides,
            issues=find_issues(
                [slide.analysis for slide in slides if slide.analysis is not None]
            ),
        )

    async def shutdown(self) -> None:
        tasks = [run.task for run in self._runs.values() if run.task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self._provider is not None:
            await self._provider.aclose()

    async def _run(
        self,
        deck: Presentation,
        pages: list[PresentationPage],
        run: Run,
        provider: Provider,
    ) -> None:
        try:
            await asyncio.gather(
                *(self._run_slide(deck.id, page, run, provider) for page in pages)
            )
        finally:
            del self._runs[deck.id]

    async def _run_slide(
        self, deck_id: str, page: PresentationPage, run: Run, provider: Provider
    ) -> None:
        number = page.number
        async with self._slots:
            run.waiting.discard(number)
            run.analyzing.add(number)
            try:
                image = presentations.page_image_path(deck_id, number).read_bytes()
                record = await analyze_slide(
                    provider, self._limiter, number, page.text, image, self._timeout
                )
                self._save(deck_id, record)
            except Exception:
                # A bug or a full disk must not stop the other slides
                logger.exception("Slide %s of deck %s failed", number, deck_id)
                self._save_unexpected_failure(deck_id, number)
            finally:
                run.analyzing.discard(number)

    def _path(self, deck_id: str, number: int) -> Path:
        model = re.sub(r"[^\w.-]", "_", self._model)
        key = f"{model}-{prompt_version()}"
        return get_settings().data_dir / deck_id / "analysis" / key / f"{number}.json"

    def _load(self, deck: Presentation) -> dict[int, SlideRecord]:
        records = {}
        for page in deck.pages:
            path = self._path(deck.id, page.number)
            try:
                record = SlideRecord.model_validate_json(path.read_bytes())
            except FileNotFoundError:
                continue
            except ValidationError:
                logger.warning("Ignoring unreadable result %s", path)
                continue
            records[page.number] = record
        return records

    def _save(self, deck_id: str, record: SlideRecord) -> None:
        path = self._path(deck_id, record.slide)
        try:
            # A retry adds to what the failed run already used
            earlier = SlideRecord.model_validate_json(path.read_bytes()).usage
        except (FileNotFoundError, ValidationError):
            earlier = TokenUsage()
        record = record.model_copy(update={"usage": earlier + record.usage})
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".tmp")
        partial.write_text(record.model_dump_json(), encoding="utf-8")
        os.replace(partial, path)

    def _save_unexpected_failure(self, deck_id: str, number: int) -> None:
        try:
            self._save(deck_id, SlideRecord(slide=number, error="Something went wrong."))
        except OSError:
            logger.exception("Could not save the failure of slide %s", number)


def _slide_status(record: SlideRecord, run: Run | None) -> SlideStatus:
    state = "pending"
    if run is not None and record.slide in run.analyzing:
        state = "analyzing"
    elif run is not None and record.slide in run.waiting:
        state = "pending"
    elif record.analysis is not None:
        state = "done"
    elif record.error is not None:
        state = "failed"
    error = record.error if state == "failed" else None
    return SlideStatus(
        slide=record.slide,
        state=state,
        analysis=record.analysis,
        error=error,
        usage=record.usage,
    )
