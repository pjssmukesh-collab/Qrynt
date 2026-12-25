from functools import lru_cache
from typing import List

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    APP_NAME: str = "DataMind AI"
    APP_ENV: str = "development"
    APP_VERSION: str = "0.7.0"
    DEBUG: bool = True

    # API settings
    API_V1_PREFIX: str = "/api/v1"
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000

    # CORS (comma-separated origins)
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @computed_field
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS_ORIGINS into a list."""
        return [
            origin.strip()
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    # PostgreSQL database configuration
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "datamind_ai"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    DATABASE_URL: str | None = None
    READONLY_DATABASE_URL: str | None = None

    @computed_field
    @property
    def sqlalchemy_database_url(self) -> str:
        """Return explicit DATABASE_URL or construct PostgreSQL SQLAlchemy URL."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        ).render_as_string(hide_password=False)

    # Data ingestion configuration
    MAX_UPLOAD_SIZE_MB: int = 100
    INGESTION_SCHEMA: str = "ingested"
    PROCESSED_SCHEMA: str = "processed"
    PREVIEW_MAX_ROWS: int = 100
    IMPORT_CHUNK_SIZE: int = 1000
    DB_CONNECT_TIMEOUT_SECONDS: int = 10
    CREDENTIAL_ENCRYPTION_KEY: str | None = None

    @computed_field
    @property
    def max_upload_size_bytes(self) -> int:
        """Return maximum allowed upload size in bytes."""
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    # Gemini AI / Text-to-SQL & Agent configuration
    GOOGLE_CLOUD_PROJECT_ID: str = "gen-lang-client-0772300586"
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    TEXT2SQL_MAX_ROWS: int = 200
    TEXT2SQL_TIMEOUT_SECONDS: int = 15
    AGENT_MAX_STEPS: int = 8
    AGENT_MAX_SQL_RETRIES: int = 2

    # Authentication & RBAC
    AUTH_REQUIRED: bool = True
    JWT_SECRET_KEY: str | None = None
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    BOOTSTRAP_ADMIN_EMAIL: str | None = None
    BOOTSTRAP_ADMIN_PASSWORD: str | None = None


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
