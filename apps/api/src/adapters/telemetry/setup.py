"""Telemetry initialization helper.

Wires up OpenTelemetry tracing, Prometheus metrics, structlog logging,
and registers FastAPI middleware.
"""

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from src.adapters.telemetry.logger import get_logger, setup_logging
from src.adapters.telemetry.middleware import setup_middleware
from src.adapters.telemetry.otel_tracer import OTelTracer
from src.adapters.telemetry.prometheus_metrics import PrometheusMetricsRegistry
from src.adapters.telemetry.rate_limiter import (
    InMemorySlidingWindowRateLimiter,
    RedisSlidingWindowRateLimiter,
)
from src.config import settings
from src.domain.abstractions.telemetry import RateLimiter

logger = get_logger(__name__)

# ── Singleton instances (lazily initialised) ────────────────────────────────

_tracer: OTelTracer | None = None
_metrics: PrometheusMetricsRegistry | None = None
_rate_limiter: RateLimiter | None = None


def get_tracer() -> OTelTracer:
    global _tracer
    if _tracer is None:
        _tracer = OTelTracer(
            service_name="retriever-api",
            environment=settings.ENVIRONMENT,
            otlp_endpoint=settings.OTLP_ENDPOINT,
        )
    return _tracer


def get_metrics() -> PrometheusMetricsRegistry:
    global _metrics
    if _metrics is None:
        _metrics = PrometheusMetricsRegistry()
    return _metrics


def get_rate_limiter() -> RateLimiter | None:
    """Return the active limiter for this deployment mode.

    Lite mode uses the in-process sliding window. Standard/Full mode uses
    Redis, which itself degrades to the same in-process window if Redis is
    unreachable at request time.
    """
    global _rate_limiter
    if _rate_limiter is None and settings.RATE_LIMIT_ENABLED:
        window_seconds = settings.RATE_LIMIT_WINDOW_SECONDS
        max_requests = settings.RATE_LIMIT_MAX_REQUESTS
        redis_client = None
        if bool(getattr(settings, "redis_enabled", False)):
            from src.adapters.cache.config_cache import redis_client as client

            redis_client = client

        if redis_client is not None:
            _rate_limiter = RedisSlidingWindowRateLimiter(
                redis_client=redis_client,
                window_seconds=window_seconds,
                max_requests=max_requests,
            )
            logger.info("rate_limiter_initialised", backend="redis")
        else:
            _rate_limiter = InMemorySlidingWindowRateLimiter(
                window_seconds=window_seconds,
                max_requests=max_requests,
            )
            logger.info("rate_limiter_initialised", backend="memory")
    return _rate_limiter


def init_telemetry(app: FastAPI) -> None:
    """Initialise all telemetry subsystems and register on *app*."""
    # 1. Structured logging
    setup_logging(environment=settings.ENVIRONMENT, log_level=settings.LOG_LEVEL)

    # 2. Tracing (initialise eagerly to capture startup spans)
    get_tracer()

    # 3. Auto-Instrumentation (SQLAlchemy, HTTPX, Celery)
    from src.adapters.database.connection import engine
    from src.adapters.telemetry.auto_instrumentation import registry

    registry.instrument_all(engine=engine)

    # 4. Metrics
    get_metrics()

    # 5. Middleware
    setup_middleware(app)

    # 6. Metrics endpoint (scraped by Prometheus)
    @app.get("/metrics", include_in_schema=False)
    async def metrics_endpoint() -> PlainTextResponse:
        from src.adapters.telemetry.prometheus_metrics import PrometheusMetricsRegistry

        return PlainTextResponse(
            content=PrometheusMetricsRegistry.generate_latest().decode("utf-8"),
            media_type="text/plain; version=0.0.4",
        )

    logger.info("telemetry_initialised", environment=settings.ENVIRONMENT)
