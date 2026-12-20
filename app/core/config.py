from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "VTU Academic Search Engine"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    SECRET_KEY: str = "change-me-in-production"
    ADMIN_API_KEY: str = "change-me-admin-key"

    # Database
    DATABASE_URL: str = "sqlite:///./vtu_search.db"

    # Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # Crawler defaults
    CRAWLER_USER_AGENT: str = (
        "VTUAcademicSearchBot/0.1 (+https://example.org/bot; educational metadata indexing)"
    )
    CRAWLER_TIMEOUT_SECONDS: float = 20.0
    CRAWLER_MAX_RETRIES: int = 3
    CRAWLER_DEFAULT_DELAY_SECONDS: float = 1.5
    CRAWLER_MAX_CONCURRENCY: int = 4
    CRAWLER_RESPECT_ROBOTS: bool = True
    CRAWLER_ENABLE_PLAYWRIGHT: bool = False

    # Rate limiting
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 60

    # AI / LLM provider (none | ollama | openai_compatible)
    AI_PROVIDER: str = "none"
    AI_BASE_URL: str = "http://localhost:11434"
    AI_MODEL: str = "llama3.2"
    AI_API_KEY: str = ""
    AI_TIMEOUT_SECONDS: float = 15.0

    # Sources config
    SOURCES_CONFIG_PATH: str = "config/sources.yaml"

    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "text"  # text | json

    @property
    def normalized_database_url(self) -> str:
        """Normalize postgres:// or postgresql:// URLs (e.g. Neon) to SQLAlchemy psycopg3 driver."""
        url = self.DATABASE_URL.strip()
        # Strip accidental `psql ` prefix or surrounding quotes from copy-paste
        if url.lower().startswith("psql "):
            url = url[5:].strip()
        if (url.startswith("'") and url.endswith("'")) or (url.startswith('"') and url.endswith('"')):
            url = url[1:-1].strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @property
    def is_postgres(self) -> bool:
        return self.normalized_database_url.startswith("postgresql")

    @property
    def is_sqlite(self) -> bool:
        return self.normalized_database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()
