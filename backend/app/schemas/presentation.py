"""API responses for an uploaded deck."""

from pydantic import BaseModel


class PresentationPage(BaseModel):
    number: int
    text: str
    # Size of the rendered image in pixels
    width: int
    height: int


class Presentation(BaseModel):
    id: str
    page_count: int
    pages: list[PresentationPage]
