"""Settings: plain configuration from .env, secrets from one file each in secrets/.

Precedence, highest first: environment variables, secrets/<name> files, .env.
Secrets are SecretStr, so printing the settings never shows their values.
In the container, SECRETS_DIR points to /run/secrets (Docker Compose secrets).
"""

import os
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATA_DIR = BACKEND_DIR / "data"
DEFAULT_TENANT_ID = "myonlineretail"  # the fictional retailer; also used by the data generator

# Each one is a file named after the field, e.g. secrets/openai_api_key.
SECRET_NAMES = ("mongodb_uri", "mongodb_uri_retail_ro", "mongodb_uri_admin", "openai_api_key")


def secrets_dir() -> Path:
    return Path(os.environ.get("SECRETS_DIR", REPO_ROOT / "secrets"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings,
                                   file_secret_settings) -> tuple[PydanticBaseSettingsSource, ...]:
        # A secret file beats a leftover line in .env, so .env can never shadow it.
        return init_settings, env_settings, file_secret_settings, dotenv_settings

    mongodb_db: str = "retail_demo"
    mongodb_uri: SecretStr | None = None  # copilot_app (API runtime)
    mongodb_uri_retail_ro: SecretStr | None = None  # retail_ro (read-only: customers, orders, shipments)
    mongodb_uri_admin: SecretStr | None = None  # seed_admin (scripts only)

    openai_api_key: SecretStr | None = None
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    tenant_id: str = DEFAULT_TENANT_ID

    # Retrieval: vectorSearchScore (cosine mapped to 0..1) below this = "not found".
    # Starting value; calibrate on the real cluster with questions with and without a source.
    retrieval_min_score: float = 0.72
    retrieval_limit: int = 4
    # Retention: short-term checkpoints and long-term facts (days).
    short_term_ttl_days: int = 7
    long_term_ttl_days: int = 180
    embeddings_cache_path: Path = DATA_DIR / "embeddings.cache.json"


def get_settings() -> Settings:
    folder = secrets_dir()
    return Settings(_secrets_dir=folder if folder.is_dir() else None)
