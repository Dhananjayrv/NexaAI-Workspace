"""
Core configuration for NexaAI Workspace.

Centralized settings management using Pydantic Settings with environment variable support.
All configuration is loaded from environment variables with sensible defaults.
"""
import warnings
from typing import Literal, Self

from pydantic import (
    EmailStr,
    HttpUrl,
    PostgresDsn,
    RedisDsn,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=True,
    )

    # ============================================================
    # APPLICATION
    # ============================================================
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "NexaAI Workspace"
    FASTAPI_ENV: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = False

    # ============================================================
    # SECURITY
    # ============================================================
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8  # 8 days
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    ALGORITHM: str = "HS256"

    # Password hashing
    PASSWORD_HASH_ALGORITHM: str = "argon2"
    PASSWORD_HASH_MEMORY_COST: int = 65536
    PASSWORD_HASH_TIME_COST: int = 3
    PASSWORD_HASH_PARALLELISM: int = 4

    # API Key prefix
    API_KEY_PREFIX: str = "nxk_"

    # ============================================================
    # CORS & FRONTEND
    # ============================================================
    FRONTEND_HOST: str = "http://localhost:5173"
    BACKEND_CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS]

    # ============================================================
    # DATABASE
    # ============================================================
    DATABASE_URL: PostgresDsn
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 3600
    DATABASE_ECHO: bool = False

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _use_asyncpg_driver(cls, value: str | PostgresDsn) -> str:
        """Convert database URL to use asyncpg driver."""
        database_url = str(value)
        for scheme in ("postgres://", "postgresql://", "postgresql+psycopg://"):
            if database_url.startswith(scheme):
                return database_url.replace(scheme, "postgresql+asyncpg://", 1)
        return database_url

    # ============================================================
    # REDIS
    # ============================================================
    REDIS_URL: RedisDsn = "redis://localhost:6379/0"
    REDIS_MAX_CONNECTIONS: int = 50
    REDIS_SOCKET_TIMEOUT: int = 5
    REDIS_SOCKET_CONNECT_TIMEOUT: int = 5

    # ============================================================
    # RATE LIMITING
    # ============================================================
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT: str = "100/minute"
    RATE_LIMIT_LOGIN: str = "5/minute"
    RATE_LIMIT_REGISTER: str = "3/minute"
    RATE_LIMIT_PASSWORD_RESET: str = "2/hour"
    RATE_LIMIT_API_KEY: str = "1000/minute"
    RATE_LIMIT_CHAT: str = "30/minute"
    RATE_LIMIT_FILE_UPLOAD: str = "10/minute"

    # ============================================================
    # EMAIL (SMTP)
    # ============================================================
    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None
    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48
    EMAIL_VERIFICATION_TOKEN_EXPIRE_HOURS: int = 24

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    # ============================================================
    # SUPERUSER
    # ============================================================
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    # ============================================================
    # AI PROVIDERS - API Keys
    # ============================================================
    OPENAI_API_KEY: str | None = None
    OPENAI_ORG_ID: str | None = None
    OPENAI_BASE_URL: str | None = None

    ANTHROPIC_API_KEY: str | None = None
    ANTHROPIC_BASE_URL: str | None = None

    GOOGLE_API_KEY: str | None = None
    GOOGLE_BASE_URL: str | None = None

    GROQ_API_KEY: str | None = None
    GROQ_BASE_URL: str | None = None

    MISTRAL_API_KEY: str | None = None
    MISTRAL_BASE_URL: str | None = None

    COHERE_API_KEY: str | None = None
    COHERE_BASE_URL: str | None = None

    TOGETHER_API_KEY: str | None = None
    TOGETHER_BASE_URL: str | None = None

    PERPLEXITY_API_KEY: str | None = None
    PERPLEXITY_BASE_URL: str | None = None

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_TIMEOUT: int = 120

    # Custom provider
    CUSTOM_PROVIDER_BASE_URL: str | None = None
    CUSTOM_PROVIDER_API_KEY: str | None = None

    # ============================================================
    # EMBEDDING MODELS
    # ============================================================
    DEFAULT_EMBEDDING_MODEL: str = "text-embedding-3-small"
    DEFAULT_EMBEDDING_DIMENSION: int = 1536
    DEFAULT_EMBEDDING_PROVIDER: str = "openai"
    LOCAL_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    LOCAL_EMBEDDING_DIMENSION: int = 384

    # ============================================================
    # RAG SETTINGS
    # ============================================================
    RAG_CHUNK_SIZE: int = 1000
    RAG_CHUNK_OVERLAP: int = 200
    RAG_TOP_K: int = 5
    RAG_SIMILARITY_THRESHOLD: float = 0.7
    RAG_RERANK_ENABLED: bool = True
    RAG_RERANK_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    RAG_MAX_CONTEXT_TOKENS: int = 4000

    # Chunking strategies
    DEFAULT_CHUNKING_STRATEGY: str = "recursive"

    # ============================================================
    # FILE STORAGE
    # ============================================================
    STORAGE_PROVIDER: Literal["local", "s3", "minio", "gcs", "azure"] = "local"
    STORAGE_LOCAL_PATH: str = "./storage"
    STORAGE_MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100MB
    STORAGE_ALLOWED_TYPES: list[str] = [
        "application/pdf",
        "text/plain",
        "text/markdown",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/csv",
        "application/json",
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "audio/mpeg",
        "audio/wav",
        "audio/ogg",
        "video/mp4",
        "video/webm",
    ]

    # MinIO / S3
    MINIO_ENDPOINT: str | None = None
    MINIO_ACCESS_KEY: str | None = None
    MINIO_SECRET_KEY: str | None = None
    MINIO_BUCKET: str = "nexaai-files"
    MINIO_REGION: str = "us-east-1"
    MINIO_SECURE: bool = False

    # S3
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str = "us-east-1"
    AWS_S3_BUCKET: str | None = None

    # ============================================================
    # STRIPE BILLING
    # ============================================================
    STRIPE_API_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    STRIPE_PUBLISHABLE_KEY: str | None = None
    STRIPE_TRIAL_DAYS: int = 14

    # ============================================================
    # SENDGRID EMAIL
    # ============================================================
    SENDGRID_API_KEY: str | None = None
    SENDGRID_FROM_EMAIL: EmailStr | None = None
    SENDGRID_FROM_NAME: str | None = None

    # ============================================================
    # SENTRY
    # ============================================================
    SENTRY_DSN: HttpUrl | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    SENTRY_PROFILES_SAMPLE_RATE: float = 0.1

    # ============================================================
    # CELERY
    # ============================================================
    CELERY_BROKER_URL: str | None = None
    CELERY_RESULT_BACKEND: str | None = None
    CELERY_TASK_ALWAYS_EAGER: bool = False
    CELERY_TASK_EAGER_PROPAGATES: bool = False

    # ============================================================
    # MONITORING
    # ============================================================
    PROMETHEUS_ENABLED: bool = True
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    LOG_FORMAT: Literal["json", "console"] = "console"

    # ============================================================
    # FEATURE FLAGS
    # ============================================================
    FEATURE_RAG: bool = True
    FEATURE_FILE_UPLOAD: bool = True
    FEATURE_BILLING: bool = True
    FEATURE_API_KEYS: bool = True
    FEATURE_WORKSPACES: bool = True
    FEATURE_TEAMS: bool = True
    FEATURE_ANALYTICS: bool = True
    FEATURE_WEBHOOKS: bool = True

    # ============================================================
    # VALIDATION
    # ============================================================
    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        for host in self.DATABASE_URL.hosts():
            self._check_default_secret("DATABASE_URL password", host.get("password"))
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )
        return self


settings = Settings()  # type: ignore # ty: ignore[unused-ignore-comment]