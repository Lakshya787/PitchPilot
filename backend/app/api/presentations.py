from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.processing.pdf import InvalidPdfError, looks_like_pdf
from app.schemas.presentation import Presentation
from app.services import presentations

MAX_FILE_MB = 20
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024

router = APIRouter(prefix="/presentations", tags=["presentations"])

# The ID becomes a folder name, so only a SHA-256 hash is allowed
DeckId = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_presentation(file: UploadFile, response: Response) -> Presentation:
    """Process a PDF deck. Returns 200 if the same file was uploaded before."""
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"This file is too large. The limit is {MAX_FILE_MB} MB.",
        )
    if not looks_like_pdf(data):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "This file is not a PDF."
        )
    try:
        deck, created = await presentations.create_presentation(data)
    except InvalidPdfError as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)
        ) from error
    if not created:
        response.status_code = status.HTTP_200_OK
    return deck


@router.get("/{deck_id}")
def read_presentation(deck_id: DeckId) -> Presentation:
    deck = presentations.get_presentation(deck_id)
    if deck is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Presentation not found.")
    return deck


@router.get("/{deck_id}/pages/{number}/image", response_class=FileResponse)
def read_page_image(deck_id: DeckId, number: int) -> FileResponse:
    image = presentations.get_page_image(deck_id, number)
    if image is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Page not found.")
    return FileResponse(image, media_type="image/png")
