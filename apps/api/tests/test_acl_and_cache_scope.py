"""ACL identity, cache scoping, and edge tenant isolation (DP-004/005/006)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from src.adapters.api.security import get_current_user_id, resolve_acl_identity
from src.adapters.database.semantic_cache import PgSemanticCacheAdapter
from src.domain.abstractions.identity import UserContext
from src.domain.abstractions.retrieval import MetadataFilter, SearchQuery
from src.domain.retrieval.search_service import compute_cache_fingerprint

JWT_USER = "11111111-1111-1111-1111-111111111111"
DELEGATED_USER = "22222222-2222-2222-2222-222222222222"
TENANT = "33333333-3333-3333-3333-333333333333"


def _context(**overrides) -> UserContext:
    values = {
        "user_id": "",
        "tenant_id": TENANT,
        "roles": ["client"],
        "scopes": ["document:read"],
    }
    values.update(overrides)
    return UserContext(**values)


# --- ACL identity ---------------------------------------------------------


@pytest.mark.asyncio
async def test_jwt_subject_wins_over_delegated_header():
    with patch(
        "src.adapters.api.security._user_belongs_to_tenant",
        new_callable=AsyncMock,
    ) as membership:
        subject, role = await resolve_acl_identity(
            _context(user_id=JWT_USER, roles=["admin"]), DELEGATED_USER
        )

    assert subject == JWT_USER
    assert role == "admin"
    membership.assert_not_awaited()


@pytest.mark.asyncio
async def test_service_key_delegation_requires_tenant_membership():
    with patch(
        "src.adapters.api.security._user_belongs_to_tenant",
        new_callable=AsyncMock,
        return_value=True,
    ) as membership:
        subject, role = await resolve_acl_identity(_context(), DELEGATED_USER)

    assert subject == DELEGATED_USER
    assert role == "service"
    membership.assert_awaited_once_with(DELEGATED_USER, TENANT)


@pytest.mark.asyncio
async def test_service_key_cannot_delegate_outside_tenant():
    with patch(
        "src.adapters.api.security._user_belongs_to_tenant",
        new_callable=AsyncMock,
        return_value=False,
    ):
        with pytest.raises(HTTPException) as exc:
            await resolve_acl_identity(_context(), DELEGATED_USER)

    assert exc.value.status_code == 403
    assert "does not belong" in exc.value.detail


@pytest.mark.asyncio
async def test_delegated_user_must_be_a_uuid():
    with pytest.raises(HTTPException) as exc:
        await resolve_acl_identity(_context(), "not-a-uuid")

    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_client_key_without_delegation_is_rejected():
    with pytest.raises(HTTPException) as exc:
        await get_current_user_id(x_user_id=None, user_context=_context())

    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_admin_star_key_may_delegate_without_membership_lookup():
    admin = _context(user_id="", tenant_id="*", roles=["admin"], scopes=["admin:*"])
    with patch(
        "src.adapters.api.security._user_belongs_to_tenant",
        new_callable=AsyncMock,
    ) as membership:
        subject = await get_current_user_id(
            x_user_id=DELEGATED_USER, user_context=admin
        )

    assert subject == DELEGATED_USER
    membership.assert_not_awaited()


# --- Cache fingerprint ----------------------------------------------------


def _query(**overrides) -> SearchQuery:
    values = {
        "query": "retrieval architecture",
        "tenant_id": TENANT,
        "user_id": JWT_USER,
        "user_role": "client",
        "user_groups": ["engineering"],
    }
    values.update(overrides)
    return SearchQuery(**values)


def test_cache_fingerprint_ignores_query_text_but_tracks_scope():
    base = compute_cache_fingerprint(_query())
    assert compute_cache_fingerprint(_query(query="completely different")) == base

    other_tenant = compute_cache_fingerprint(
        _query(tenant_id="44444444-4444-4444-4444-444444444444")
    )
    other_user = compute_cache_fingerprint(
        _query(user_id="55555555-5555-5555-5555-555555555555")
    )
    other_role = compute_cache_fingerprint(_query(user_role="admin"))
    other_groups = compute_cache_fingerprint(_query(user_groups=["finance"]))
    other_collection = compute_cache_fingerprint(_query(collection_id="col-1"))
    other_filter = compute_cache_fingerprint(
        _query(filters=[MetadataFilter(field="dept", operator="eq", value="legal")])
    )

    assert len(
        {
            base,
            other_tenant,
            other_user,
            other_role,
            other_groups,
            other_collection,
            other_filter,
        }
    ) == 7


def test_cache_fingerprint_filter_order_is_stable():
    a = MetadataFilter(field="dept", operator="eq", value="legal")
    b = MetadataFilter(field="year", operator="gte", value=2020)

    assert compute_cache_fingerprint(
        _query(filters=[a, b])
    ) == compute_cache_fingerprint(_query(filters=[b, a]))


@pytest.mark.asyncio
async def test_cache_lookup_without_fingerprint_misses_without_querying():
    adapter = PgSemanticCacheAdapter()
    with patch("src.adapters.database.semantic_cache.engine") as mock_engine:
        result = await adapter.get_cached_search(
            TENANT, [0.1, 0.2], fingerprint=""
        )

    assert result is None
    mock_engine.begin.assert_not_called()


@pytest.mark.asyncio
async def test_purge_document_cache_is_tenant_and_document_scoped():
    adapter = PgSemanticCacheAdapter()
    with patch("src.adapters.database.semantic_cache.engine") as mock_engine:
        mock_conn = AsyncMock()
        mock_engine.begin.return_value.__aenter__.return_value = mock_conn
        mock_conn.execute.return_value = MagicMock(rowcount=2)

        deleted = await adapter.purge_document_cache(TENANT, "doc-123")

    assert deleted == 2
    sql_call = mock_conn.execute.call_args
    sql_text = str(sql_call.args[0])
    params = sql_call.args[1]
    assert "DELETE FROM semantic_cache" in sql_text
    assert "tenant_id = :tenant_id" in sql_text
    assert "document_id" in sql_text
    # Postgres cannot infer the type of a bare parameter inside
    # jsonb_build_object, so the cast is required for the delete to run.
    assert "CAST(:document_id AS text)" in sql_text
    assert params == {"tenant_id": TENANT, "document_id": "doc-123"}


# --- Edge tenant isolation ------------------------------------------------


def test_edge_registry_isolates_tenant_databases(tmp_path):
    import numpy as np

    from src.adapters.edge_sync.edge_engine_registry import EdgeEngineRegistry
    from src.domain.abstractions.edge_sync import (
        ChunkSyncItem,
        EdgeSearchRequest,
        VectorSyncItem,
    )
    from src.domain.edge_sync.delta_calculator import EdgeDeltaCalculator

    registry = EdgeEngineRegistry(base_dir=str(tmp_path), max_tenants=4)
    tenant_a = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    tenant_b = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

    engine_a = registry.get(tenant_a)
    engine_b = registry.get(tenant_b)
    assert engine_a is not engine_b
    assert engine_a.db_path != engine_b.db_path

    embedding = np.zeros(768, dtype=np.float32)
    embedding[0] = 1.0
    delta = EdgeDeltaCalculator().calculate_delta(
        tenant_id=tenant_a,
        since_seq=0,
        high_watermark_seq=1,
        chunks=[
            ChunkSyncItem(
                chunk_id="chunk-a",
                document_id="doc-a",
                chunk_index=0,
                content="Tenant A private compensation policy",
                sequence_num=1,
            )
        ],
        vectors=[
            VectorSyncItem(
                chunk_id="chunk-a", embedding=embedding.tolist(), dimension=768
            )
        ],
    )
    engine_a.apply_delta(delta)

    request = EdgeSearchRequest(query="private compensation policy", top_k=5)
    results_a = engine_a.search_hybrid(request, tenant_id=tenant_a)
    results_b = engine_b.search_hybrid(request, tenant_id=tenant_b)

    assert [r.chunk_id for r in results_a.results] == ["chunk-a"]
    assert results_b.results == []


def test_edge_registry_evicts_least_recently_used_tenant(tmp_path):
    from src.adapters.edge_sync.edge_engine_registry import EdgeEngineRegistry

    registry = EdgeEngineRegistry(base_dir=str(tmp_path), max_tenants=2)
    registry.get("tenant-a")
    registry.get("tenant-b")
    registry.get("tenant-a")  # refresh A
    registry.get("tenant-c")

    assert registry.size == 2
    assert set(registry._engines) == {"tenant-a", "tenant-c"}
