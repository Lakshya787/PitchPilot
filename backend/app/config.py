from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Settings from environment variables, falling back to backend/.env."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Limits for slide analysis, shared by all decks. Retries count as requests.
    analysis_concurrency: int = Field(4, ge=1)
    analysis_requests_per_minute: int = Field(10, ge=1)
    analysis_timeout_seconds: float = Field(60, gt=0)
    # Not enforced yet. Input tokens. A slide image alone is roughly 1,500.
    slide_token_budget: int = 4_000
    deck_token_budget: int = 80_000
    # Uploaded decks: page images and text
    data_dir: Path = BACKEND_DIR / "data"
    # JSON list when set through the environment, e.g. ["https://example.com"]
    cors_origins: list[str] = ["http://localhost:3000"]

    @field_validator("gemini_api_key", "groq_api_key", mode="before")
    @classmethod
    def placeholder_is_unset(cls, value: object) -> object:
        return None if value in ("", "your_key_here") else value


@lru_cache
def get_settings() -> Settings:
    return Settings()
