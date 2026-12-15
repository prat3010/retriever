"""Maintenance jobs shared by Lite mode and Celery beat (DP-009).

The SQL here is deliberately explicit about tenant scope. Maintenance runs
system-wide, so each statement sets ``app.bypass_rls`` inside its own
transaction instead of relying on an ambient request context.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from src.config import infra, settings

logger = logging.getLogger(__name__)

_STALLED_STATUSES = ("PENDING", "INDEXING")
_STALLED_SELECT = """
    SELECT document_id, tenant_id, filename, file_hash, storage_path, mime_type, tags
    FROM documents
    WHERE status IN ('PENDING', 'INDEXING')
      AND updated_at < :cutoff
      AND is_deleted = false
    ORDER BY updated_at ASC
    LIMIT :limit
"""


def build_purge_service() -> Any:
    """Build a hard-purge service with DB, graph, storage, and cache providers.

    This intentionally avoids the full API container so the worker process can
    use the same retention implementation without building an LLM stack.
    """
    from src.adapters.database.compliance_repository import SqlComplianceRepository
    from src.adapters.database.graph_repository import PgGraphRepository
    from src.adapters.database.semantic_cache import PgSemanticCacheAdapter
    from src.domain.compliance.purge_service import HardPurgeService

    graph_repository: Any = PgGraphRepository()
    if infra.neo4j_viable or getattr(settings, "GRAPH_ENGINE", "postgres") == "neo4j":
        try:
            from src.adapters.graph.neo4j_repository import Neo4jGraphRepository

            graph_repository = Neo4jGraphRepository(
                uri=getattr(settings, "NEO4J_URI", "bolt://localhost:7687"),
                user=getattr(settings, "NEO4J_USER", "neo4j"),
                password=getattr(settings, "NEO4J_PASSWORD", "password"),
                fallback_repo=graph_repository,
            )
        except Exception as exc:  # graph is optional; DB triples still purge
            logger.warning("Neo4j purge provider unavailable: %s", exc)

    storage: Any = None
    if settings.STORAGE_PROVIDER == "s3":
        from src.adapters.storage.s3_storage import S3Storage

        storage = S3Storage(
            bucket_name=settings.STORAGE_BUCKET,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
        )
    else:
        from src.adapters.storage.local_storage import LocalStorage

        storage = LocalStorage(
            fallback_url=settings.REMOTE_STORAGE_FALLBACK_URL,
            internal_key=settings.INTERNAL_API_KEY,
            hmac_key=settings.STORAGE_HMAC_KEY,
        )

    return HardPurgeService(
        compliance_repo=SqlComplianceRepository(),
        graph_repository=graph_repository,
        storage_provider=storage,
        cache_provider=PgSemanticCacheAdapter(),
    )


def build_storage() -> Any:
    """Build the configured document storage provider without the API container."""
    if settings.STORAGE_PROVIDER == "s3":
        from src.adapters.storage.s3_storage import S3Storage

        return S3Storage(
            bucket_name=settings.STORAGE_BUCKET,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
        )

    from src.adapters.storage.local_storage import LocalStorage

    return LocalStorage(
        fallback_url=settings.REMOTE_STORAGE_FALLBACK_URL,
        internal_key=settings.INTERNAL_API_KEY,
        hmac_key=settings.STORAGE_HMAC_KEY,
    )


async def find_stalled_documents(
    engine: AsyncEngine,
    *,
    stale_minutes: int | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Return documents stuck in PENDING/INDEXING past the reconcile window."""
    minutes = max(
        1,
        stale_minutes
        if stale_minutes is not None
        else settings.INGEST_RECONCILE_AFTER_MINUTES,
    )
    cutoff = datetime.now(UTC) - timedelta(minutes=minutes)
    async with engine.connect() as conn:
        await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
        result = await conn.execute(
            text(_STALLED_SELECT),
            {"cutoff": cutoff, "limit": limit},
        )
        rows = result.fetchall()
        await conn.commit()

    return [
        {
            "document_id": str(row[0]),
            "tenant_id": str(row[1]),
            "filename": row[2],
            "file_hash": row[3],
            "storage_path": row[4],
            "mime_type": row[5],
            "tags": list(row[6] or []),
        }
        for row in rows
    ]


async def reconcile_stalled_documents(
    engine: AsyncEngine,
    *,
    storage: Any = None,
    stale_minutes: int | None = None,
) -> int:
    """Re-run ingestion for stalled documents in-process (Lite mode).

    Re-ingestion is idempotent: the canonical engine replaces chunks, vectors,
    graph triples, and cache entries for the existing document ID.
    """
    from src.adapters.ingestion.sync_ingestion_service import ingest_file_sync

    provider = storage or build_storage()
    documents = await find_stalled_documents(engine, stale_minutes=stale_minutes)
    recovered = 0

    for document in documents:
        try:
            content = await provider.read_file(document["storage_path"])
            if not content:
                logger.warning(
                    "Stalled document %s has no readable file at %s",
                    document["document_id"],
                    document["storage_path"],
                )
                continue
            await ingest_file_sync(
                tenant_id=document["tenant_id"],
                document_id=document["document_id"],
                filename=document["filename"],
                file_content=content,
                file_hash=document["file_hash"],
                mime_type=document["mime_type"],
                tags=document["tags"],
            )
            recovered += 1
        except Exception:
            logger.exception(
                "Failed to reconcile stalled document %s", document["document_id"]
            )

    if recovered:
        logger.info("Reconciled %s stalled document(s)", recovered)
    return recovered


async def _retention_ttls(engine: AsyncEngine) -> list[tuple[str, int]]:
    async with engine.connect() as conn:
        await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
        result = await conn.execute(
            text(
                """
                SELECT tenant_id, value
                FROM configurations
                WHERE tenant_id IS NOT NULL
                  AND key = 'config_payload'
                  AND is_deleted = false
                """
            )
        )
        rows = result.fetchall()
        await conn.commit()

    ttls: list[tuple[str, int]] = []
    for tenant_id, value in rows:
        config = value
        if isinstance(config, str):
            import json

            try:
                config = json.loads(config)
            except (TypeError, ValueError):
                logger.warning("Invalid config payload for tenant %s", tenant_id)
                continue
        if not isinstance(config, dict):
            continue
        security = config.get("security_settings") or {}
        ttl_days = security.get("data_retention_ttl_days")
        try:
            ttl = int(ttl_days)
        except (TypeError, ValueError):
            continue
        if ttl > 0:
            ttls.append((str(tenant_id), ttl))
    return ttls


async def _expired_document_ids(
    engine: AsyncEngine, tenant_id: str, cutoff: datetime
) -> list[str]:
    async with engine.connect() as conn:
        await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
        result = await conn.execute(
            text(
                """
                SELECT document_id
                FROM documents
                WHERE tenant_id = :tenant_id
                  AND created_at < :cutoff
                  AND is_deleted = false
                """
            ),
            {"tenant_id": tenant_id, "cutoff": cutoff},
        )
        rows = result.fetchall()
        await conn.commit()
    return [str(row[0]) for row in rows]


async def _purge_expired_chat_sessions(
    engine: AsyncEngine, tenant_id: str, cutoff: datetime
) -> tuple[int, int]:
    async with engine.begin() as conn:
        await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
        messages = await conn.execute(
            text(
                """
                DELETE FROM chat_messages
                WHERE tenant_id = :tenant_id
                  AND session_id IN (
                      SELECT session_id FROM chat_sessions
                      WHERE tenant_id = :tenant_id AND updated_at < :cutoff
                  )
                """
            ),
            {"tenant_id": tenant_id, "cutoff": cutoff},
        )
        sessions = await conn.execute(
            text(
                """
                DELETE FROM chat_sessions
                WHERE tenant_id = :tenant_id AND updated_at < :cutoff
                """
            ),
            {"tenant_id": tenant_id, "cutoff": cutoff},
        )
        return messages.rowcount or 0, sessions.rowcount or 0


async def run_retention_cleanup(
    engine: AsyncEngine,
    *,
    purge_service: Any = None,
    now: datetime | None = None,
) -> dict[str, int]:
    """Hard-purge documents and chat history past each tenant's retention TTL."""
    service = purge_service or build_purge_service()
    reference = now or datetime.now(UTC)
    stats = {
        "tenants_scanned": 0,
        "documents_purged": 0,
        "chunks_purged": 0,
        "vectors_purged": 0,
        "cache_purged": 0,
        "graph_triples_purged": 0,
        "chat_messages_purged": 0,
        "chat_sessions_purged": 0,
    }

    for tenant_id, ttl_days in await _retention_ttls(engine):
        stats["tenants_scanned"] += 1
        cutoff = reference - timedelta(days=ttl_days)
        try:
            document_ids = await _expired_document_ids(engine, tenant_id, cutoff)
        except Exception:
            logger.exception("Retention scan failed for tenant %s", tenant_id)
            continue

        for document_id in document_ids:
            try:
                result = await service.hard_purge_document(tenant_id, document_id)
            except Exception:
                logger.exception(
                    "Retention purge failed for document %s (tenant=%s)",
                    document_id,
                    tenant_id,
                )
                continue
            stats["documents_purged"] += int(result.get("document_purged", 0))
            stats["chunks_purged"] += int(result.get("chunks_purged", 0))
            stats["vectors_purged"] += int(result.get("vectors_purged", 0))
            stats["cache_purged"] += int(result.get("cache_purged", 0))
            stats["graph_triples_purged"] += int(
                result.get("graph_triples_purged", 0)
            )

        try:
            messages, sessions = await _purge_expired_chat_sessions(
                engine, tenant_id, cutoff
            )
            stats["chat_messages_purged"] += messages
            stats["chat_sessions_purged"] += sessions
        except Exception:
            logger.exception("Chat retention failed for tenant %s", tenant_id)

    logger.info("Retention cleanup finished: %s", stats)
    return stats


async def run_cache_cleanup(engine: AsyncEngine) -> int:
    """Delete expired semantic-cache entries. Safe to run on every instance."""
    async with engine.begin() as conn:
        await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
        result = await conn.execute(
            text("DELETE FROM semantic_cache WHERE expires_at < NOW()")
        )
        return result.rowcount or 0


def tenant_uuid(tenant_id: str) -> uuid.UUID:
    """Parse a tenant ID or raise a clear error for malformed maintenance rows."""
    return uuid.UUID(str(tenant_id))
