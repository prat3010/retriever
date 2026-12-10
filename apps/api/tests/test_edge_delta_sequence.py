"""DP-012: edge deltas page by monotonic sync_seq and propagate tombstones."""

import uuid
from types import SimpleNamespace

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


class _FakeSession:
    def __init__(self, chunks, vectors, tombstones):
        self.chunks = chunks
        self.vectors = vectors
        self.tombstones = tombstones
        self.statements: list[str] = []

    async def execute(self, statement, params=None):
        sql = str(statement)
        self.statements.append(sql)
        if "document_chunk_tombstones" in sql:
            return _Result(self.tombstones)
        if "document_chunks" in sql:
            return _Result(self.chunks)
        if "vector_records" in sql:
            return _Result(self.vectors)
        return _Result([])


class _SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *args):
        return None


def _chunk(tenant_id, seq):
    chunk_id = uuid.uuid5(uuid.NAMESPACE_URL, f"chunk-{seq}")
    return SimpleNamespace(
        chunk_id=chunk_id,
        tenant_id=tenant_id,
        document_id=uuid.uuid5(uuid.NAMESPACE_URL, "doc-1"),
        chunk_index=seq,
        content=f"chunk {seq}",
        token_count=2,
        meta_data={},
        sync_seq=seq,
    )


def _tombstone(tenant_id, seq, chunk_id):
    return SimpleNamespace(
        tenant_id=tenant_id,
        chunk_id=chunk_id,
        sync_seq=seq,
    )


@pytest.mark.asyncio
async def test_delta_after_seq_returns_new_chunks_and_tombstones(monkeypatch):
    tenant_id = uuid.uuid4()
    chunks = [_chunk(tenant_id, seq) for seq in range(6, 11)]
    deleted_chunk_ids = [_chunk(tenant_id, seq).chunk_id for seq in (3, 4, 5)]
    tombstones = [
        _tombstone(tenant_id, 11 + offset, chunk_id)
        for offset, chunk_id in enumerate(deleted_chunk_ids)
    ]
    session = _FakeSession(chunks=chunks, vectors=[], tombstones=tombstones)

    monkeypatch.setattr(
        "src.adapters.edge_sync.edge_sync_adapter.tenant_session",
        lambda tenant_id: _SessionContext(session),
    )

    delta = await EdgeSyncAdapter(delta_calculator=EdgeDeltaCalculator()).get_delta_for_tenant(
        tenant_id=str(tenant_id), since_seq=5, limit=100
    )

    assert [c.sequence_num for c in delta.added_chunks] == [6, 7, 8, 9, 10]
    assert set(delta.deleted_chunk_ids) == {str(cid) for cid in deleted_chunk_ids}
    assert delta.previous_sequence == 5
    assert delta.checkpoint_sequence == 13
    assert delta.high_watermark_seq == 13

    chunk_sql = next(s for s in session.statements if "document_chunks" in s)
    assert "sync_seq >" in chunk_sql
    assert "OFFSET" not in chunk_sql.upper()


@pytest.mark.asyncio
async def test_no_chunk_is_skipped_after_a_delete(monkeypatch):
    """Ten live chunks, three deleted: a cursor of 5 must still see 6-10."""
    tenant_id = uuid.uuid4()
    live = [_chunk(tenant_id, seq) for seq in (6, 7, 8, 9, 10)]
    tombstones = [
        _tombstone(tenant_id, 11, _chunk(tenant_id, 1).chunk_id),
        _tombstone(tenant_id, 12, _chunk(tenant_id, 2).chunk_id),
        _tombstone(tenant_id, 13, _chunk(tenant_id, 3).chunk_id),
    ]
    session = _FakeSession(chunks=live, vectors=[], tombstones=tombstones)
    monkeypatch.setattr(
        "src.adapters.edge_sync.edge_sync_adapter.tenant_session",
        lambda tenant_id: _SessionContext(session),
    )

    delta = await EdgeSyncAdapter(delta_calculator=EdgeDeltaCalculator()).get_delta_for_tenant(
        tenant_id=str(tenant_id), since_seq=5, limit=100
    )

    assert len(delta.added_chunks) == 5
    assert {c.chunk_index for c in delta.added_chunks} == {6, 7, 8, 9, 10}


def test_apply_delta_removes_tombstoned_chunks_and_vectors():
    engine = SqliteEdgeEngine()
    engine.initialize_schema(":memory:")
    tenant_id = str(uuid.uuid4())
    chunk_ids = [str(uuid.uuid5(uuid.NAMESPACE_URL, f"e-{i}")) for i in range(3)]

    full = EdgeSyncDelta(
        tenant_id=tenant_id,
        added_chunks=[
            ChunkSyncItem(
                chunk_id=chunk_id,
                document_id=str(uuid.uuid4()),
                chunk_index=index,
                content=f"content {index}",
                token_count=1,
                sequence_num=index + 1,
            )
            for index, chunk_id in enumerate(chunk_ids)
        ],
        added_vectors=[
            VectorSyncItem(chunk_id=chunk_id, embedding=[0.1, 0.2], dimension=2)
            for chunk_id in chunk_ids
        ],
        checkpoint_sequence=3,
    )
    engine.apply_delta(full)

    deletion = EdgeSyncDelta(
        tenant_id=tenant_id,
        previous_sequence=3,
        deleted_chunk_ids=[chunk_ids[1]],
        checkpoint_sequence=4,
    )
    engine.apply_delta(deletion)

    conn = engine._get_connection(":memory:")
    rows = conn.execute(
        "SELECT chunk_id FROM document_chunks WHERE tenant_id = ?", (tenant_id,)
    ).fetchall()
    assert [r[0] for r in rows] == [chunk_ids[0], chunk_ids[2]]
    vectors = conn.execute(
        "SELECT chunk_id FROM vector_records WHERE tenant_id = ?", (tenant_id,)
    ).fetchall()
    assert [r[0] for r in vectors] == [chunk_ids[0], chunk_ids[2]]
