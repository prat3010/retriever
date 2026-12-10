import base64
import logging
import math
import os
import secrets
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("api")

DEPLOYMENT_MODES = ("auto", "lite", "standard", "full")

# cgroup v1 reports a huge sentinel instead of "no limit".
_CGROUP_V1_UNLIMITED = 1 << 60

# Values that must never be usable in production. Keep in sync with
# docker-compose.yml and docs/operations/LEAN_MODE.md.
_PLACEHOLDER_SECRETS = {
    "",
    "changeme",
    "change-me",
    "dev-admin-master-key-change-in-production",
    "dev-retriever-jwt-secret-change-me",
    "local-storage-presign-key",
    "ret_live_master_admin_secret_0000000000000",
    "retriever-local-dev-secret-key-32-chars-long-min",
    "dgvzdc1lbmnyexb0aw9ulwtles0zmi1iexrlcy1sb25niq==",
    "dev-key-encryption-key-must-be-32-bytes-long=",
}


def _read_cgroup_memory_limit_bytes() -> int | None:
    """Return the container memory limit from cgroup v2 or v1, if present.

    psutil reports the host's physical RAM inside containers, so the cgroup
    limit must be checked first or a 1 GB container on a 64 GB host will look
    like it can run workers.
    """
    for raw_path in (
        "/sys/fs/cgroup/memory.max",
        "/sys/fs/cgroup/memory/memory.limit_in_bytes",
    ):
        try:
            raw = Path(raw_path).read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if not raw or raw == "max":
            continue
        try:
            limit = int(raw)
        except ValueError:
            continue
        if 0 < limit < _CGROUP_V1_UNLIMITED:
            return limit
    return None


def _read_cgroup_cpu_count() -> int | None:
    """Return the cgroup v2 CPU quota as a whole number of cores, if present."""
    try:
        raw = Path("/sys/fs/cgroup/cpu.max").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    parts = raw.split()
    if len(parts) != 2 or parts[0] == "max":
        return None
    try:
        quota, period = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if quota <= 0 or period <= 0:
        return None
    return max(1, math.ceil(quota / period))


class InfraCapabilities:
    """Resolve the deployment mode and which optional services it enables.

    Precedence is `DEPLOYMENT_MODE`, then explicit `*_ENABLED` env overrides
    (only when the mode is `auto`), then physical-RAM/cgroup thresholds.

    Swap is deliberately excluded from capacity: a 1 GB VM with 2 GB of swap
    must stay in Lite mode, because swap is a safety net, not RAM.
    """

    def __init__(self, deployment_mode: str | None = None) -> None:
        configured = (
            deployment_mode
            if deployment_mode is not None
            else os.environ.get("DEPLOYMENT_MODE", "auto")
        )
        self.deployment_mode = configured.strip().lower()
        if self.deployment_mode not in DEPLOYMENT_MODES:
            logger.warning(
                "Unknown DEPLOYMENT_MODE=%r; falling back to auto.", configured
            )
            self.deployment_mode = "auto"

        self.ram_gb = 0.0
        self.swap_gb = 0.0
        self.total_memory_gb = 0.0
        self.cpu_cores = 1

        physical_bytes: int | None = None
        try:
            import psutil

            physical_bytes = psutil.virtual_memory().total
            self.swap_gb = psutil.swap_memory().total / (1024**3)
        except ImportError:
            logger.warning("psutil not installed; falling back to cgroup values only")

        cgroup_limit = _read_cgroup_memory_limit_bytes()
        if cgroup_limit is not None:
            physical_bytes = min(physical_bytes or cgroup_limit, cgroup_limit)
        if physical_bytes:
            self.ram_gb = physical_bytes / (1024**3)
        self.total_memory_gb = self.ram_gb + self.swap_gb

        self.cpu_cores = _read_cgroup_cpu_count() or (os.cpu_count() or 1)

    @classmethod
    def detect(cls) -> "InfraCapabilities":
        return cls()

    @property
    def effective_memory_gb(self) -> float:
        """Diagnostic only. Never use this to justify running more services."""
        return self.ram_gb + self.swap_gb

    @property
    def lean_mode(self) -> bool:
        return self.mode == "lite"

    def _component_enabled(self, env_name: str, auto_enabled: bool) -> bool:
        if self.deployment_mode == "lite":
            return False
        if self.deployment_mode in ("standard", "full"):
            return True
        override = os.environ.get(env_name, "").lower()
        if override in ("true", "1", "yes"):
            return True
        if override in ("false", "0", "no"):
            return False
        return auto_enabled

    @property
    def redis_enabled(self) -> bool:
        return self._component_enabled("REDIS_ENABLED", self.ram_gb >= 4.0)

    @property
    def broker_enabled(self) -> bool:
        # Celery uses Redis as its broker in Standard/Full mode. RabbitMQ is
        # not part of the supported topology.
        return self._component_enabled("BROKER_ENABLED", self.ram_gb >= 4.0)

    @property
    def workers_enabled(self) -> bool:
        return self._component_enabled(
            "WORKERS_ENABLED", self.ram_gb >= 4.0 and self.cpu_cores >= 1
        )

    @property
    def neo4j_viable(self) -> bool:
        if self.deployment_mode == "lite":
            return False
        override = os.environ.get("NEO4J_ENABLED", "").lower()
        if override in ("true", "1", "yes"):
            return True
        if override in ("false", "0", "no"):
            return False
        return self.ram_gb >= 4.0

    # Backwards-compatible aliases. Prefer *_enabled in new code.
    @property
    def redis_viable(self) -> bool:
        return self.redis_enabled

    @property
    def broker_viable(self) -> bool:
        return self.broker_enabled

    @property
    def workers_viable(self) -> bool:
        return self.workers_enabled

    @property
    def mode(self) -> str:
        if self.deployment_mode != "auto":
            return self.deployment_mode
        if not self.workers_enabled:
            return "lite"
        if self.ram_gb >= 8.0 and self.cpu_cores >= 4:
            return "full"
        return "standard"

    @property
    def reasons(self) -> list[str]:
        """Human-readable explanation of the resolved mode. No secrets."""
        reasons = [
            f"DEPLOYMENT_MODE={self.deployment_mode}",
            f"physical_ram_gb={self.ram_gb:.2f}",
            f"cpu_cores={self.cpu_cores}",
        ]
        if self.deployment_mode == "auto":
            reasons.append(
                "auto thresholds: Redis/Celery need >=4 GB physical RAM; "
                "full needs >=8 GB and >=4 cores"
            )
        return reasons

    def log_boot_status(self) -> None:
        logger.info(
            "Server specs: %.1f GB physical RAM + %.1f GB swap, %d CPU core(s)",
            self.ram_gb,
            self.swap_gb,
            self.cpu_cores,
        )
        logger.info(
            "Deployment mode: %s (redis=%s, broker=%s, workers=%s, neo4j=%s)",
            self.mode,
            "on" if self.redis_enabled else "off",
            "on" if self.broker_enabled else "off",
            "on" if self.workers_enabled else "off",
            "on" if self.neo4j_viable else "off",
        )
        logger.info("Mode reasons: %s", "; ".join(self.reasons))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Core environment details
    ENVIRONMENT: Literal["development", "production", "testing"] = "development"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    ADMIN_MASTER_KEY: str = ""

    @model_validator(mode="after")
    def detect_render(self):
        if self.ENVIRONMENT == "development" and os.environ.get("RENDER"):
            self.ENVIRONMENT = "production"
        return self

    @model_validator(mode="after")
    def validate_production_secrets(self):
        """Fail fast when production is running on placeholders.

        There is no secure fallback for these values. Refusing to boot is the
        only honest behaviour; a public admin key can wipe the platform.
        """
        if self.ENVIRONMENT == "production" or (
            self.DEPLOYMENT_MODE in ("standard", "full")
            and self.ENVIRONMENT != "testing"
        ):
            if (
                self.ADMIN_MASTER_KEY.strip().lower() in _PLACEHOLDER_SECRETS
                or len(self.ADMIN_MASTER_KEY) < 32
            ):
                raise ValueError(
                    "ADMIN_MASTER_KEY must be a random value of at least 32 characters "
                    "in production. Run scripts/bootstrap_secrets.py or set the env var."
                )
            if (
                self.KEY_ENCRYPTION_KEY.strip().lower() in _PLACEHOLDER_SECRETS
                or len(self.KEY_ENCRYPTION_KEY) < 32
            ):
                raise ValueError(
                    "KEY_ENCRYPTION_KEY must be a random value of at least 32 characters "
                    "in production. Run scripts/bootstrap_secrets.py or set the env var."
                )
            cors_origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
            if "*" in cors_origins:
                logger.warning(
                    "CORS_ORIGINS contains '*' in production. "
                    "Set CORS_ORIGINS to an explicit comma-separated list of allowed origins."
                )
            if (
                self.SECRET_KEY.strip().lower() in _PLACEHOLDER_SECRETS
                or len(self.SECRET_KEY) < 32
            ):
                raise ValueError(
                    "SECRET_KEY must be a random value of at least 32 characters "
                    "in production. Run scripts/bootstrap_secrets.py or set the env var."
                )
            if (
                len(self.STORAGE_HMAC_KEY) < 32
                or self.STORAGE_HMAC_KEY.strip().lower() in _PLACEHOLDER_SECRETS
            ):
                raise ValueError(
                    "STORAGE_HMAC_KEY must be a random value of at least 32 characters "
                    "in production. Run scripts/bootstrap_secrets.py or set the env var."
                )
            if (
                len(self.BACKUP_ENCRYPTION_KEY) < 32
                or self.BACKUP_ENCRYPTION_KEY.strip().lower() in _PLACEHOLDER_SECRETS
            ):
                raise ValueError(
                    "BACKUP_ENCRYPTION_KEY must be a random value of at least 32 characters "
                    "in production. Run scripts/bootstrap_secrets.py or set the env var."
                )
            if not self.OIDC_AUDIENCE:
                raise ValueError(
                    "OIDC_AUDIENCE must be set to your Google OAuth client ID in production "
                    "so ID tokens are scoped to your app."
                )
            if not self.ATTESTATION_AUTHORITY_SEED.strip():
                raise ValueError(
                    "ATTESTATION_AUTHORITY_SEED must be set to a non-empty secret in production."
                )
            if not self.RATE_LIMIT_ENABLED:
                logger.warning(
                    "RATE_LIMIT_ENABLED is False in production. Set RATE_LIMIT_ENABLED=true "
                    "to protect public endpoints from abuse."
                )
        return self

    @model_validator(mode="after")
    def apply_development_secrets(self):
        """Generate ephemeral secrets for local development only.

        These values are intentionally not stable across restarts; set the env
        vars (or run scripts/bootstrap_secrets.py) if you need durable local
        credentials.
        """
        if self.ENVIRONMENT == "production":
            return self
        if not self.ADMIN_MASTER_KEY:
            self.ADMIN_MASTER_KEY = secrets.token_urlsafe(32)
            logger.warning(
                "ADMIN_MASTER_KEY is unset; generated an ephemeral development key."
            )
        if not self.SECRET_KEY:
            self.SECRET_KEY = secrets.token_urlsafe(48)
            logger.warning(
                "SECRET_KEY is unset; generated an ephemeral development JWT secret."
            )
        if not self.KEY_ENCRYPTION_KEY:
            self.KEY_ENCRYPTION_KEY = base64.urlsafe_b64encode(
                os.urandom(32)
            ).decode()
            logger.warning(
                "KEY_ENCRYPTION_KEY is unset; generated an ephemeral development key."
            )
        if not self.STORAGE_HMAC_KEY:
            self.STORAGE_HMAC_KEY = secrets.token_urlsafe(32)
            logger.warning(
                "STORAGE_HMAC_KEY is unset; generated an ephemeral development key."
            )
        return self

    # Infrastructure connection strings
    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/retriever"
    )
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 30
    DB_POOL_RECYCLE: int = 1800
    REDIS_URL: str = "redis://localhost:6379/0"
    RABBITMQ_URL: str = "amqp://guest:guest@localhost:5672//"

    # Multi-Region Read-Replicas & Edge Routing (Milestone 89)
    PRIMARY_REGION: str = "ap-south"
    REPLICA_US_EAST_DATABASE_URL: str | None = None
    REPLICA_EU_CENTRAL_DATABASE_URL: str | None = None
    REPLICA_AP_SOUTH_DATABASE_URL: str | None = None

    # Infra auto-detection (auto/true/false — only used when DEPLOYMENT_MODE=auto)
    DEPLOYMENT_MODE: Literal["auto", "lite", "standard", "full"] = "auto"
    REDIS_ENABLED: str = "auto"
    BROKER_ENABLED: str = "auto"
    WORKERS_ENABLED: str = "auto"
    EDGE_ENGINE_DIR: str = "./data/edge"

    # Ingestion execution
    INGEST_INLINE_CONCURRENCY: int = 1
    EVENT_PUBLISHER: Literal["none", "rabbitmq"] = "none"
    ENABLE_CLOUD_BACKUP: bool = False
    BACKUP_ENCRYPTION_KEY: str = ""

    # Maintenance (DP-009). Lite mode runs these in-process; Standard/Full use
    # Celery beat. The cron is a daily "M H * * *" expression in UTC.
    MAINTENANCE_SCHEDULER_ENABLED: bool = True
    INGEST_RECONCILE_AFTER_MINUTES: int = 15
    RETENTION_SCHEDULE_CRON: str = "0 2 * * *"

    # Storage Settings
    STORAGE_PROVIDER: Literal["local", "s3"] = "local"
    STORAGE_BUCKET: str = "retriever-documents"
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024
    S3_ENDPOINT_URL: str | None = None
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str | None = None
    REMOTE_STORAGE_API_URL: str = "http://localhost:8000"

    # Cryptography. Development generates an ephemeral value; production
    # requires a secure random value (enforced by validate_production_secrets).
    KEY_ENCRYPTION_KEY: str = ""
    # Session JWT signing secret. Development generates an ephemeral value;
    # production requires a secure random value (enforced above).
    SECRET_KEY: str = ""
    ATTESTATION_AUTHORITY_SEED: str = ""

    # Cognitive Provider Keys
    COHERE_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = ""
    GEMINI_API_KEY: str = ""
    ANTHROPIC_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    MISTRAL_API_KEY: str = ""
    TAVILY_API_KEY: str = ""
    BRAVE_API_KEY: str = ""
    VISION_MODEL: str = "nvidia/nemotron-nano-12b-v2-vl:free"
    DEFAULT_OCR_PROVIDER: str = "rapidocr"
    TEI_RERANK_URL: str | None = None
    SPARSE_SEARCH_PROVIDER: str = "bm25"
    ENABLE_NEURAL_COLBERT: bool = False

    # Serverless GPU & Custom vLLM / LoRA Serving (Milestone 96)
    MODAL_ENABLED: bool = False
    MODAL_APP_NAME: str = "retriever-vllm-serving"
    MODAL_ENDPOINT_URL: str | None = None
    MODAL_API_KEY: str | None = None
    BENTOML_ENDPOINT_URL: str | None = None
    SERVERLESS_BASE_MODEL: str = "meta-llama/Meta-Llama-3.1-8B-Instruct"
    SERVERLESS_GPU_TIER: str = "A10G"
    SERVERLESS_IDLE_TIMEOUT_SEC: int = 300

    # System 1 Fast-Path Decision Plane (Battery #33 - TypeSafe Jev)
    JEV_API_KEY: str | None = None
    JEV_BASE_URL: str = "https://api.typesafe.ai/v1"
    SYSTEM_ONE_DECISION_ENGINE: Literal["auto", "jev", "llm", "heuristic"] = "auto"
    ENABLE_SYSTEM_ONE_INTENT: bool = True
    ENABLE_SYSTEM_ONE_CRAG: bool = True
    JEV_TIMEOUT_MS: int = 400
    SAFETY_GUARD_FAIL_CLOSED: bool = False

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Observability & Telemetry
    OTLP_ENDPOINT: str = ""
    RATE_LIMIT_ENABLED: bool = False
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    RATE_LIMIT_MAX_REQUESTS: int = 100

    # Error Tracking
    SENTRY_DSN: str = ""

    # Storage HMAC signing key for local presigned URLs. Generated in
    # development; required in production.
    STORAGE_HMAC_KEY: str = ""

    # Remote Storage Fallback
    REMOTE_STORAGE_FALLBACK_URL: str = ""
    INTERNAL_API_KEY: str = ""

    # OIDC & Supabase Auth Settings
    SUPABASE_URL: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    OIDC_ISSUER_URL: str = ""
    OIDC_JWKS_URI: str = ""
    OIDC_AUDIENCE: str = ""

    # Payment webhooks are deliberately disabled until each provider secret is
    # configured.  Empty values are safer than a development fallback: payment
    # events must never provision a tenant without cryptographic verification.
    STRIPE_WEBHOOK_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    PHONEPE_WEBHOOK_SECRET: str = ""

    @model_validator(mode="after")
    def resolve_supabase_oidc(self):
        if self.SUPABASE_URL:
            base_url = self.SUPABASE_URL.rstrip("/")
            if not self.OIDC_JWKS_URI:
                self.OIDC_JWKS_URI = f"{base_url}/auth/v1/.well-known/jwks.json"
            if not self.OIDC_ISSUER_URL:
                self.OIDC_ISSUER_URL = f"{base_url}/auth/v1"
        return self


settings = Settings()
infra = InfraCapabilities(settings.DEPLOYMENT_MODE)
infra.log_boot_status()
