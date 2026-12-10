"""Document metadata repository implementation."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select

from src.adapters.database.connection import tenant_session
from src.adapters.database.models import DocumentChunkDb, DocumentDb, VectorRecordDb
from src.adapters.database.pagination import decode_cursor, encode_cursor
from src.domain.abstractions.ingestion import (
    Document,
    DocumentChunk,
    DocumentRepository,
)

logger = logging.getLogger(__name__)


class SqlDocumentRepository(DocumentRepository):
    """SQLAlchemy-backed document metadata repository."""

    def _to_domain(self, row: DocumentDb) -> Document:
        return Document(
            document_id=str(row.document_id),
            tenant_id=str(row.tenant_id),
            collection_id=str(row.collection_id) if row.collection_id else None,
            filename=row.filename,
            file_hash=row.file_hash or "",
            storage_path=row.storage_path or "",
            file_size=row.file_size,
            mime_type=row.mime_type,
            status=row.status,
            tags=list(row.tags or []),
            created_at=row.created_at.isoformat(),
            updated_at=row.updated_at.isoformat(),
        )

    async def list_documents(
        self, tenant_id: str, collection_id: str | None = None, bypass_rls: bool = False
    ) -> list[Document]:
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = select(DocumentDb).where(
                DocumentDb.is_deleted == False,
            )
            if tenant_id and tenant_id != "*":
                stmt = stmt.where(DocumentDb.tenant_id == uuid.UUID(tenant_id))
            if collection_id:
                stmt = stmt.where(DocumentDb.collection_id == uuid.UUID(collection_id))
            stmt = stmt.order_by(DocumentDb.created_at.desc())
            return [
                self._to_domain(r)
                for r in (await session.execute(stmt)).scalars().all()
            ]

    async def get_document(
        self, tenant_id: str, document_id: str, bypass_rls: bool = False
    ) -> Document | None:
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = select(DocumentDb).where(
                DocumentDb.tenant_id == uuid.UUID(tenant_id),
                DocumentDb.document_id == uuid.UUID(document_id),
                DocumentDb.is_deleted == False,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            return self._to_domain(row) if row else None

    async def find_by_hash(self, tenant_id: str, file_hash: str) -> Document | None:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(DocumentDb).where(
                DocumentDb.tenant_id == uuid.UUID(tenant_id),
                DocumentDb.file_hash == file_hash,
                DocumentDb.is_deleted == False,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            return self._to_domain(row) if row else None

    async def create_document(self, tenant_id: str, doc: Document) -> None:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(DocumentDb).where(
                DocumentDb.tenant_id == uuid.UUID(tenant_id),
                DocumentDb.document_id == uuid.UUID(doc.document_id),
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if existing:
                existing.status = doc.status
                existing.filename = doc.filename
                existing.file_hash = doc.file_hash
                existing.storage_path = doc.storage_path
                existing.file_size = doc.file_size
                existing.mime_type = doc.mime_type
                existing.tags = doc.tags
                existing.updated_at = datetime.now(UTC)
            else:
                session.add(
                    DocumentDb(
                        document_id=uuid.UUID(doc.document_id),
                        tenant_id=uuid.UUID(tenant_id),
                        collection_id=uuid.UUID(doc.collection_id)
                        if doc.collection_id
                        else None,
                        filename=doc.filename,
                        file_hash=doc.file_hash,
                        storage_path=doc.storage_path,
                        file_size=doc.file_size,
                        mime_type=doc.mime_type,
                        status=doc.status,
                        tags=doc.tags,
                    )
                )
            await session.flush()

    async def soft_delete(self, tenant_id: str, document_id: str) -> str | None:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(DocumentDb).where(
                DocumentDb.tenant_id == uuid.UUID(tenant_id),
                DocumentDb.document_id == uuid.UUID(document_id),
                DocumentDb.is_deleted == False,
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if not row:
                return None
            storage_path = row.storage_path or ""
            row.is_deleted = True
            # Record deletions for edge replicas before removing the rows.
            from src.adapters.database.edge_tombstones import (
                record_chunk_tombstones,
            )

            await record_chunk_tombstones(
                session,
                tenant_id=tenant_id,
                document_id=document_id,
            )
            await session.execute(
                delete(DocumentChunkDb).where(
                    DocumentChunkDb.document_id == uuid.UUID(document_id),
                    DocumentChunkDb.tenant_id == uuid.UUID(tenant_id),
                )
            )
            await session.flush()

        # A deleted document must not be served from the semantic cache.
        try:
            from src.container import container

            cache_provider = getattr(container.search_service, "cache_provider", None)
            if cache_provider is not None:
                await cache_provider.purge_document_cache(tenant_id, document_id)
        except Exception as exc:
            logger.warning(
                "Failed to purge semantic cache for document '%s': %s", document_id, exc
            )
        return storage_path

    def _chunk_to_domain(self, row: DocumentChunkDb) -> DocumentChunk:
        return DocumentChunk(
            chunk_id=str(row.chunk_id),
            document_id=str(row.document_id),
            tenant_id=str(row.tenant_id),
            collection_id=str(row.collection_id) if row.collection_id else None,
            content=row.content,
            token_count=row.token_count,
            chunk_index=row.chunk_index,
            parent_chunk_id=str(row.parent_chunk_id) if row.parent_chunk_id else None,
            meta_data=dict(row.meta_data or {}),
            created_at=row.created_at.isoformat(),
        )

    async def get_document_chunks(
        self, tenant_id: str, document_id: str
    ) -> list[DocumentChunk]:
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = (
                select(DocumentChunkDb)
                .where(
                    DocumentChunkDb.tenant_id == uuid.UUID(tenant_id),
                    DocumentChunkDb.document_id == uuid.UUID(document_id),
                )
                .order_by(DocumentChunkDb.chunk_index)
            )
            return [
                self._chunk_to_domain(r)
                for r in (await session.execute(stmt)).scalars().all()
            ]

    async def get_chunks_by_ids(
        self, tenant_id: str, chunk_ids: list[str]
    ) -> list[DocumentChunk]:
        if not chunk_ids:
            return []
        uuids = []
        for cid in chunk_ids:
            try:
                uuids.append(uuid.UUID(cid))
            except ValueError:
                pass
        if not uuids:
            return []
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = select(DocumentChunkDb).where(
                DocumentChunkDb.tenant_id == uuid.UUID(tenant_id),
                DocumentChunkDb.chunk_id.in_(uuids),
            )
            return [
                self._chunk_to_domain(r)
                for r in (await session.execute(stmt)).scalars().all()
            ]

    async def list_documents_cursor(
        self,
        tenant_id: str,
        limit: int = 50,
        cursor: str | None = None,
        bypass_rls: bool = False,
    ) -> tuple[list[Document], str | None, bool]:
        """List documents using cursor-based pagination. Returns (items, next_cursor, has_more)."""
        async with tenant_session(
            tenant_id=tenant_id, bypass_rls=bypass_rls
        ) as session:
            stmt = select(DocumentDb).where(
                DocumentDb.tenant_id == uuid.UUID(tenant_id),
                DocumentDb.is_deleted == False,
            )

            if cursor:
                try:
                    cursor_time, cursor_id = decode_cursor(cursor)
                    stmt = stmt.where(
                        (DocumentDb.created_at < cursor_time)
                        | (
                            (DocumentDb.created_at == cursor_time)
                            & (DocumentDb.document_id < cursor_id)
                        )
                    )
                except ValueError:
                    pass

            stmt = stmt.order_by(
                DocumentDb.created_at.desc(), DocumentDb.document_id.desc()
            ).limit(limit + 1)
            result = await session.execute(stmt)
            rows = result.scalars().all()

            has_more = len(rows) > limit
            if has_more:
                rows = rows[:limit]

            items = [self._to_domain(r) for r in rows]

            next_cursor = None
            if has_more and rows:
                last_item = rows[-1]
                next_cursor = encode_cursor(last_item.created_at, last_item.document_id)

            return items, next_cursor, has_more

    async def get_tenant_chunks_with_embeddings(
        self, tenant_id: str, limit: int = 2000
    ) -> list[tuple[DocumentChunk, list[float]]]:
        """Fetch all chunks and their vector embeddings for a tenant."""
        async with tenant_session(tenant_id=tenant_id) as session:
            stmt = (
                select(DocumentChunkDb, VectorRecordDb.embedding)
                .join(
                    VectorRecordDb, DocumentChunkDb.chunk_id == VectorRecordDb.chunk_id
                )
                .where(DocumentChunkDb.tenant_id == uuid.UUID(tenant_id))
                .limit(limit)
            )
            rows = (await session.execute(stmt)).all()
            results = []
            for chunk_row, embedding in rows:
                chunk = self._chunk_to_domain(chunk_row)
                emb_list = list(embedding) if embedding is not None else []
                results.append((chunk, emb_list))
            return results
