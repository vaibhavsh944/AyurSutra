import json
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "AyurSutra"
    VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    TIMEZONE: str = "Asia/Kolkata"

    # Server configuration
    PORT: int = 4100
    HOST: str = "0.0.0.0"
    SECRET_KEY: str = "ayursutra_hmac_secret_key_v2_2026"

    # Database configuration
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 5439
    POSTGRES_DB: str = "ayursutra"
    POSTGRES_USER: str = "ayursutra_admin"
    POSTGRES_PASSWORD: str = "ayursutra_secure_pass"

    # Owner role (for Alembic migrations)
    DB_OWNER_USER: str = "ayursutra_owner"
    DB_OWNER_PASSWORD: str = "ayursutra_owner_pass"

    # Application role (for runtime backend queries)
    DB_APP_USER: str = "ayursutra_app"
    DB_APP_PASSWORD: str = "ayursutra_app_pass"

    # Connection URLs (defaults connect as ayursutra_app)
    DATABASE_URL: str = (
        "postgresql+asyncpg://ayursutra_app:ayursutra_app_pass@127.0.0.1:5439/ayursutra"
    )
    DATABASE_MIGRATION_URL: str = (
        "postgresql+psycopg2://ayursutra_owner:ayursutra_owner_pass@127.0.0.1:5439/ayursutra"
    )

    @property
    def sync_database_url(self) -> str:
        """Return synchronous psycopg2 connection URL for application role."""
        url = self.DATABASE_URL
        if "+asyncpg" in url:
            sync_url = url.replace("+asyncpg", "+psycopg2")
            sync_url = sync_url.replace("?ssl=", "?sslmode=").replace("&ssl=", "&sslmode=")
            return sync_url
        return url

    @property
    def migration_sync_url(self) -> str:
        """Return synchronous connection URL for owner role to run migrations."""
        if self.DATABASE_MIGRATION_URL:
            return self.DATABASE_MIGRATION_URL
        return f"postgresql+psycopg2://{self.DB_OWNER_USER}:{self.DB_OWNER_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.POSTGRES_DB}"

    # AI Service
    AI_SERVICE_URL: str = "http://127.0.0.1:8100"

    # CORS
    CORS_ORIGINS: list[str] | str = [
        "http://localhost:5179",
        "http://127.0.0.1:5179",
        "http://localhost:5180",
        "http://127.0.0.1:5180",
    ]

    # Optional Firebase Phone Auth (₹0 real SMS OTP verification)
    FIREBASE_WEB_API_KEY: str = ""
    FIREBASE_PROJECT_ID: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        v = self.CORS_ORIGINS
        if isinstance(v, str):
            v_trimmed = v.strip()
            if v_trimmed.startswith("[") and v_trimmed.endswith("]"):
                parsed = json.loads(v_trimmed)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            return [item.strip() for item in v_trimmed.split(",") if item.strip()]
        return list(v)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
