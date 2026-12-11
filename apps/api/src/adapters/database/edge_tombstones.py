"""Tombstone recording for edge replication (DP-012).

Every path that deletes document chunks must first record the affected chunk
IDs so offline edge nodes can delete their replicas. `sync_seq` is allocated
from the same Postgres sequence that assigns `document_chunks.sync_seq`.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.adapters.database.models import DocumentChunkDb, DocumentChunkTombstoneDb


async def record_chunk_tombstones(
    session: AsyncSession,
    *,
    tenant_id: str | uuid.UUID,
    document_id: str | uuid.UUID | None = None,
    chunk_ids: Sequence[str | uuid.UUID] | None = None,
) -> int:
    """Insert tombstones for chunks that are about to be deleted.

    Supply either `document_id` (all chunks of one document) or `chunk_ids`.
    Must run before the chunk rows are deleted. Returns the number of rows the
    INSERT selected, or 0 when nothing matched.
    """
    if document_id is None and not chunk_ids:
        return 0

    tenant_uuid = uuid.UUID(str(tenant_id))
    stmt = select(
        DocumentChunkDb.tenant_id,
        DocumentChunkDb.chunk_id,
        func.nextval("document_chunks_sync_seq").label("sync_seq"),
        # Client-side column defaults are evaluated once per statement, which
        # would insert the same primary key for every row. Let Postgres
        # generate a unique tombstone id and timestamp per selected chunk.
        func.gen_random_uuid().label("tombstone_id"),
        func.now().label("deleted_at"),
    ).where(DocumentChunkDb.tenant_id == tenant_uuid)

    if document_id is not None:
        stmt = stmt.where(DocumentChunkDb.document_id == uuid.UUID(str(document_id)))
    if chunk_ids is not None:
        stmt = stmt.where(
            DocumentChunkDb.chunk_id.in_(
                [uuid.UUID(str(chunk_id)) for chunk_id in chunk_ids]
            )
        )

    result = await session.execute(
        insert(DocumentChunkTombstoneDb).from_select(
            ["tenant_id", "chunk_id", "sync_seq", "tombstone_id", "deleted_at"], stmt
        )
    )
    return result.rowcount or 0
