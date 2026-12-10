import asyncio
import logging

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from src.adapters.cache.config_cache import redis_client
from src.adapters.database.connection import engine
from src.config import infra, settings
from src.container import local_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    status: str
    environment: str
    degraded: list[str] = Field(default_factory=list)


class CapabilitiesResponse(BaseModel):
    mode: str
    environment: str
    components: dict[str, str]
    reasons: list[str]
    specs: dict[str, float | int]


@router.get(
    "/health/liveness", status_code=status.HTTP_200_OK, response_model=HealthResponse
)
async def liveness_probe() -> HealthResponse:
    return HealthResponse(status="alive", environment=settings.ENVIRONMENT)


@router.get(
    "/health/capabilities",
    status_code=status.HTTP_200_OK,
    response_model=CapabilitiesResponse,
)
async def capabilities_probe() -> CapabilitiesResponse:
    """Expose the resolved deployment mode and enabled optional services."""
    return CapabilitiesResponse(
        mode=infra.mode,
        environment=settings.ENVIRONMENT,
        components={
            "redis": "enabled" if infra.redis_enabled else "disabled",
            "celery_broker": "enabled" if infra.broker_enabled else "disabled",
            "workers": "enabled" if infra.workers_enabled else "disabled",
            "neo4j": "enabled" if infra.neo4j_viable else "disabled",
            "storage": settings.STORAGE_PROVIDER,
        },
        reasons=infra.reasons,
        specs={
            "physical_ram_gb": round(infra.ram_gb, 2),
            "cpu_cores": infra.cpu_cores,
        },
    )


@router.get(
    "/health/readiness", status_code=status.HTTP_200_OK, response_model=HealthResponse
)
async def readiness_probe() -> HealthResponse:
    """Readiness for traffic.

    Postgres is required. Every other dependency is checked only when the
    resolved deployment mode says it is enabled, so Lite mode stays healthy
    with Redis and Celery intentionally absent.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Readiness check failed: database unavailable ({e!s})",
        ) from e

    degraded: list[str] = []

    if infra.redis_enabled and redis_client is not None:
        try:
            await redis_client.ping()
        except Exception as exc:
            logger.warning("Redis is enabled but unreachable: %s", exc)
            degraded.append("redis: unreachable")

    if settings.STORAGE_PROVIDER == "s3" and hasattr(local_storage, "client"):

        def _probe_s3() -> None:
            local_storage.client.head_bucket(Bucket=local_storage.bucket_name)

        try:
            await asyncio.to_thread(_probe_s3)
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Readiness check failed: object storage unavailable ({e!s})",
            ) from e

    return HealthResponse(
        status="degraded" if degraded else "ready",
        environment=settings.ENVIRONMENT,
        degraded=degraded,
    )


@router.get("/", status_code=status.HTTP_200_OK)
async def root() -> dict[str, str]:
    return {"message": "Retriever Core Platform API. Visit /docs for Swagger UI."}
