from functools import lru_cache
from os import getenv


class Settings:
    def __init__(self) -> None:
        self.app_env = getenv("APP_ENV", "development").strip().lower()
        self.seed_dev_data = _flag("SEED_DEV_DATA", default=self.app_env == "development")
        self.allow_dev_fixtures = _flag("ALLOW_DEV_FIXTURES", default=self.app_env in {"development", "test"})
        self.real_ingestion_enabled = _flag("REAL_INGESTION_ENABLED", default=False)
        self.real_extraction_enabled = _flag("REAL_EXTRACTION_ENABLED", default=self.app_env in {"development", "test"})
        self.real_ask_enabled = _flag("REAL_ASK_ENABLED", default=True)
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
