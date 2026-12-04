"""Application configuration using Pydantic Settings."""
import json
import secrets
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlsplit

from pydantic import EmailStr, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings


_DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
_DEFAULT_OLLAMA_LLM_MODEL = "phi3:mini"
_DEFAULT_OLLAMA_EMBEDDING_MODEL = "nomic-embed-text"
_DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"


@dataclass(frozen=True)
class OllamaRuntimeConfig:
    enabled: bool
    base_url: str
    api_key: Optional[str]
    llm_model: str
    fallback_model: Optional[str]
    embedding_model: str
    timeout: int
    connect_timeout: int
    read_timeout: int
    write_timeout: int
    pool_timeout: int
    embedding_timeout: int
    embedding_batch_size: int
    max_concurrent_requests: int


@dataclass(frozen=True)
class OpenAIRuntimeConfig:
    api_key: Optional[str]
    base_url: Optional[str]
    llm_model: str
    embedding_api_key: Optional[str]
    embedding_base_url: Optional[str]
    embedding_model: str
    timeout: int


@dataclass(frozen=True)
class EmbeddingRuntimeConfig:
    provider: str
    dimension: int
    batch_size: int
    fallback_enabled: bool
    fallback_max_retries: int
    cohere_api_key: Optional[str]
    cohere_model: str
    bge_model: str


@dataclass(frozen=True)
class LLMRuntimeConfig:
    provider: str
    use_fallback: bool
    temperature: float
    max_tokens: int
    openai_model: str
    ollama_model: str


@dataclass(frozen=True)
class AIRuntimeConfig:
    ollama: OllamaRuntimeConfig
    openai: OpenAIRuntimeConfig
    embeddings: EmbeddingRuntimeConfig
    llm: LLMRuntimeConfig


def _normalize_provider(value: Optional[str], *, allowed: set[str], default: str) -> str:
    provider = (value or default).strip().lower()
    return provider if provider in allowed else default

"""
def _normalize_ollama_base_url(value: Optional[str]) -> str:
    base_url = (value or _DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")
    if not base_url or base_url == "https://ollama.com":
        return _DEFAULT_OLLAMA_BASE_URL
    return base_url
"""
def _normalize_ollama_base_url(value: Optional[str]) -> str:
    base_url = (value or _DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")
    if not base_url:
        return _DEFAULT_OLLAMA_BASE_URL

    # Accept valid local or cloud endpoints
    if base_url in {"https://ollama.com", "https://ollama.com/api"}:
        return "https://ollama.com/api"

    return base_url

def _normalize_secret(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    secret = str(value).strip()
    if not secret:
        return None

    lowered = secret.lower()
    placeholder_markers = (
        "...",
        "your-",
        "placeholder",
        "example",
        "set your",
        "changeme",
        "replace-me",
        "replace-with",
        "required",
    )
    if any(marker in lowered for marker in placeholder_markers):
        return None
    return secret


def _normalize_optional_string(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _coerce_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off"}:
            return False
    return default


def _coerce_int(value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _coerce_float(value: Any, default: float) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _build_ollama_headers(api_key: Optional[str], *, include_content_type: bool = True) -> dict[str, str]:
    headers: dict[str, str] = {}
    if include_content_type:
        headers["Content-Type"] = "application/json"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def build_ai_runtime_config(source: object) -> AIRuntimeConfig:
    """Build a normalized AI runtime view from a settings-like object."""
    llm_provider = _normalize_provider(
        getattr(source, "LLM_PROVIDER", "ollama"),
        allowed={"ollama", "openai"},
        default="ollama",
    )
    embedding_provider = _normalize_provider(
        getattr(source, "EMBEDDING_PROVIDER", "ollama"),
        allowed={"ollama", "openai", "cohere", "bge", "jina", "api"},
        default="ollama",
    )
    ollama_base_url = _normalize_ollama_base_url(getattr(source, "OLLAMA_BASE_URL", _DEFAULT_OLLAMA_BASE_URL))
    ollama_llm_model = getattr(source, "OLLAMA_MODEL", _DEFAULT_OLLAMA_LLM_MODEL) or _DEFAULT_OLLAMA_LLM_MODEL
    ollama_embedding_model = (
        getattr(source, "OLLAMA_EMBEDDING_MODEL", _DEFAULT_OLLAMA_EMBEDDING_MODEL)
        or _DEFAULT_OLLAMA_EMBEDDING_MODEL
    )
    openai_api_key = _normalize_secret(getattr(source, "OPENAI_API_KEY", None))
    openai_base_url = _normalize_optional_string(getattr(source, "OPENAI_BASE_URL", None))
    embedding_api_key = (
        _normalize_secret(getattr(source, "EMBEDDING_API_KEY", None))
        or _normalize_secret(getattr(source, "JINA_API_KEY", None))
        or openai_api_key
    )
    embedding_base_url = (
        _normalize_optional_string(getattr(source, "EMBEDDING_BASE_URL", None))
        or openai_base_url
    )

    openai_llm_model = (
        getattr(source, "OPENAI_LLM_MODEL", None)
        or getattr(source, "OPENAI_MODEL", None)
        or _DEFAULT_OPENAI_MODEL
    )
    embedding_model = (
        getattr(source, "EMBEDDING_MODEL", None)
        or (
            getattr(source, "JINA_EMBEDDING_MODEL", None)
            if embedding_provider == "jina"
            else None
        )
        or getattr(source, "OPENAI_EMBEDDING_MODEL", None)
        or "text-embedding-3-small"
    )

    ollama = OllamaRuntimeConfig(
        enabled=_coerce_bool(getattr(source, "OLLAMA_ENABLED", True), True),
        base_url=ollama_base_url,
        api_key=_normalize_secret(getattr(source, "OLLAMA_API_KEY", None)),
        llm_model=ollama_llm_model,
        fallback_model=getattr(source, "OLLAMA_FALLBACK_MODEL", None) or None,
        embedding_model=ollama_embedding_model,
        timeout=_coerce_int(getattr(source, "OLLAMA_TIMEOUT", 150), 150),
        connect_timeout=_coerce_int(getattr(source, "OLLAMA_CONNECT_TIMEOUT", 10), 10),
        read_timeout=_coerce_int(
            getattr(source, "OLLAMA_READ_TIMEOUT", getattr(source, "OLLAMA_TIMEOUT", 150)),
            150,
        ),
        write_timeout=_coerce_int(getattr(source, "OLLAMA_WRITE_TIMEOUT", 30), 30),
        pool_timeout=_coerce_int(getattr(source, "OLLAMA_POOL_TIMEOUT", 30), 30),
        embedding_timeout=_coerce_int(
            getattr(source, "OLLAMA_EMBED_TIMEOUT", getattr(source, "OLLAMA_TIMEOUT", 150)),
            150,
        ),
        embedding_batch_size=_coerce_int(
            getattr(source, "OLLAMA_EMBED_BATCH_SIZE", getattr(source, "EMBEDDING_BATCH_SIZE", 32)),
            32,
        ),
        max_concurrent_requests=_coerce_int(getattr(source, "OLLAMA_MAX_CONCURRENT_REQUESTS", 2), 2),
    )
    openai = OpenAIRuntimeConfig(
        api_key=openai_api_key,
        base_url=openai_base_url,
        llm_model=openai_llm_model,
        embedding_api_key=embedding_api_key,
        embedding_base_url=embedding_base_url,
        embedding_model=embedding_model,
        timeout=_coerce_int(getattr(source, "OPENAI_TIMEOUT", 30), 30),
    )
    embeddings = EmbeddingRuntimeConfig(
        provider=embedding_provider,
        dimension=_coerce_int(getattr(source, "EMBEDDING_DIMENSION", 2048), 2048),
        batch_size=_coerce_int(getattr(source, "EMBEDDING_BATCH_SIZE", 100), 100),
        fallback_enabled=_coerce_bool(getattr(source, "EMBEDDING_FALLBACK_ENABLED", False), False),
        fallback_max_retries=_coerce_int(getattr(source, "EMBEDDING_FALLBACK_MAX_RETRIES", 2), 2),
        cohere_api_key=_normalize_secret(getattr(source, "COHERE_API_KEY", None)),
        cohere_model=getattr(source, "COHERE_EMBEDDING_MODEL", "embed-english-v3.0") or "embed-english-v3.0",
        bge_model=getattr(source, "BGE_MODEL_NAME", "BAAI/bge-small-en-v1.5") or "BAAI/bge-small-en-v1.5",
    )
    llm = LLMRuntimeConfig(
        provider=llm_provider,
        use_fallback=_coerce_bool(getattr(source, "LLM_USE_FALLBACK", True), True),
        temperature=_coerce_float(getattr(source, "LLM_TEMPERATURE", 0.3), 0.3),
        max_tokens=_coerce_int(getattr(source, "LLM_MAX_TOKENS", 1000), 1000),
        openai_model=openai_llm_model,
        ollama_model=ollama_llm_model,
    )
    return AIRuntimeConfig(
        ollama=ollama,
        openai=openai,
        embeddings=embeddings,
        llm=llm,
    )


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Application
    APP_NAME: str = "Anfinity API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = Field(default=True)
    
    # Security
    JWT_SECRET: str = Field(default="")  # MUST be set in production via env
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    JWT_ISSUER: str = "anfinity-api"
    JWT_AUDIENCE: str = "anfinity-clients"
    ENCRYPTION_KEY: Optional[str] = None
    AUTOMATION_INTERNAL_TOKEN: Optional[str] = None
    AUTOMATION_WEBHOOK_SECRET: Optional[str] = None
    FRONTEND_URL: str = Field(default="http://localhost:5173")
    PASSWORD_RESET_ENABLED: bool = False
    PASSWORD_RESET_EMAIL_FROM: EmailStr | None = None
    PASSWORD_RESET_RESEND_API_KEY: SecretStr | None = None
    PASSWORD_RESET_TTL_MINUTES: int = Field(default=30, ge=5, le=60)
    INTEGRATIONS_OAUTH_REDIRECT_BASE_URL: Optional[str] = None
    AUTH_OAUTH_REDIRECT_BASE_URL: Optional[str] = None
    
    # CORS - configure for production
    CORS_ORIGINS: list[str] = Field(
        default=["http://localhost:3000", "http://localhost:5173"]
    )
    CORS_CREDENTIALS: bool = True
    CORS_METHODS: list[str] = Field(
        default=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    )
    CORS_HEADERS: list[str] = Field(
        default=["*"]
    )
    
    # Database
    DATABASE_URL: str = Field(default="postgresql://postgres:postgres@localhost:5432/anfinity")
    DATABASE_POOL_SIZE: int = 30  # Increased from 20 for concurrent load testing
    DATABASE_MAX_OVERFLOW: int = 20  # Increased from 10 for concurrent load testing
    
    # Redis
    REALTIME_SERVICE_SECRET: str = Field(default="")
    REDIS_URL: str = Field(default="redis://localhost:6379/0")

    # Celery
    CELERY_TASK_TIME_LIMIT: int = 3600
    CELERY_TASK_SOFT_TIME_LIMIT: int = 3300
    CELERY_TASK_DEFAULT_RETRY_DELAY: int = 60
    CELERY_RETRY_BASE_SECONDS: int = 60
    CELERY_RETRY_MAX_SECONDS: int = 900
    CELERY_RESULT_EXPIRES: int = 86400
    CELERY_WORKER_POOL: str = Field(default="solo")
    CELERY_WORKER_PREFETCH_MULTIPLIER: int = 1
    CELERY_WORKER_MAX_TASKS_PER_CHILD: int = 100
    CELERY_BROKER_VISIBILITY_TIMEOUT: int = 7200
    CELERY_BROKER_SOCKET_TIMEOUT: int = 30
    CELERY_BROKER_SOCKET_CONNECT_TIMEOUT: int = 30
    
    # Qdrant Vector DB
    QDRANT_URL: str = Field(default="http://localhost:6333")
    QDRANT_API_KEY: Optional[str] = None
    QDRANT_COLLECTION_PREFIX: str = "anfinity"
    QDRANT_REQUIRED: bool = Field(default=True)  # Fail-fast if Qdrant unavailable (set to False for development without Qdrant)
    QDRANT_UPSERT_BATCH_SIZE: int = 256
    
    # S3 Storage
    AWS_ACCESS_KEY_ID: str = Field(default="")  # Set via env variable
    AWS_SECRET_ACCESS_KEY: str = Field(default="")  # Set via env variable
    S3_ENDPOINT_URL: Optional[str] = Field(default="http://localhost:9000")
    S3_BUCKET_NAME: str = Field(default="anfinity")
    S3_REGION: str = Field(default="us-east-1")
    S3_CREATE_BUCKET: Optional[bool] = None
    
    # LLM - Provider Selection (Primary)
    # FIX: Changed default from "openai" to "ollama" (more reliable locally, avoids quota conflicts)
    LLM_PROVIDER: str = Field(default="ollama")  # ollama (primary), openai (fallback)
    
    # LLM - OpenAI
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_BASE_URL: Optional[str] = None
    OPENAI_LLM_MODEL: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_TIMEOUT: int = 30  # seconds
    
    # LLM - Ollama (Primary)
    OLLAMA_ENABLED: bool = Field(default=True)  # Enable Ollama
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434")  # Ollama server URL
    OLLAMA_API_KEY: Optional[str] = None
    OLLAMA_MODEL: str = Field(default=_DEFAULT_OLLAMA_LLM_MODEL)
    OLLAMA_FALLBACK_MODEL: Optional[str] = None
    OLLAMA_TIMEOUT: int = 150  # 120-180s for phi3 with context (was 60s, causing timeouts)
    OLLAMA_CONNECT_TIMEOUT: int = 10
    OLLAMA_READ_TIMEOUT: int = 150
    OLLAMA_WRITE_TIMEOUT: int = 30
    OLLAMA_POOL_TIMEOUT: int = 30
    OLLAMA_EMBED_TIMEOUT: int = 150
    OLLAMA_EMBED_BATCH_SIZE: int = 48
    OLLAMA_MAX_CONCURRENT_REQUESTS: int = 2
    
    # LLM Settings
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 1000
    LLM_USE_FALLBACK: bool = True  # Enable fallback on provider errors
    THINKING_SESSION_SYNTHESIS_MODEL: str = "gpt-4o"
    THINKING_SESSION_SYNTHESIS_TIMEOUT_SECONDS: int = 90
    ONBOARDING_ACCELERATOR_MODEL: str = "gpt-4o"
    ONBOARDING_ACCELERATOR_MAX_TOKENS: int = 2800
    GRAPH_CLUSTER_SYNC_TOKEN: Optional[str] = None
    
    # Embeddings
    # Default embedding provider (can be 'ollama', 'openai', 'cohere', 'bge', 'jina', or 'api')
    EMBEDDING_PROVIDER: str = Field(default="jina")
    # Native OpenAI model name used only when EMBEDDING_* does not specify an OpenAI-compatible model.
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    # Generic embedding settings for OpenAI-compatible providers (Jina, DeepInfra, etc.)
    EMBEDDING_API_KEY: Optional[str] = None
    EMBEDDING_BASE_URL: Optional[str] = Field(default="https://api.jina.ai/v1")
    EMBEDDING_MODEL: str = Field(default="jina-embeddings-v4")
    # Jina-specific settings (optional)
    JINA_API_KEY: Optional[str] = None
    JINA_EMBEDDING_MODEL: str = "jina-embeddings-v4"
    COHERE_API_KEY: Optional[str] = None
    COHERE_EMBEDDING_MODEL: str = "embed-english-v3.0"
    BGE_MODEL_NAME: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_DIMENSION: int = 2048  # Jina embeddings v4 default dimension; use 768 for nomic-embed-text
    EMBEDDING_BATCH_SIZE: int = 100
    
    # Cross-provider fallback is opt-in because vector dimensions must match existing collections.
    EMBEDDING_FALLBACK_ENABLED: bool = Field(default=False)
    EMBEDDING_FALLBACK_MAX_RETRIES: int = Field(default=2)  # Max retries before fallback
    OLLAMA_EMBEDDING_MODEL: str = Field(default="nomic-embed-text")  # Ollama embedding model
    
    # Chunking
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 100
    CHUNK_MAX_TOKENS: int = 800
    RAG_MAX_CONTEXT_CHUNKS: int = 4
    RAG_MAX_CHUNK_CHARS: int = 1200
    RAG_MAX_TOTAL_CONTEXT_CHARS: int = 4500
    RAG_COMPACT_CONTEXT_CHARS: int = 2200
    
    # Connectors
    SLACK_CLIENT_ID: Optional[str] = None
    SLACK_CLIENT_SECRET: Optional[str] = None
    NOTION_CLIENT_ID: Optional[str] = None
    NOTION_CLIENT_SECRET: Optional[str] = None
    GOOGLE_CLIENT_ID: Optional[str] = None
    GOOGLE_CLIENT_SECRET: Optional[str] = None
    GOOGLE_REDIRECT_PATH: str = "/connectors/oauth/google/callback"
    GOOGLE_AUTH_REDIRECT_PATH: str = "/auth/google/callback"
    GITHUB_CLIENT_ID: Optional[str] = None
    GITHUB_CLIENT_SECRET: Optional[str] = None

    # Billing / Stripe
    STRIPE_SECRET_KEY: Optional[str] = None
    STRIPE_PUBLISHABLE_KEY: Optional[str] = None
    STRIPE_WEBHOOK_SECRET: Optional[str] = None
    STRIPE_PORTAL_RETURN_URL: str = Field(default="http://localhost:5173")
    STRIPE_PRICE_ID_PRO_MONTHLY: Optional[str] = None
    STRIPE_PRICE_ID_PRO_ANNUAL: Optional[str] = None
    STRIPE_PRICE_ID_TEAM_MONTHLY: Optional[str] = None
    STRIPE_PRICE_ID_TEAM_ANNUAL: Optional[str] = None
    STRIPE_PRICE_ID_ENTERPRISE_MONTHLY: Optional[str] = None
    STRIPE_PRICE_ID_ENTERPRISE_ANNUAL: Optional[str] = None

    # Competitive Intelligence
    COMPETITIVE_JINA_READER_BASE_URL: str = "https://r.jina.ai"
    COMPETITIVE_JINA_TIMEOUT_SECONDS: int = 20
    COMPETITIVE_JINA_MAX_RETRIES: int = 2
    COMPETITIVE_ANALYSIS_MODEL: str = "gpt-4o-mini"
    COMPETITIVE_HIGH_URGENCY_THRESHOLD: float = 0.75
    COMPETITIVE_MEDIUM_URGENCY_THRESHOLD: float = 0.45
    COMPETITIVE_MONITOR_INTERVAL_SECONDS: int = 3600
    COMPETITIVE_SOURCE_LEASE_MINUTES: int = 10
    
    # Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW: int = 60
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_SKIP_LOCALHOST_IN_DEVELOPMENT: bool = True
    
    # File Upload
    MAX_FILE_SIZE_MB: int = 50
    ALLOWED_FILE_TYPES: list[str] = Field(
        default=[
            "application/pdf",
            "text/plain",
            "text/markdown",
            "text/x-markdown",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ]
    )
    
    class Config:
        env_file = ".env"
        case_sensitive = True

    @field_validator("CORS_ORIGINS", "CORS_METHODS", "CORS_HEADERS", "ALLOWED_FILE_TYPES", mode="before")
    @classmethod
    def _parse_env_list(cls, value: Any) -> Any:
        """Accept JSON arrays or comma-separated strings for list env vars."""
        if value is None or isinstance(value, list):
            return value
        if isinstance(value, (tuple, set)):
            return list(value)
        if not isinstance(value, str):
            return value

        raw_value = value.strip()
        if not raw_value:
            return []

        if raw_value.startswith("["):
            try:
                parsed = json.loads(raw_value)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]

        return [item.strip() for item in raw_value.split(",") if item.strip()]

    @field_validator(
        "ENCRYPTION_KEY",
        "AUTOMATION_INTERNAL_TOKEN",
        "AUTOMATION_WEBHOOK_SECRET",
        "INTEGRATIONS_OAUTH_REDIRECT_BASE_URL",
        "AUTH_OAUTH_REDIRECT_BASE_URL",
        "QDRANT_API_KEY",
        "S3_ENDPOINT_URL",
        "OPENAI_API_KEY",
        "OLLAMA_API_KEY",
        "OLLAMA_FALLBACK_MODEL",
        "EMBEDDING_API_KEY",
        "EMBEDDING_BASE_URL",
        "JINA_API_KEY",
        "COHERE_API_KEY",
        "SLACK_CLIENT_ID",
        "SLACK_CLIENT_SECRET",
        "NOTION_CLIENT_ID",
        "NOTION_CLIENT_SECRET",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GITHUB_CLIENT_ID",
        "GITHUB_CLIENT_SECRET",
        "STRIPE_SECRET_KEY",
        "STRIPE_PUBLISHABLE_KEY",
        "STRIPE_WEBHOOK_SECRET",
        "STRIPE_PRICE_ID_PRO_MONTHLY",
        "STRIPE_PRICE_ID_PRO_ANNUAL",
        "STRIPE_PRICE_ID_TEAM_MONTHLY",
        "STRIPE_PRICE_ID_TEAM_ANNUAL",
        "STRIPE_PRICE_ID_ENTERPRISE_MONTHLY",
        "STRIPE_PRICE_ID_ENTERPRISE_ANNUAL",
        "GRAPH_CLUSTER_SYNC_TOKEN",
        mode="before",
    )
    @classmethod
    def _normalize_optional_env_value(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, str):
            return value
        return _normalize_secret(value)

    @field_validator("JWT_SECRET", mode="before")
    @classmethod
    def _normalize_jwt_secret(cls, value: Any) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            return str(value)
        return _normalize_secret(value) or ""

    @field_validator("PASSWORD_RESET_EMAIL_FROM", mode="before")
    @classmethod
    def _normalize_password_reset_sender(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("DEBUG", mode="before")
    @classmethod
    def _normalize_debug(cls, value):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"release", "prod", "production", "off", "no", "false", "0"}:
                return False
            if normalized in {"dev", "debug", "development", "on", "yes", "true", "1"}:
                return True
        return value
    
    def __init__(self, **data):
        """Initialize settings and validate/fix OLLAMA_BASE_URL."""
        super().__init__(**data)

        if self.PASSWORD_RESET_ENABLED:
            if not (
                self.PASSWORD_RESET_EMAIL_FROM
                and self.PASSWORD_RESET_RESEND_API_KEY
                and self.PASSWORD_RESET_RESEND_API_KEY.get_secret_value().strip()
            ):
                raise ValueError("Password reset requires a sender email and a Resend API key")
            origin = urlsplit(self.FRONTEND_URL)
            local_http = (
                self.ENVIRONMENT == "development"
                and origin.scheme == "http"
                and origin.hostname in {"localhost", "127.0.0.1", "::1"}
            )
            if (
                not origin.hostname
                or (origin.scheme != "https" and not local_http)
                or origin.username is not None
                or origin.path not in {"", "/"}
                or origin.query
                or origin.fragment
                or any(char.isspace() or char == "\\" for char in self.FRONTEND_URL)
            ):
                raise ValueError("Password reset requires FRONTEND_URL to be a trusted HTTPS origin")
            # Check the port syntax before accepting the origin.
            _ = origin.port

        if not self.JWT_SECRET:
            if self.ENVIRONMENT == "production":
                raise ValueError("JWT_SECRET must be set in production")
            self.JWT_SECRET = secrets.token_urlsafe(64)

        if self.ENVIRONMENT == "production":
            # Never use Ollama in production unless explicitly allowed.
            self.OLLAMA_ENABLED = False
            self.LLM_PROVIDER = "openai"
            if str(self.EMBEDDING_PROVIDER or "").lower() == "ollama":
                self.EMBEDDING_PROVIDER = "openai"
            self.LLM_USE_FALLBACK = False

        if self.ENVIRONMENT == "production":
            missing_settings: list[str] = []
            if not _normalize_secret(self.ENCRYPTION_KEY):
                missing_settings.append("ENCRYPTION_KEY")
            if not _normalize_secret(self.FRONTEND_URL):
                missing_settings.append("FRONTEND_URL")
            if not self.CORS_ORIGINS:
                missing_settings.append("CORS_ORIGINS")
            if "*" in self.CORS_ORIGINS:
                raise ValueError("CORS_ORIGINS must not contain '*' in production")
            if not _normalize_secret(self.DATABASE_URL):
                missing_settings.append("DATABASE_URL")
            if not _normalize_secret(self.REDIS_URL):
                missing_settings.append("REDIS_URL")
            if self.QDRANT_REQUIRED and not _normalize_secret(self.QDRANT_URL):
                missing_settings.append("QDRANT_URL")
            if not _normalize_secret(self.AWS_ACCESS_KEY_ID):
                missing_settings.append("AWS_ACCESS_KEY_ID")
            if not _normalize_secret(self.AWS_SECRET_ACCESS_KEY):
                missing_settings.append("AWS_SECRET_ACCESS_KEY")
            if not _normalize_secret(self.S3_BUCKET_NAME):
                missing_settings.append("S3_BUCKET_NAME")

            if self.LLM_PROVIDER == "openai" and not _normalize_secret(self.OPENAI_API_KEY):
                missing_settings.append("OPENAI_API_KEY")
            if str(self.EMBEDDING_PROVIDER or "").lower() in {"openai", "jina", "api"}:
                has_embedding_key = (
                    _normalize_secret(self.EMBEDDING_API_KEY)
                    or _normalize_secret(self.JINA_API_KEY)
                    or _normalize_secret(self.OPENAI_API_KEY)
                )
                if not has_embedding_key:
                    missing_settings.append("EMBEDDING_API_KEY")
            if self.EMBEDDING_PROVIDER == "cohere" and not _normalize_secret(self.COHERE_API_KEY):
                missing_settings.append("COHERE_API_KEY")

            if missing_settings:
                raise ValueError(
                    "Missing required production settings: "
                    + ", ".join(dict.fromkeys(missing_settings))
                )
        
        # Fix common misconfiguration: OLLAMA_BASE_URL pointing to public website
        """
        if self.OLLAMA_BASE_URL == "https://ollama.com":
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(
                "⚠️  CRITICAL CONFIG ERROR: OLLAMA_BASE_URL is set to public website 'https://ollama.com' "
                "instead of local server. Fixing to 'http://localhost:11434'."
            )
            self.OLLAMA_BASE_URL = "http://localhost:11434"
            logger.info(
                "✓ Fixed OLLAMA_BASE_URL to 'http://localhost:11434'. "
                "Please update your .env or environment variable to make this permanent."
            )
        """
        if self.OLLAMA_BASE_URL.rstrip("/") == "https://ollama.com":
            self.OLLAMA_BASE_URL = "https://ollama.com/api"

    @property
    def ai_runtime(self) -> AIRuntimeConfig:
        """Normalized AI runtime config used by provider-backed services."""
        return build_ai_runtime_config(self)


# Global settings instance
settings = Settings()


def get_ai_runtime_config() -> AIRuntimeConfig:
    """Return the centralized AI runtime configuration for the current process."""
    return settings.ai_runtime


def build_ollama_request_headers(
    source: object,
    *,
    include_content_type: bool = True,
) -> dict[str, str]:
    """Build normalized Ollama HTTP headers from a settings-like object."""
    runtime = build_ai_runtime_config(source)
    return _build_ollama_headers(runtime.ollama.api_key, include_content_type=include_content_type)


def get_ollama_request_headers(*, include_content_type: bool = True) -> dict[str, str]:
    """Return centralized Ollama headers for the current process."""
    return build_ollama_request_headers(settings, include_content_type=include_content_type)
