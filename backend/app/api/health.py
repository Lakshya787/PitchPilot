from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: str
    gemini_configured: bool
    groq_configured: bool


@router.get("/health")
def health() -> Health:
    """Report that the API is up and which provider keys are set."""
    settings = get_settings()
    return Health(
        status="ok",
        gemini_configured=settings.gemini_api_key is not None,
        groq_configured=settings.groq_api_key is not None,
    )
