from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ai_knowledge"
    api_secret_key: str
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 30.0
    gemini_max_attempts: int = 3
    db_connect_timeout_seconds: float = 20.0
    db_command_timeout_seconds: float = 10.0
    db_startup_attempts: int = 4
    scrape_timeout_seconds: float = 15.0
    max_scraped_chars: int = 12000


@lru_cache
def get_settings() -> Settings:
    return Settings()
