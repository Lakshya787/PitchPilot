"""Stored decks: creating them in a worker process and reading them back."""

import asyncio
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

from app.config import get_settings
from app.processing.pdf import DECK_FILE, InvalidPdfError, process_pdf
from app.schemas.presentation import Presentation

_pool: ProcessPoolExecutor | None = None


async def create_presentation(data: bytes) -> tuple[Presentation, bool]:
    """Process a PDF, or return the stored deck if it was uploaded before."""
    global _pool
    if _pool is None:
        # One worker, so the same deck is never processed twice at once
        _pool = ProcessPoolExecutor(max_workers=1)
    pool = _pool
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(
            pool, process_pdf, data, get_settings().data_dir
        )
    except BrokenProcessPool as error:
        # The PDF crashed the worker. Start a new one for the next upload.
        if _pool is pool:
            _pool = None
        raise InvalidPdfError("This PDF could not be processed.") from error


def shutdown() -> None:
    global _pool
    if _pool is not None:
        _pool.shutdown(cancel_futures=True)
        _pool = None


def get_presentation(deck_id: str) -> Presentation | None:
    try:
        data = (get_settings().data_dir / deck_id / DECK_FILE).read_bytes()
    except FileNotFoundError:
        return None
    return Presentation.model_validate_json(data)


def get_page_image(deck_id: str, number: int) -> Path | None:
    deck = get_presentation(deck_id)
    if deck is None or not 1 <= number <= deck.page_count:
        return None
    return page_image_path(deck_id, number)


def page_image_path(deck_id: str, number: int) -> Path:
    return get_settings().data_dir / deck_id / f"{number}.png"
