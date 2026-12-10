"""Admin API routes."""

import hashlib
import json
import logging
import os
from typing import Any

from pydantic import BaseModel

logger = logging.getLogger(__name__)

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    status,
)

from src.adapters.api.security import verify_admin_key
from src.config import settings
from src.container import (
    admin_repository,
    audit_logger,
    backup_service,
    battery_service,
    feedback_repo,
)
from src.domain.abstractions.backup import (
    BackupSnapshotMetadata,
    BackupTriggerRequest,
    BackupTriggerResponse,
    RestoreRequest,
    RestoreResponse,
)
from src.domain.abstractions.batteries import PlatformBatteriesResponse
from src.domain.abstractions.edge_router import (
    EdgeRoutingDecision,
    MultiRegionClusterStatus,
    RegionProbeResponse,
)
from src.schemas.telemetry import (
    AlertHistoryItemDTO,
    TenantLiveTelemetryDTO,
    TestAlertRequest,
    TestAlertResponse,
)

router = APIRouter()

@router.get(
    "/platform/stats",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_platform_stats() -> dict[str, Any]:
    return await admin_repository.get_platform_stats()


@router.get(
    "/platform/batteries",
    status_code=status.HTTP_200_OK,
    response_model=PlatformBatteriesResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_platform_batteries() -> PlatformBatteriesResponse:
    return battery_service.get_platform_batteries()


def _require_cloud_backup() -> Any:
    if not settings.ENABLE_CLOUD_BACKUP or backup_service is None:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                "Cloud backup is disabled. Use scripts/backup-db.sh (the canonical "
                "pooler-safe backup) and restore via the procedure in "
                "docs/infrastructure/DEPLOYMENT.md. Set ENABLE_CLOUD_BACKUP=true "
                "only after testing the experimental adapter."
            ),
        )
    return backup_service


@router.get(
    "/platform/backups",
    status_code=status.HTTP_200_OK,
    response_model=list[BackupSnapshotMetadata],
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_backups() -> list[BackupSnapshotMetadata]:
    service = _require_cloud_backup()
    return await service.list_snapshots()


@router.post(
    "/platform/backups/trigger",
    status_code=status.HTTP_200_OK,
    response_model=BackupTriggerResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_trigger_backup(
    payload: BackupTriggerRequest | None = None,
) -> BackupTriggerResponse:
    service = _require_cloud_backup()
    req = payload or BackupTriggerRequest()
    return await service.create_snapshot(req)


@router.post(
    "/platform/backups/restore",
    status_code=status.HTTP_200_OK,
    response_model=RestoreResponse,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_restore_backup(
    payload: RestoreRequest,
) -> RestoreResponse:
    service = _require_cloud_backup()
    return await service.restore_snapshot(payload)


class PlatformResetRequest(BaseModel):
    confirm: str
    include_system_tenant: bool = False


@router.post(
    "/platform/reset",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_platform_reset(
    payload: PlatformResetRequest,
    x_admin_master_key: str | None = Header(None, alias="X-Admin-Master-Key"),
) -> dict[str, Any]:
    if payload.confirm != "RESET":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Confirmation required: send {"confirm": "RESET"}.',
        )
    if settings.ENVIRONMENT == "production" and os.environ.get(
        "ALLOW_ADMIN_RESET"
    ) != "true":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform reset is disabled. Set ALLOW_ADMIN_RESET=true to enable it.",
        )

    before = await admin_repository.get_platform_stats()
    deleted = await admin_repository.reset_platform(
        include_system_tenant=payload.include_system_tenant
    )

    actor_hash = hashlib.sha256((x_admin_master_key or "").encode()).hexdigest()[:16]
    await audit_logger.write(
        "00000000-0000-0000-0000-000000000000",
        "platform.reset",
        json.dumps(
            {
                "actor_key_sha256_prefix": actor_hash,
                "include_system_tenant": payload.include_system_tenant,
                "tenants_deleted": deleted,
                "row_counts_before": before,
            },
            sort_keys=True,
        ),
    )

    msg = (
        "All data cleared including system tenant."
        if payload.include_system_tenant
        else "All non-system tenant data cleared successfully."
    )
    return {
        "status": "success",
        "message": msg,
        "tenantsDeleted": deleted,
        "rowCountsBefore": before,
    }


@router.get(
    "/audit-logs",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def admin_list_audit_logs(
    tenantId: str | None = None,
    action: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    items, total = await audit_logger.list(
        tenant_id=tenantId,
        action=action,
        limit=limit,
        offset=offset,
    )
    return {"items": items, "total": total}


@router.get(
    "/tenants/{tenantId}/feedback/analytics",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_tenant_feedback_analytics(tenantId: str) -> Any:
    analytics = await feedback_repo.get_feedback_analytics(tenantId)
    return analytics


@router.get(
    "/telemetry/trace-context",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_trace_context() -> dict[str, Any]:
    """Retrieve current distributed tracing configuration, active auto-instrumentations, and sample W3C traceparent."""
    from src.adapters.telemetry.auto_instrumentation import registry
    from src.adapters.telemetry.otel_tracer import OTelTracer

    return {
        "status": "active",
        "w3c_propagation_enabled": True,
        "active_trace_id": OTelTracer.get_current_trace_id(),
        "active_span_id": OTelTracer.get_current_span_id(),
        "traceparent_sample": OTelTracer.get_current_traceparent(),
        "auto_instrumentation": registry.get_status(),
    }


@router.get(
    "/tenants/{tenantId}/telemetry/live",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=TenantLiveTelemetryDTO,
)
async def get_live_tenant_telemetry(tenantId: str) -> TenantLiveTelemetryDTO:
    """Query live real-time multi-tenant database aggregations for usage, storage, cache, feedback, and SLA latencies."""
    from src.adapters.database.telemetry_repository import SqlTelemetryRepository
    from src.domain.telemetry.telemetry_service import LiveTelemetryService

    repo = SqlTelemetryRepository()
    service = LiveTelemetryService(repository=repo)
    telemetry = await service.get_live_telemetry(tenantId)

    return TenantLiveTelemetryDTO(
        tenant_id=telemetry.tenant_id,
        monthly_tokens_used=telemetry.monthly_tokens_used,
        documents_count=telemetry.documents_count,
        storage_bytes_used=telemetry.storage_bytes_used,
        cache_hits=telemetry.cache_hits,
        latency_saved_ms=telemetry.latency_saved_ms,
        cost_saved_usd=telemetry.cost_saved_usd,
        thumbs_up=telemetry.thumbs_up,
        thumbs_down=telemetry.thumbs_down,
        satisfaction_rate=telemetry.satisfaction_rate,
        avg_faithfulness=telemetry.avg_faithfulness,
        avg_precision=telemetry.avg_precision,
        hallucination_index=telemetry.hallucination_index,
        p99_latency_ms=telemetry.p99_latency_ms,
    )


@router.post(
    "/tenants/{tenantId}/alerts/test",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=TestAlertResponse,
)
async def dispatch_test_tenant_alert(
    tenantId: str, payload: TestAlertRequest
) -> TestAlertResponse:
    """Send a test incident alert to verify webhook integration (Slack, Discord, Custom Webhook)."""
    from src.domain.telemetry.alert_service import AlertService

    alert_svc = AlertService()
    res = await alert_svc.dispatch_test_alert(
        tenant_id=tenantId,
        channel=payload.channel,
        webhook_url=payload.webhook_url,
    )

    return TestAlertResponse(
        status=res["status"],
        channel=res["channel"],
        webhook_url=res["webhook_url"],
        formatted_payload=res["formatted_payload"],
        timestamp=res["timestamp"],
    )


@router.get(
    "/tenants/{tenantId}/alerts/history",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
    response_model=list[AlertHistoryItemDTO],
)
async def get_tenant_alert_history(tenantId: str) -> list[AlertHistoryItemDTO]:
    """Retrieve historical SLA incident alerts dispatched for a tenant."""
    from src.domain.telemetry.alert_service import AlertService

    alert_svc = AlertService()
    history = alert_svc.get_alert_history(tenant_id=tenantId)

    return [
        AlertHistoryItemDTO(
            alert_id=a.alert_id,
            tenant_id=a.tenant_id,
            rule_name=a.rule_name,
            severity=a.severity,
            title=a.title,
            description=a.description,
            metrics=a.metrics,
            timestamp=a.timestamp,
        )
        for a in history
    ]


@router.get(
    "/telemetry/anomalies",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def list_telemetry_anomalies(
    tenant_id: str | None = Query(None, description="Filter by tenant UUID"),
    risk_level: str | None = Query(
        None, description="Filter by risk level (LOW, MEDIUM, HIGH, CRITICAL)"
    ),
    status: str | None = Query(None, description="Filter by status (active, resolved)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List detected telemetry anomalies across all tenants with filtering."""
    from src.container import anomaly_sentinel_service

    items, total = await anomaly_sentinel_service.list_anomalies(
        tenant_id=tenant_id,
        risk_level=risk_level,
        status=status,
        limit=limit,
        offset=offset,
    )
    return {
        "total": total,
        "items": items,
        "limit": limit,
        "offset": offset,
    }


@router.post(
    "/telemetry/anomalies/scan",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def trigger_anomaly_scan(
    request: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Trigger an on-demand telemetry anomaly scan across inference logs."""
    from src.container import anomaly_sentinel_service

    req = request or {}
    lookback = int(req.get("lookback_minutes", 60))
    tenant_id = req.get("tenant_id")
    auto_quarantine = bool(req.get("auto_quarantine", True))

    scores = await anomaly_sentinel_service.scan_telemetry(
        lookback_minutes=lookback,
        tenant_id=tenant_id,
        auto_quarantine=auto_quarantine,
    )

    anomalies = [s for s in scores if s.is_anomaly]
    quarantined = [
        s
        for s in anomalies
        if s.risk_level == "CRITICAL" and s.entity_type == "api_key"
    ]

    return {
        "status": "completed",
        "total_evaluated": len(scores),
        "anomalies_detected": len(anomalies),
        "quarantined_count": len(quarantined),
        "scores": [s.model_dump(mode="json") for s in scores],
    }


@router.post(
    "/telemetry/anomalies/{anomaly_id}/resolve",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def resolve_telemetry_anomaly(
    anomaly_id: str,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve or dismiss a flagged security anomaly."""
    from src.container import anomaly_sentinel_service

    notes = (body or {}).get("notes", "Resolved by administrator")
    success = await anomaly_sentinel_service.resolve_anomaly(
        anomaly_id=anomaly_id,
        resolved_by="admin",
        notes=notes,
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Anomaly {anomaly_id} not found or update failed.",
        )
    return {"status": "success", "anomaly_id": anomaly_id, "resolved": True}


@router.get(
    "/platform/regions",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def get_cluster_regions() -> MultiRegionClusterStatus:
    """Retrieve global edge routing cluster topology, active regions, and health."""
    from src.container import edge_router_service

    return edge_router_service.get_cluster_status()


@router.post(
    "/platform/regions/probe",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def probe_cluster_regions() -> RegionProbeResponse:
    """Trigger an active RTT latency probe across all configured regional endpoints."""
    from src.container import read_replica_adapter

    return await read_replica_adapter.probe_regional_health()


@router.get(
    "/platform/regions/preview",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_admin_key)],
)
async def preview_edge_routing(
    country: str = Query("US", description="ISO-3166 alpha-2 country code to simulate"),
) -> EdgeRoutingDecision:
    """Preview the Geo-IP dynamic routing decision and estimated latency reduction."""
    from src.container import edge_router_service

    return edge_router_service.resolve_region(country)


