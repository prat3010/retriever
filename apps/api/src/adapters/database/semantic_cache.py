import json
import uuid

from sqlalchemy import text

from src.adapters.database.connection import engine
from src.domain.abstractions.retrieval import SearchResult, SemanticCacheProvider


class PgSemanticCacheAdapter(SemanticCacheProvider):
    """pgvector-backed semantic cache.

    Every entry carries a `fingerprint` covering the access scope of the query
    (tenant, filters, tags, collection, user, role, groups, top_k, flags).
    Lookups without a fingerprint miss by design: an unfingerprinted row cannot
    be proven safe to return.
    """

    async def get_cached_search(
        self,
        tenant_id: str,
        query_embedding: list[float],
        fingerprint: str = "",
    ) -> list[SearchResult] | None:
        if not fingerprint:
            return None
        uuid.UUID(tenant_id)
        embedding_str = "[" + ",".join(str(v) for v in query_embedding) + "]"
        async with engine.begin() as conn:
            # Set local tenant RLS context for select query safely via set_config
            await conn.execute(
                text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
                {"tenant_id": tenant_id},
            )
            res = await conn.execute(
                text(
                    """
                    SELECT search_results, (embedding <=> CAST(:embedding AS vector)) as distance FROM semantic_cache 
                    WHERE tenant_id = :tenant_id
                    AND fingerprint = :fingerprint
                    AND expires_at > NOW()
                    ORDER BY embedding <=> CAST(:embedding AS vector) LIMIT 1
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "fingerprint": fingerprint,
                    "embedding": embedding_str,
                },
            )
            row = res.fetchone()
            if row and row[1] is not None and row[1] < 0.01:
                cached_results_raw = (
                    json.loads(row[0]) if isinstance(row[0], str) else row[0]
                )
                results = []
                for item in cached_results_raw:
                    results.append(
                        SearchResult(
                            chunk_id=item["chunk_id"],
                            document_id=item["document_id"],
                            content=item["content"],
                            score=item["score"],
                            metadata=item.get("metadata", {}),
                        )
                    )
                return results
        return None

    async def get_cached_search_by_query_text(
        self,
        tenant_id: str,
        query_text: str,
        fingerprint: str = "",
    ) -> list[SearchResult] | None:
        if not fingerprint:
            return None
        uuid.UUID(tenant_id)
        async with engine.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
                {"tenant_id": tenant_id},
            )
            res = await conn.execute(
                text(
                    """
                    SELECT search_results FROM semantic_cache 
                    WHERE tenant_id = :tenant_id
                    AND fingerprint = :fingerprint
                    AND LOWER(TRIM(query_text)) = LOWER(TRIM(:query_text))
                    AND expires_at > NOW()
                    ORDER BY created_at DESC LIMIT 1
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "fingerprint": fingerprint,
                    "query_text": query_text,
                },
            )
            row = res.fetchone()
            if row and row[0]:
                cached_results_raw = (
                    json.loads(row[0]) if isinstance(row[0], str) else row[0]
                )
                results = []
                for item in cached_results_raw:
                    results.append(
                        SearchResult(
                            chunk_id=item["chunk_id"],
                            document_id=item["document_id"],
                            content=item["content"],
                            score=item["score"],
                            metadata=item.get("metadata", {}),
                        )
                    )
                return results
        return None

    async def cache_search(
        self,
        tenant_id: str,
        query_text: str,
        query_embedding: list[float],
        results: list[SearchResult],
        fingerprint: str = "",
    ) -> None:
        if not fingerprint:
            # Never write an entry that cannot be scoped on read.
            return
        embedding_str = "[" + ",".join(str(v) for v in query_embedding) + "]"
        results_serializable = []
        for r in results:
            results_serializable.append(
                {
                    "chunk_id": r.chunk_id,
                    "document_id": r.document_id,
                    "content": r.content,
                    "score": r.score,
                    "metadata": r.metadata,
                }
            )

        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
            await conn.execute(
                text(
                    """
                    INSERT INTO semantic_cache 
                    (cache_id, tenant_id, query_text, embedding, search_results, fingerprint, created_at, expires_at)
                    VALUES (:cache_id, :tenant_id, :query_text, CAST(:embedding AS vector), :search_results, :fingerprint, NOW(), NOW() + INTERVAL '24 hours')
                    """
                ),
                {
                    "cache_id": str(uuid.uuid4()),
                    "tenant_id": tenant_id,
                    "query_text": query_text,
                    "embedding": embedding_str,
                    "search_results": json.dumps(results_serializable),
                    "fingerprint": fingerprint,
                },
            )

    async def purge_tenant_cache(self, tenant_id: str) -> int:
        """Permanently delete all cached query embeddings for the specified tenant."""
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
            res = await conn.execute(
                text("DELETE FROM semantic_cache WHERE tenant_id = :tenant_id"),
                {"tenant_id": tenant_id},
            )
            return res.rowcount or 0

    async def purge_document_cache(self, tenant_id: str, document_id: str) -> int:
        """Delete cached result sets that reference a document.

        Over-purging is safe: a cache miss only costs a fresh retrieval.
        """
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
            res = await conn.execute(
                text(
                    """
                    DELETE FROM semantic_cache
                    WHERE tenant_id = :tenant_id
                    AND search_results @> jsonb_build_array(
                        jsonb_build_object(
                            'document_id', CAST(:document_id AS text)
                        )
                    )
                    """
                ),
                {"tenant_id": tenant_id, "document_id": document_id},
            )
            return res.rowcount or 0

    async def get_tenant_cache_stats(self, tenant_id: str) -> dict[str, int]:
        """Fetch total active cached vector count for the specified tenant."""
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL app.bypass_rls = 'true'"))
            res = await conn.execute(
                text(
                    "SELECT count(*) FROM semantic_cache WHERE tenant_id = :tenant_id AND expires_at > NOW()"
                ),
                {"tenant_id": tenant_id},
            )
            count = res.scalar() or 0
            return {"total_vectors": int(count)}
