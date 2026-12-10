"""DP-012 / DP-004: edge deltas and tombstones never cross tenant scope."""

import uuid

import pytest

from src.adapters.edge_sync.edge_sync_adapter import EdgeSyncAdapter
from src.adapters.edge_sync.sqlite_edge_engine import SqliteEdgeEngine
from src.domain.abstractions.edge_sync import (
    ChunkSyncItem,
    EdgeSyncDelta,
    VectorSyncItem,
)
from src.domain.edge_sync.delta_calculator import EdgeDeltaCalculator


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def scalars(self):
        return self

    def all(self):
        return list(self._rows)


class _Session:
    def __init__(self):
        self.statements: list[str] = []

    async def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        return _Result([])


class _Ctx:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *args):
        return None


@pytest.mark.asyncio
async def test_delta_queries_are_tenant_scoped(monkeypatch):
    tenant_id = uuid.uuid4()
    session = _Session()
    monkeypatch.setattr(
        "src.adapters.edge_sync.edge_sync_adapter.tenant_session",
        lambda tenant_id: _Ctx(session),
    )

    await EdgeSyncAdapter(delta_calculator=EdgeDeltaCalculator()).get_delta_for_tenant(
        tenant_id=str(tenant_id)
    )

    assert session.statements
    for sql in session.statements:
        assert "tenant_id" in sql


def test_tombstone_delete_is_scoped_to_delta_tenant():
    engine = SqliteEdgeEngine()
    engine.initialize_schema(":memory:")
    tenant_a = str(uuid.uuid4())
    tenant_b = str(uuid.uuid4())
    chunk_a = str(uuid.uuid4())
    chunk_b = str(uuid.uuid4())

    for tenant_id, chunk_id in ((tenant_a, chunk_a), (tenant_b, chunk_b)):
        engine.apply_delta(
            EdgeSyncDelta(
                tenant_id=tenant_id,
                added_chunks=[
                    ChunkSyncItem(
                        chunk_id=chunk_id,
                        document_id=str(uuid.uuid4()),
                        content="x",
                    )
                ],
                added_vectors=[
                    VectorSyncItem(chunk_id=chunk_id, embedding=[0.1], dimension=1)
                ],
                checkpoint_sequence=1,
            )
        )

    # A delta for tenant A tries to delete tenant B's chunk id. It must not.
    engine.apply_delta(
        EdgeSyncDelta(
            tenant_id=tenant_a,
            previous_sequence=1,
            deleted_chunk_ids=[chunk_b],
            checkpoint_sequence=2,
        )
    )

    conn = engine._get_connection(":memory:")
    rows = conn.execute(
        "SELECT tenant_id, chunk_id FROM document_chunks ORDER BY tenant_id"
    ).fetchall()
    assert (tenant_a, chunk_a) in rows
    assert (tenant_b, chunk_b) in rows
