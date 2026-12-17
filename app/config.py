from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ai_knowledge"
    api_secret_key: str
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    scrape_timeout_seconds: float = 15.0
    max_scraped_chars: int = 12000


@lru_cache
def get_settings() -> Settings:
    return Settings()
