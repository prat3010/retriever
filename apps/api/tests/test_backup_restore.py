"""DP-011: canonical backup path and truthful restore accounting."""

import gzip
import hashlib
import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from src.adapters.api.security import verify_admin_key
from src.adapters.backup.cloud_restore_adapter import CloudRestoreAdapter
from src.domain.abstractions.backup import RestoreRequest
from src.main import app

client = TestClient(app)


class _FakeSession:
    def __init__(self, inserted_per_table):
        self._inserted = list(inserted_per_table)

    async def execute(self, statement, params=None):
        result = MagicMock()
        count = self._inserted.pop(0) if self._inserted else 0
        result.all.return_value = [object()] * count
        return result

    async def commit(self):
        return None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


def _encrypted_payload(adapter: CloudRestoreAdapter, payload: dict) -> tuple[bytes, str]:
    raw = gzip.compress(json.dumps(payload).encode("utf-8"))
    ciphertext = adapter._fernet.encrypt(raw)
    return ciphertext, hashlib.sha256(ciphertext).hexdigest()


@pytest.mark.asyncio
async def test_restore_reports_inserted_and_skipped_rows(monkeypatch, tmp_path):
    adapter = CloudRestoreAdapter(
        master_key="test-backup-key", local_backup_dir=str(tmp_path)
    )
    payload = {
        "tables": {
            "tenants": [{"tenant_id": "t1"}],
            "documents": [{"document_id": "d1"}, {"document_id": "d2"}],
        }
    }
    ciphertext, digest = _encrypted_payload(adapter, payload)

    async def _read(snapshot_id):
        return ciphertext, digest

    monkeypatch.setattr(adapter, "_read_archive_bytes", _read)
    fake_session = _FakeSession(inserted_per_table=[1, 1])
    monkeypatch.setattr(
        "src.adapters.backup.cloud_restore_adapter.tenant_session",
        lambda **kwargs: fake_session,
    )

    result = await adapter.restore_snapshot(
        RestoreRequest(snapshot_id="snap_1", dry_run=False)
    )

    assert result.status.value == "success"
    assert result.total_rows_restored == 2
    assert result.rows_skipped == 1
    assert result.tables_restored == ["tenants", "documents"]
    assert "inserted 2 of 3" in result.message


@pytest.mark.asyncio
async def test_dry_run_does_not_claim_rows_were_written(monkeypatch, tmp_path):
    adapter = CloudRestoreAdapter(
        master_key="test-backup-key", local_backup_dir=str(tmp_path)
    )
    payload = {"tables": {"tenants": [{"tenant_id": "t1"}]}}
    ciphertext, digest = _encrypted_payload(adapter, payload)

    async def _read(snapshot_id):
        return ciphertext, digest

    monkeypatch.setattr(adapter, "_read_archive_bytes", _read)

    result = await adapter.restore_snapshot(
        RestoreRequest(snapshot_id="snap_1", dry_run=True)
    )

    assert result.status.value == "dry_run_passed"
    assert result.total_rows_restored == 1
    assert result.rows_skipped == 0
    assert "Database state untouched" in result.message


@pytest.mark.asyncio
async def test_hash_mismatch_fails_closed(monkeypatch, tmp_path):
    adapter = CloudRestoreAdapter(
        master_key="test-backup-key", local_backup_dir=str(tmp_path)
    )
    payload = {"tables": {"tenants": [{"tenant_id": "t1"}]}}
    ciphertext, _ = _encrypted_payload(adapter, payload)

    async def _read(snapshot_id):
        return ciphertext, "0" * 64

    monkeypatch.setattr(adapter, "_read_archive_bytes", _read)

    result = await adapter.restore_snapshot(
        RestoreRequest(snapshot_id="snap_1", dry_run=True)
    )

    assert result.status.value == "failed"
    assert "hash mismatch" in result.message.lower()


def test_cloud_backup_endpoints_are_501_by_default():
    app.dependency_overrides[verify_admin_key] = lambda: True
    try:
        for method, path, body in [
            ("get", "/v1/admin/platform/backups", None),
            ("post", "/v1/admin/platform/backups/trigger", {}),
            (
                "post",
                "/v1/admin/platform/backups/restore",
                {"snapshot_id": "snap_1", "dry_run": True},
            ),
        ]:
            if method == "get":
                response = client.get(path)
            else:
                response = client.post(path, json=body)
            assert response.status_code == 501, path
            assert "backup-db.sh" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()
