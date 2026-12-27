"""PDF validation, page rendering and text extraction.

PyMuPDF is not thread-safe and holds the GIL, so call this from a worker process.
"""

import hashlib
import os
import shutil
from pathlib import Path

import pymupdf

from app.schemas.presentation import Presentation, PresentationPage

MAX_PAGES = 30
MAX_IMAGE_SIDE = 1600
DECK_FILE = "deck.json"

PDF_ERRORS = (RuntimeError, ValueError, pymupdf.mupdf.FzErrorBase)


class InvalidPdfError(Exception):
    """The PDF can't be accepted. The message is shown to the user."""


def looks_like_pdf(data: bytes) -> bool:
    # Readers accept a little junk before the header
    return b"%PDF-" in data[:1024]


def process_pdf(data: bytes, data_dir: Path) -> tuple[Presentation, bool]:
    """Store a deck's page images and text in a folder named after its hash.

    Returns the deck and whether it is new. DECK_FILE is written last, so a
    folder without it is an unfinished deck and gets processed again.
    """
    deck_id = hashlib.sha256(data).hexdigest()
    deck_dir = data_dir / deck_id
    deck_file = deck_dir / DECK_FILE
    if deck_file.is_file():
        return Presentation.model_validate_json(deck_file.read_bytes()), False

    with _open(data) as doc:
        deck_dir.mkdir(parents=True, exist_ok=True)
        try:
            pages = []
            for number in range(1, doc.page_count + 1):
                page, png = _render(doc, number)
                (deck_dir / f"{number}.png").write_bytes(png)
                pages.append(page)
            deck = Presentation(id=deck_id, page_count=len(pages), pages=pages)
            partial = deck_dir / f"{DECK_FILE}.tmp"
            partial.write_text(deck.model_dump_json(), encoding="utf-8")
            os.replace(partial, deck_file)
        except BaseException:
            shutil.rmtree(deck_dir, ignore_errors=True)
            raise
    return deck, True


def _open(data: bytes) -> pymupdf.Document:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        # needs_pass misses PDFs that open freely but restrict editing
        encrypted = doc.needs_pass or doc.metadata.get("encryption")
        page_count = 0 if encrypted else doc.page_count
    except PDF_ERRORS as error:
        raise InvalidPdfError("This PDF is corrupt and can't be opened.") from error

    problem = None
    if encrypted:
        problem = "This PDF is encrypted. Remove its password or restrictions first."
    elif page_count == 0:
        problem = "This PDF is corrupt and can't be opened."
    elif page_count > MAX_PAGES:
        problem = f"This deck has {page_count} pages. The limit is {MAX_PAGES}."
    if problem:
        doc.close()
        raise InvalidPdfError(problem)
    return doc


def _render(doc: pymupdf.Document, number: int) -> tuple[PresentationPage, bytes]:
    try:
        page = doc[number - 1]
        zoom = MAX_IMAGE_SIDE / max(page.rect.width, page.rect.height)
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        text = page.get_text(sort=True).strip()
        png = pixmap.tobytes("png")
    except PDF_ERRORS as error:
        raise InvalidPdfError(f"Page {number} is corrupt and can't be read.") from error
    size = {"width": pixmap.width, "height": pixmap.height}
    return PresentationPage(number=number, text=text, **size), png
