from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Settings from environment variables, falling back to backend/.env."""

    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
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
