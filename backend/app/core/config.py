"""Application configuration loaded from environment variables (.env supported)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote_plus

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
_DEFAULT_SQLITE_URL = f"sqlite:///{(BACKEND_DIR / 'dev.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- General ---
    APP_NAME: str = "NothiAI"
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False

    # --- Security ---
    SECRET_KEY: str = Field(default="change-me-in-production-please-use-a-long-random-string")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 8
    ALLOW_REGISTRATION: bool = True
    CORS_ORIGINS: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    RATE_LIMIT_PER_MINUTE: int = 600
    AUTH_RATE_LIMIT_PER_MINUTE: int = 20
    TRUST_PROXY_HEADERS: bool = False
    ENABLE_DOCS: bool = True

    # --- Database ---
    # SQLite is supported for local development/tests; PostgreSQL (+ optional pgvector) for production.
    DATABASE_URL: str = _DEFAULT_SQLITE_URL
    POSTGRES_HOST: str | None = None
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str | None = None
    POSTGRES_PASSWORD: str | None = None
    POSTGRES_DB: str | None = None
    DB_ECHO: bool = False
    AUTO_CREATE_TABLES: bool = True
    USE_PGVECTOR: Literal["auto", "true", "false"] = "auto"

    # --- Storage ---
    STORAGE_BACKEND: Literal["local"] = "local"
    STORAGE_ROOT: Path = PROJECT_ROOT / "storage"
    MAX_UPLOAD_SIZE_MB: int = 200
    MAX_FILES_PER_UPLOAD: int = 50

    # --- Background processing ---
    # celery: Redis + Celery workers (production). thread: in-process thread pool (dev without Redis).
    # sync: inline execution (tests only).
    TASK_BACKEND: Literal["celery", "thread", "sync"] = "thread"
    REDIS_URL: str = "redis://localhost:6379/0"
    JOB_MAX_ATTEMPTS: int = 3
    JOB_STALE_AFTER_SECONDS: int = 900
    PAGE_BATCH_SIZE: int = 20
    THREAD_WORKERS: int = 2

    # --- Document processing ---
    OCR_ENGINE: Literal["auto", "tesseract", "rapidocr", "none"] = "auto"
    TESSERACT_CMD: str | None = None
    OCR_LANGUAGE: str = "eng"
    OCR_DPI: int = 220
    MIN_TEXT_CHARS_PER_PAGE: int = 30
    TABLE_EXTRACTION_MAX_PAGES: int = 60
    MAX_PDF_PAGES: int = 2000
    SPREADSHEET_MAX_TEXT_ROWS: int = 500
    MAX_SEGMENT_CHARS: int = 24000

    # --- AI extraction ---
    LLM_PROVIDER: Literal["none", "openai", "gemini", "anthropic"] = "none"
    LLM_MODEL: str | None = None
    LLM_API_KEY: str | None = None
    LLM_BASE_URL: str | None = None
    LLM_TIMEOUT_SECONDS: float = 90.0
    LLM_MAX_RETRIES: int = 2
    LLM_TEMPERATURE: float = 0.0
    EXTRACTION_PROMPT_VERSION: str = "invoice-extraction-v1"
    HEURISTIC_FALLBACK: bool = True
    LOW_CONFIDENCE_THRESHOLD: float = 0.6
    AI_ASSISTED_MATCHING: bool = True

    # --- Embeddings / semantic search ---
    EMBEDDING_PROVIDER: Literal["local", "openai", "gemini"] = "local"
    EMBEDDING_MODEL: str | None = None
    EMBEDDING_API_KEY: str | None = None
    EMBEDDING_DIM: int = 384
    CHUNK_SIZE_CHARS: int = 1200
    CHUNK_OVERLAP_CHARS: int = 150

    # --- Financial validation ---
    AMOUNT_TOLERANCE_ABS: float = 0.02
    AMOUNT_TOLERANCE_PCT: float = 0.0005
    MAX_TAX_RATE: float = 0.5
    DUPLICATE_CHECK_ENABLED: bool = True
    DATE_MATCH_TOLERANCE_DAYS: int = 0
    NAME_MATCH_THRESHOLD: float = 90.0
    NAME_UNCERTAIN_THRESHOLD: float = 70.0

    @field_validator("STORAGE_ROOT", mode="after")
    @classmethod
    def _resolve_storage_root(cls, v: Path) -> Path:  # noqa: N805
        p = Path(v)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v):  # noqa: N805
        if isinstance(v, str):
            s = v.strip()
            if s.startswith("["):
                import json

                return json.loads(s)
            return [o.strip() for o in s.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def _assemble_postgres_url(self) -> "Settings":
        """Build URL-encoded PostgreSQL DSN from discrete POSTGRES_* vars when DATABASE_URL is unset."""
        if (
            self.DATABASE_URL == _DEFAULT_SQLITE_URL
            and self.POSTGRES_HOST
            and self.POSTGRES_USER
            and self.POSTGRES_DB
        ):
            user = quote_plus(self.POSTGRES_USER)
            pwd = quote_plus(self.POSTGRES_PASSWORD or "")
            db = quote_plus(self.POSTGRES_DB)
            self.DATABASE_URL = f"postgresql+psycopg://{user}:{pwd}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{db}"
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def uploads_dir(self) -> Path:
        return self.STORAGE_ROOT / "uploads"

    @property
    def processed_dir(self) -> Path:
        return self.STORAGE_ROOT / "processed"

    @property
    def temporary_dir(self) -> Path:
        return self.STORAGE_ROOT / "temporary"

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def llm_enabled(self) -> bool:
        return self.LLM_PROVIDER != "none" and bool(self.LLM_API_KEY)

    def validate_production_safety(self) -> None:
        """Fail fast in production if insecure defaults are still present."""
        if self.ENVIRONMENT != "production":
            return
        insecure_secrets = {
            "change-me-in-production-please-use-a-long-random-string",
            "change-this-secret-in-production-min-32-chars",
            "replace-with-a-long-random-secret-key",
        }
        if self.SECRET_KEY in insecure_secrets or len(self.SECRET_KEY) < 32:
            raise RuntimeError(
                "Refusing to start in production with an insecure SECRET_KEY. "
                "Set a cryptographically random SECRET_KEY (>= 32 chars) in the environment."
            )
        if "*" in self.CORS_ORIGINS:
            raise RuntimeError("Wildcard CORS_ORIGINS='*' is forbidden in production with allow_credentials=True.")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
