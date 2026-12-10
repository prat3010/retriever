"""Ingestion dispatch that never silently drops a document (DP-002).

Celery is an accelerator, not a correctness dependency. The order is:

1. Celery, when workers are enabled and the broker accepts the task.
2. A bounded inline executor otherwise.
3. An explicit HTTP 503 when the inline queue is saturated.

Every path either queues work or marks the document FAILED with a reason.
"""

import asyncio
import logging
import uuid
from typing import Literal

from sqlalchemy import update

from src.adapters.broker.celery_publisher import celery_app
from src.adapters.database.connection import tenant_session
from src.adapters.database.models import DocumentDb
from src.adapters.ingestion.sync_ingestion_service import ingest_file_sync
from src.config import infra, settings

logger = logging.getLogger(__name__)

DispatchMode = Literal["queued", "inline"]

# Strong references keep fire-and-forget ingest tasks from being garbage
# collected before they finish.
_background_tasks: set[asyncio.Task] = set()


class IngestionSaturatedError(RuntimeError):
    """Raised when the bounded inline ingestion queue is full."""


class InlineIngestionPool:
    """Counts in-flight inline ingestions so load cannot grow unbounded."""

    def __init__(self, max_in_flight: int) -> None:
        self._max = max(1, max_in_flight)
        self._in_flight = 0

    def try_reserve(self) -> bool:
        if self._in_flight >= self._max:
            return False
        self._in_flight += 1
        return True

    def release(self) -> None:
        if self._in_flight > 0:
            self._in_flight -= 1

    @property
    def in_flight(self) -> int:
        return self._in_flight


_pool: InlineIngestionPool | None = None


def get_inline_pool() -> InlineIngestionPool:
    global _pool
    if _pool is None:
        _pool = InlineIngestionPool(settings.INGEST_INLINE_CONCURRENCY)
    return _pool


def reserve_ingestion_slot() -> None:
    """Claim capacity before a document row exists.

    Raises:
        IngestionSaturatedError: when the inline queue is full and Celery is
            not a viable path.
    """
    if infra.workers_enabled:
        return
    if not get_inline_pool().try_reserve():
        raise IngestionSaturatedError(
            "Ingestion queue is saturated. Retry with a short backoff."
        )


def release_ingestion_slot() -> None:
    if not infra.workers_enabled:
        get_inline_pool().release()


async def _mark_failed(tenant_id: str, document_id: str, reason: str) -> None:
    safe_reason = (reason or "ingestion failed")[:2000]
    try:
        async with tenant_session(tenant_id) as session:
            await session.execute(
                update(DocumentDb)
                .where(DocumentDb.document_id == uuid.UUID(document_id))
                .values(status="FAILED", failure_reason=safe_reason)
            )
    except Exception:
        logger.exception(
            "Could not mark document '%s' FAILED (tenant=%s)", document_id, tenant_id
        )


async def _run_inline(
    *,
    document_id: str,
    tenant_id: str,
    file_content: bytes,
    filename: str,
    mime_type: str,
    file_hash: str,
    tags: list[str] | None,
    doc_metadata: dict | None,
) -> None:
    try:
        await ingest_file_sync(
            tenant_id=tenant_id,
            document_id=document_id,
            filename=filename,
            file_content=file_content,
            file_hash=file_hash,
            mime_type=mime_type,
            tags=tags,
            doc_metadata=doc_metadata,
        )
        logger.info(
            "Inline ingestion finished (tenant=%s document=%s)", tenant_id, document_id
        )
    except Exception as exc:
        logger.exception(
            "Inline ingestion failed (tenant=%s document=%s): %s",
            tenant_id,
            document_id,
            exc,
        )
        await _mark_failed(tenant_id, document_id, f"inline ingestion failed: {exc}")
    finally:
        get_inline_pool().release()


async def _try_enqueue_celery(
    *, tenant_id: str, document_id: str, storage_path: str, mime_type: str
) -> bool:
    if celery_app is None or not infra.workers_enabled:
        return False
    try:
        await asyncio.wait_for(
            asyncio.to_thread(
                celery_app.send_task,
                "process_document",
                args=[document_id, tenant_id, storage_path, mime_type],
                queue="ingestion.parse",
            ),
            timeout=3.0,
        )
        return True
    except Exception as exc:
        logger.warning(
            "Celery dispatch unavailable; using inline ingestion (tenant=%s document=%s): %s",
            tenant_id,
            document_id,
            exc,
        )
        return False


async def dispatch_ingestion(
    *,
    document_id: str,
    tenant_id: str,
    storage_path: str,
    file_content: bytes,
    filename: str,
    mime_type: str,
    file_hash: str,
    tags: list[str] | None = None,
    doc_metadata: dict | None = None,
) -> DispatchMode:
    """Queue or run ingestion. Assumes `reserve_ingestion_slot()` succeeded."""
    if await _try_enqueue_celery(
        tenant_id=tenant_id,
        document_id=document_id,
        storage_path=storage_path,
        mime_type=mime_type,
    ):
        release_ingestion_slot()
        return "queued"

    if infra.workers_enabled and not get_inline_pool().try_reserve():
        # Workers are enabled but the broker is down. Reserve inline capacity
        # explicitly; saturation here is a real overload signal.
        await _mark_failed(
            tenant_id,
            document_id,
            "celery broker unreachable and inline queue saturated",
        )
        raise IngestionSaturatedError(
            "Celery broker unreachable and inline queue is saturated."
        )

    try:
        task = asyncio.create_task(
            _run_inline(
                document_id=document_id,
                tenant_id=tenant_id,
                file_content=file_content,
                filename=filename,
                mime_type=mime_type,
                file_hash=file_hash,
                tags=tags,
                doc_metadata=doc_metadata,
            )
        )
    except Exception:
        get_inline_pool().release()
        raise
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return "inline"

async def ingest_now(
    *,
    document_id: str,
    tenant_id: str,
    file_content: bytes,
    filename: str,
    mime_type: str,
    file_hash: str,
    tags: list[str] | None = None,
    doc_metadata: dict | None = None,
):
    """Run ingestion synchronously in the request path (raw/clip ingest)."""
    return await ingest_file_sync(
        tenant_id=tenant_id,
        document_id=document_id,
        filename=filename,
        file_content=file_content,
        file_hash=file_hash,
        mime_type=mime_type,
        tags=tags,
        doc_metadata=doc_metadata,
    )
