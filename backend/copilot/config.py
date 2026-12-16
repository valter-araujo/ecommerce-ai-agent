"""Settings read from the .env file at the repository root.

Secrets are SecretStr, so printing the settings never shows their values.
"""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    mongodb_db: str = "retail_demo"
    mongodb_uri: SecretStr | None = None  # copilot_app (API runtime)
    mongodb_uri_retail_ro: SecretStr | None = None  # retail_ro (read-only: customers, orders, shipments)
    mongodb_uri_admin: SecretStr | None = None  # seed_admin (scripts only)

    openai_api_key: SecretStr | None = None
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536

    tenant_id: str = "myonlineretail"

    # Retrieval: vectorSearchScore (cosine mapped to 0..1) below this = "not found".
    # Starting value; calibrate on the real cluster with questions with and without a source.
    retrieval_min_score: float = 0.72
    retrieval_limit: int = 4
    # Retention: short-term checkpoints and long-term facts (days).
    short_term_ttl_days: int = 7
    long_term_ttl_days: int = 180
    embeddings_cache_path: Path = DATA_DIR / "embeddings.cache.json"


def get_settings() -> Settings:
    return Settings()
