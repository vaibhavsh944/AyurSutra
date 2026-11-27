from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class AISettings(BaseSettings):
    PROJECT_NAME: str = "AyurSutra AI Service"
    VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    TIMEZONE: str = "Asia/Kolkata"

    PORT: int = 8100
    HOST: str = "0.0.0.0"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_ai_settings() -> AISettings:
    return AISettings()
