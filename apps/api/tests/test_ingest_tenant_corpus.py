"""DP-018: corpus loader is dry-run by default and idempotent with --apply."""

import importlib.util
import uuid
from pathlib import Path

import pytest


def _load_loader():
    path = Path(__file__).resolve().parents[3] / "scripts" / "ingest_tenant_corpus.py"
    spec = importlib.util.spec_from_file_location("ingest_tenant_corpus", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _FakeConnection:
    def __init__(self, existing_ids=None):
        self.existing_ids = set(existing_ids or [])
        self.executed: list[tuple[str, object]] = []
        self.executemany_calls: list[tuple[str, object]] = []

    async def fetch(self, statement, params=None):
        return [
            {"document_id": doc_id}
            for doc_id in params or []
            if doc_id in self.existing_ids
        ]

    async def execute(self, statement, params=None):
        self.executed.append((statement, params))
        return "SELECT 1"

    async def executemany(self, statement, params=None):
        self.executemany_calls.append((statement, params))
        return None

    def transaction(self):
        return _FakeTransaction()


class _FakeEmbedder:
    async def embed_batch(self, texts):
        return [[0.1] * 8 for _ in texts]


class _FakeChunker:
    def split_text_with_offsets(self, content, chunk_size, overlap):
        return [{"content": "alpha", "metadata": {}}, {"content": "beta", "metadata": {}}]


@pytest.mark.asyncio
async def test_dry_run_writes_nothing(tmp_path):
    loader = _load_loader()
    (tmp_path / "notes.md").write_text("# Notes\n", encoding="utf-8")
    tenant = {"name": "Test", "tenant_id": uuid.uuid4(), "dir": tmp_path}

    result = await loader.ingest_tenant(
        None, tenant, None, _FakeChunker(), apply=False
    )

    assert result["docs"] == 1
    assert result["chunks"] == 2
    assert result["vectors"] == 0
    assert result["skipped"] == 1


@pytest.mark.asyncio
async def test_apply_is_idempotent_and_purges_old_chunks(tmp_path):
    loader = _load_loader()
    content = "# Notes\n"
    (tmp_path / "notes.md").write_text(content, encoding="utf-8")
    tenant = {"name": "Test", "tenant_id": uuid.uuid4(), "dir": tmp_path}

    inspect_conn = _FakeConnection()
    first = await loader.ingest_tenant(
        inspect_conn, tenant, _FakeEmbedder(), _FakeChunker(), apply=True
    )
    assert first["created"] == 1
    assert first["updated"] == 0

    # Re-run against the document created by the first run: deterministic ID
    # means the row is updated, not duplicated, and old chunks are removed.
    doc_id = inspect_conn.executemany_calls[0][1][0][0]
    second_conn = _FakeConnection(existing_ids={doc_id})
    second = await loader.ingest_tenant(
        second_conn, tenant, _FakeEmbedder(), _FakeChunker(), apply=True
    )

    assert second["created"] == 0
    assert second["updated"] == 1
    statements = "\n".join(statement for statement, _ in second_conn.executed)
    assert "DELETE FROM public.document_chunks" in statements
    assert "DELETE FROM public.vector_records" in statements
    assert "set_config('app.bypass_rls', 'true', true)" in statements
    document_insert = second_conn.executemany_calls[0][0]
    assert "ON CONFLICT (document_id) DO UPDATE" in document_insert

    # Same input -> same deterministic document ID on every run.
    assert second_conn.executemany_calls[0][1][0][0] == doc_id
