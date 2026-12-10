"""DP-015: codebase/doc RAG sync is dry-run by default and idempotent."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


def _load_script():
    path = Path(__file__).resolve().parents[3] / "scripts" / "sync_codebase_rag.py"
    spec = importlib.util.spec_from_file_location("sync_codebase_rag", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Repo:
    def __init__(self, documents=None):
        self.documents = documents or {}
        self.reads = 0

    async def get_document(self, tenant_id, document_id):
        self.reads += 1
        return self.documents.get(document_id)


class _ExplodingRepo:
    async def get_document(self, *args, **kwargs):
        raise AssertionError("dry run must not touch the database")


@pytest.mark.asyncio
async def test_dry_run_writes_nothing(tmp_path, monkeypatch, capsys):
    script = _load_script()
    (tmp_path / "README.md").write_text("# Docs\n\nHello world.\n", encoding="utf-8")
    monkeypatch.setattr(script, "PUBLIC_DOC_FILES", ["README.md"])

    stats = await script.process_ingestion(
        "public_docs", docs_dir=tmp_path, apply=False, document_repo=_ExplodingRepo()
    )

    output = capsys.readouterr().out
    assert stats["discovered"] == 1
    assert stats["chunks"] > 0
    assert stats["created"] == 0
    assert stats["updated"] == 0
    assert "No writes performed" in output
    assert "Ingested" not in output


@pytest.mark.asyncio
async def test_apply_twice_creates_no_duplicates(tmp_path, monkeypatch):
    script = _load_script()
    (tmp_path / "README.md").write_text("# Docs\n\nHello world.\n", encoding="utf-8")
    monkeypatch.setattr(script, "PUBLIC_DOC_FILES", ["README.md"])

    repo = _Repo()
    calls = []

    async def _ingest(**kwargs):
        calls.append(kwargs)
        repo.documents[kwargs["document_id"]] = SimpleNamespace(
            file_hash=kwargs["file_hash"]
        )
        return SimpleNamespace(document_id=kwargs["document_id"])

    first = await script.process_ingestion(
        "public_docs",
        tenant_id="00000000-0000-0000-0000-000000000001",
        docs_dir=tmp_path,
        apply=True,
        document_repo=repo,
        ingest_fn=_ingest,
        embedder=SimpleNamespace(),
    )
    second = await script.process_ingestion(
        "public_docs",
        tenant_id="00000000-0000-0000-0000-000000000001",
        docs_dir=tmp_path,
        apply=True,
        document_repo=repo,
        ingest_fn=_ingest,
        embedder=SimpleNamespace(),
    )

    assert first["created"] == 1
    assert first["updated"] == 0
    assert second["created"] == 0
    assert second["skipped"] == 1
    assert len(repo.documents) == 1
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_apply_reports_failures_and_updates(tmp_path, monkeypatch):
    script = _load_script()
    path = tmp_path / "README.md"
    path.write_text("# Docs\n\nv1\n", encoding="utf-8")
    monkeypatch.setattr(script, "PUBLIC_DOC_FILES", ["README.md"])
    tenant_id = "00000000-0000-0000-0000-000000000001"

    repo = _Repo()
    created_id = str(
        script.uuid.uuid5(
            script.uuid.NAMESPACE_URL,
            f"retriever:rag-sync:{tenant_id}:public_docs:README.md",
        )
    )
    repo.documents[created_id] = SimpleNamespace(file_hash="stale")

    async def _fail(**kwargs):
        raise RuntimeError("embedding provider unavailable")

    failed = await script.process_ingestion(
        "public_docs",
        tenant_id=tenant_id,
        docs_dir=tmp_path,
        apply=True,
        document_repo=repo,
        ingest_fn=_fail,
        embedder=SimpleNamespace(),
    )
    assert failed["failed"] == 1
    assert failed["created"] == 0

    updated = []

    async def _update(**kwargs):
        updated.append(kwargs["document_id"])
        return SimpleNamespace(document_id=kwargs["document_id"])

    stats = await script.process_ingestion(
        "public_docs",
        tenant_id=tenant_id,
        docs_dir=tmp_path,
        apply=True,
        document_repo=repo,
        ingest_fn=_update,
        embedder=SimpleNamespace(),
    )
    assert stats["updated"] == 1
    assert updated == [created_id]
