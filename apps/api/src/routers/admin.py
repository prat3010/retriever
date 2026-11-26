"""Admin API routes aggregator."""

from fastapi import APIRouter

from src.routers import (
    admin_eval,
    admin_graph,
    admin_keys,
    admin_telemetry,
    admin_tenants,
)

router = APIRouter(prefix="/v1/admin", tags=["Admin"])
router.include_router(admin_keys.router)
router.include_router(admin_tenants.router)
router.include_router(admin_eval.router)
router.include_router(admin_telemetry.router)
router.include_router(admin_graph.router)
