from functools import lru_cache
from os import getenv
from urllib.parse import urlsplit


class Settings:
    def __init__(self) -> None:
        self.app_env = getenv("APP_ENV", "development").strip().lower()
        self.seed_dev_data = _flag("SEED_DEV_DATA", default=self.app_env == "development")
        self.allow_dev_fixtures = _flag("ALLOW_DEV_FIXTURES", default=self.app_env in {"development", "test"})
        self.real_ingestion_enabled = _flag("REAL_INGESTION_ENABLED", default=False)
        self.real_extraction_enabled = _flag("REAL_EXTRACTION_ENABLED", default=self.app_env in {"development", "test"})
        self.real_ask_enabled = _flag("REAL_ASK_ENABLED", default=True)
        self.llm_provider = getenv("LLM_PROVIDER", "heuristic").strip().lower()
        self.llm_model = getenv("LLM_MODEL", "").strip() or None
        self.anthropic_api_key = getenv("ANTHROPIC_API_KEY", "").strip() or None
        self.openai_api_key = getenv("OPENAI_API_KEY", "").strip() or None
        self.llm_request_timeout_seconds = _bounded_int(
            "LLM_REQUEST_TIMEOUT_SECONDS",
            default=45,
            minimum=5,
            maximum=300,
        )
        self.llm_max_retries = _bounded_int(
            "LLM_MAX_RETRIES",
            default=1,
            minimum=0,
            maximum=3,
        )
        self.ephemeral_run_ttl_hours = _bounded_int(
            "EPHEMERAL_RUN_TTL_HOURS",
            default=24,
            minimum=0,
            maximum=24 * 365,
        )
        self.ephemeral_cleanup_batch_size = _bounded_int(
            "EPHEMERAL_CLEANUP_BATCH_SIZE",
            default=100,
            minimum=1,
            maximum=1_000,
        )
        self.cors_origins = _cors_origins(
            getenv(
                "CORS_ORIGINS",
                "http://localhost:3000,http://127.0.0.1:3000",
            )
        )
        self.database_url = getenv(
            "DATABASE_URL",
            "postgresql+psycopg://evidence:evidence@localhost:5432/evidence_intelligence",
        )

    @property
    def is_staging_or_production(self) -> bool:
        return self.app_env in {"staging", "production", "prod", "real"}

    @property
    def seed_data_blocked(self) -> bool:
        return self.is_staging_or_production or self.real_ingestion_enabled


def _flag(name: str, *, default: bool) -> bool:
    value = getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _bounded_int(
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    raw = getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _cors_origins(raw: str) -> list[str]:
    origins: list[str] = []
    for item in raw.split(","):
        value = item.strip()
        if not value:
            continue
        if value == "*":
            raise ValueError("CORS_ORIGINS cannot contain '*' while credentialed CORS is enabled.")
        parsed = urlsplit(value)
        try:
            port = parsed.port
        except ValueError as exc:
            raise ValueError(f"Invalid CORS origin: {value!r}.") from exc
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                f"CORS_ORIGINS entries must be explicit http(s) origins without credentials, paths, queries, or fragments: {value!r}."
            )
        host = parsed.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        netloc = f"{host}:{port}" if port is not None else host
        origin = f"{parsed.scheme}://{netloc}"
        if origin not in origins:
            origins.append(origin)
    return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
