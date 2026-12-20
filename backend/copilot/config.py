"""Settings: plain configuration from .env, secrets from one file each in secrets/.

A secret is one value per file (secrets/<service>_<purpose>), readable only by
its owner. The code reads it from the path in <NAME>_FILE, or from
secrets/<name> by default; in the container, Compose mounts the files under
/run/secrets and sets the *_FILE variables. Secrets are SecretStr, so printing
the settings never shows their values.
"""

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
DATA_DIR = BACKEND_DIR / "data"
SECRETS_DIR = REPO_ROOT / "secrets"
DEFAULT_TENANT_ID = "myonlineretail"  # the fictional retailer; also used by the data generator

SECRET_NAMES = (
    "mongodb_copilot_app_password",  # user copilot_app (API runtime)
    "mongodb_retail_ro_password",  # user retail_ro (read-only: customers, orders, shipments)
    "mongodb_checkout_app_password",  # user checkout_app (live purchase: stock, orders, checkout_events)
    "mongodb_demo_reset_password",  # user demo_reset (the projector's Reset demo button)
    "mongodb_seed_admin_password",  # user seed_admin (scripts on the laptop only)
    "openai_api_key",  # LLM and embeddings
    "access_code_agent",  # opens the support-agent mode (projector)
    "access_code_customer",  # opens the customer mode (phone, inside the QR Code)
)
# WhatsApp channel (DIF-07, Meta Cloud API). Optional: without them the demo runs, only WhatsApp stays off.
WHATSAPP_SECRET_NAMES = (
    "meta_app_secret",  # checks Meta's webhook signature (X-Hub-Signature-256) and keys the session hash
    "meta_whatsapp_token",  # System user token: sends the replies through the Graph API
    "meta_webhook_verify_token",  # random, made by make whatsapp-verify-token; Meta sends it back once
)
# Read by the metrics collector on the VPS only (DIF-02), never by the API. Optional: without them the demo runs,
# only Grafana Cloud stays empty.
METRICS_SECRET_NAMES = (
    "mongodb_metrics_ro_password",  # user metrics_ro (clusterMonitor + read on local)
    "grafana_cloud_metrics_token",  # Grafana Cloud token, metrics:write only
)
# Voyage AI model API key (created in Atlas, endpoint ai.mongodb.com) for the long-term memory's semantic
# retrieval. The demo uses one key with Geography "Any"; the target architecture has one key per inference
# Geography (eu.ai.mongodb.com, us.ai.mongodb.com) so a customer's text is embedded in the customer's region.
# Optional: without it the long-term memory keeps listing the customer's facts, with no similarity search.
VOYAGE_SECRET_NAMES = ("voyage_api_key",)
ALL_SECRET_NAMES = SECRET_NAMES + WHATSAPP_SECRET_NAMES + METRICS_SECRET_NAMES + VOYAGE_SECRET_NAMES


class SecretFileError(ValueError):
    """A secret file exists but cannot be trusted: readable by others, empty or malformed."""


def secret_path(name: str) -> Path:
    return Path(os.environ.get(f"{name.upper()}_FILE", SECRETS_DIR / name))


def read_secret(name: str) -> SecretStr | None:
    """The secret's value, or None when its file does not exist."""
    path = secret_path(name)
    if not path.is_file():
        return None
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise SecretFileError(f"{path} can be read by other users; run: chmod 400 {path}")
    value = path.read_text(encoding="utf-8").removesuffix("\n")
    if not value or any(character.isspace() for character in value):
        raise SecretFileError(f"{path} is empty or contains spaces; save it again with make secret")
    return SecretStr(value)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore", env_ignore_empty=True
    )

    # Where the cluster is, without user or password, e.g. mongodb+srv://retail-demo.xxxx.mongodb.net
    mongodb_host: str | None = None
    mongodb_db: str = "retail_demo"
    mongodb_app_user: str = "copilot_app"
    mongodb_retail_user: str = "retail_ro"
    mongodb_admin_user: str = "seed_admin"
    mongodb_checkout_user: str = "checkout_app"
    mongodb_demo_reset_user: str = "demo_reset"
    mongodb_metrics_user: str = (
        "metrics_ro"  # the metrics collector on the VPS (DIF-02); its password is read by check_env only
    )

    mongodb_copilot_app_password: SecretStr | None = None
    mongodb_retail_ro_password: SecretStr | None = None
    mongodb_checkout_app_password: SecretStr | None = None
    mongodb_demo_reset_password: SecretStr | None = None
    mongodb_seed_admin_password: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    access_code_agent: SecretStr | None = None
    access_code_customer: SecretStr | None = None
    meta_app_secret: SecretStr | None = None
    meta_whatsapp_token: SecretStr | None = None
    meta_webhook_verify_token: SecretStr | None = None
    voyage_api_key: SecretStr | None = None
    # Public address of the screen; the QR Code points here.
    public_url: str = "http://localhost:5173"
    # WhatsApp channel (DIF-07, Meta Cloud API test number), off until the id below and the three Meta secrets exist.
    # Phone number id: App Dashboard -> WhatsApp -> API Setup (identifies the number, not a secret).
    meta_phone_number_id: str | None = None
    # Graph API version of the send URL; the WhatsApp text-message docs used v26.0 (read Dec 18, 2026).
    meta_graph_version: str = "v26.0"
    # Replies the API may send per process: stops a loop from sending without end.
    whatsapp_reply_budget: int = 200
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    # Voice input (DIF-08). OpenAI's recommended model for recorded speech, USD 0.0045 per minute
    # (developers.openai.com, read Dec 17, 2026); whisper-1 and gpt-4o-*-transcribe shut down Feb 26, 2027.
    transcription_model: str = "gpt-transcribe"
    transcription_usd_per_minute: float = 0.0045
    # PUB-03: visitors have no message limit; past this estimated LLM + voice spend per day (BRT) their
    # questions pause until midnight. The support agent on the projector never pauses.
    public_daily_budget_usd: float = 3.0
    embedding_dimensions: int = 1536
    # Long-term memory's semantic retrieval (on with voyage_api_key): Voyage AI through Atlas, ai.mongodb.com.
    # voyage-4: USD 0.06 per million tokens after 200M free tokens (docs.voyageai.com/docs/pricing, Dec 19, 2026).
    memory_embedding_model: str = "voyage-4"
    memory_embedding_dimensions: int = 1024  # voyage-4 default; also 256, 512, 2048
    memory_recall_limit: int = 3  # facts closest to the question, listed first for the LLM

    tenant_id: str = DEFAULT_TENANT_ID

    # Retrieval: vectorSearchScore (cosine mapped to 0..1) below this = "not found".
    # Starting value; calibrate on the real cluster with questions with and without a source.
    retrieval_min_score: float = 0.72
    retrieval_limit: int = 4
    # Second stage: Atlas Native Reranking ($rerank, Voyage AI); "" turns it off. Needs the project setting
    # «Native Reranking» on; without it, retrieval falls back to the vector search and its floor above.
    # Measured on the M10 (Dec 19, 2026), 35 questions en/pt-BR: rerank-3-lite put the right chunk first in
    # 30/30 (vector alone: 26/30 reached the LLM), no chunk kept for the 5 questions without a source,
    # +223 ms median. Inference runs in a US region (Atlas notice). USD 0.02 per million tokens.
    retrieval_rerank_model: str = "rerank-3-lite"
    retrieval_rerank_candidates: int = 20
    retrieval_rerank_min_score: float = 0.60  # measured gap: no-source top <= 0.49, with source >= 0.66
    # Retention: short-term checkpoints and long-term facts (days).
    short_term_ttl_days: int = 7
    long_term_ttl_days: int = 180
    trace_ttl_days: int = 30  # agent_traces: covers the dry run, the demo and some slack
    # Estimated cost in each trace: USD per million tokens of llm_model. Price announced by OpenAI
    # for gpt-4o-mini; check the current pricing page before quoting it.
    llm_price_input_usd_per_million: float = 0.15
    llm_price_output_usd_per_million: float = 0.60
    # Short commit of the running code, set by deploy (images are tagged with it); "dev" elsewhere.
    app_version: str = "dev"
    # Prometheus /metrics of the agent (DIF-02), on its own port inside the Docker network; 0 turns it off.
    metrics_port: int = 9464
    embeddings_cache_path: Path = DATA_DIR / "embeddings.cache.json"
    # live = call OpenAI; record = call it and save each result; replay = answer from the saved
    # results, without OpenAI (fallback when the network or the LLM fails). See copilot/replay.py.
    llm_mode: Literal["live", "record", "replay"] = "live"
    replay_path: Path = DATA_DIR / "replay.json"

    def missing_whatsapp_settings(self) -> list[str]:
        """What the WhatsApp channel still needs; empty when it can start."""
        missing = [name for name in WHATSAPP_SECRET_NAMES if getattr(self, name) is None]
        return missing if self.meta_phone_number_id else ["META_PHONE_NUMBER_ID (.env)", *missing]

    @property
    def app_user(self) -> "DbUser":
        return DbUser("app", self.mongodb_app_user, "mongodb_copilot_app_password", self.mongodb_copilot_app_password)

    @property
    def retail_user(self) -> "DbUser":
        return DbUser(
            "retail_ro", self.mongodb_retail_user, "mongodb_retail_ro_password", self.mongodb_retail_ro_password
        )

    @property
    def checkout_user(self) -> "DbUser":
        return DbUser(
            "checkout",
            self.mongodb_checkout_user,
            "mongodb_checkout_app_password",
            self.mongodb_checkout_app_password,
        )

    @property
    def demo_reset_user(self) -> "DbUser":
        return DbUser(
            "reset", self.mongodb_demo_reset_user, "mongodb_demo_reset_password", self.mongodb_demo_reset_password
        )

    def metrics_user(self) -> "DbUser":
        """Never part of the API: the collector reads the password from its own secret file. check_env tests it."""
        name = "mongodb_metrics_ro_password"
        return DbUser("metrics", self.mongodb_metrics_user, name, read_secret(name))

    @property
    def admin_user(self) -> "DbUser":
        return DbUser("admin", self.mongodb_admin_user, "mongodb_seed_admin_password", self.mongodb_seed_admin_password)


@dataclass(frozen=True)
class DbUser:
    label: str  # names the client in Atlas logs: retail-copilot-<label>
    username: str
    secret_name: str  # file in secrets/ that holds the password
    password: SecretStr | None


def get_settings() -> Settings:
    names = SECRET_NAMES + WHATSAPP_SECRET_NAMES + VOYAGE_SECRET_NAMES
    secrets = {name: value for name in names if (value := read_secret(name)) is not None}
    return Settings(**secrets)
