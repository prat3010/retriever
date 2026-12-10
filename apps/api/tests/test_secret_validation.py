"""Secret hygiene: production fails closed and bootstrap never leaks values."""

import base64
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from src.adapters.backup.cloud_backup_adapter import CloudBackupAdapter
from src.adapters.backup.cloud_restore_adapter import CloudRestoreAdapter
from src.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[3]


def _production_kwargs(**overrides):
    values = {
        "ENVIRONMENT": "production",
        "ADMIN_MASTER_KEY": "a" * 48,
        "KEY_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
        "SECRET_KEY": "s" * 48,
        "STORAGE_HMAC_KEY": "h" * 48,
        "BACKUP_ENCRYPTION_KEY": "b" * 48,
        "OIDC_AUDIENCE": "client-id.apps.googleusercontent.com",
        "ATTESTATION_AUTHORITY_SEED": "seed-" + "x" * 32,
    }
    values.update(overrides)
    return values


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("ADMIN_MASTER_KEY", "ret_live_master_admin_secret_0000000000000", "ADMIN_MASTER_KEY"),
        ("ADMIN_MASTER_KEY", "short", "ADMIN_MASTER_KEY"),
        ("SECRET_KEY", "retriever-local-dev-secret-key-32-chars-long-min", "SECRET_KEY"),
        ("KEY_ENCRYPTION_KEY", "dGVzdC1lbmNyeXB0aW9uLWtleS0zMi1ieXRlcy1sb25nIQ==", "KEY_ENCRYPTION_KEY"),
        ("STORAGE_HMAC_KEY", "short", "STORAGE_HMAC_KEY"),
        ("BACKUP_ENCRYPTION_KEY", "short", "BACKUP_ENCRYPTION_KEY"),
        ("BACKUP_ENCRYPTION_KEY", "", "BACKUP_ENCRYPTION_KEY"),
        ("OIDC_AUDIENCE", "", "OIDC_AUDIENCE"),
        ("ATTESTATION_AUTHORITY_SEED", "", "ATTESTATION_AUTHORITY_SEED"),
    ],
)
def test_production_rejects_missing_or_placeholder_secrets(field, value, match):
    with pytest.raises(ValueError, match=match):
        Settings(**_production_kwargs(**{field: value}))


def test_production_accepts_complete_secret_set():
    settings = Settings(**_production_kwargs())
    assert settings.ENVIRONMENT == "production"
    assert len(settings.BACKUP_ENCRYPTION_KEY) >= 32


def test_development_generates_ephemeral_secrets(monkeypatch):
    for key in (
        "ADMIN_MASTER_KEY",
        "SECRET_KEY",
        "KEY_ENCRYPTION_KEY",
        "STORAGE_HMAC_KEY",
        "BACKUP_ENCRYPTION_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(ENVIRONMENT="development", _env_file=None)

    assert len(settings.ADMIN_MASTER_KEY) >= 32
    assert len(settings.SECRET_KEY) >= 32
    assert len(settings.KEY_ENCRYPTION_KEY) >= 32
    assert len(settings.STORAGE_HMAC_KEY) >= 32


def test_backup_adapters_refuse_to_run_without_a_key(monkeypatch):
    from tempfile import TemporaryDirectory

    monkeypatch.delenv("BACKUP_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("KEY_ENCRYPTION_KEY", raising=False)

    with TemporaryDirectory() as tmp:
        with pytest.raises(ValueError, match="BACKUP_ENCRYPTION_KEY"):
            CloudBackupAdapter(local_backup_dir=tmp)
        with pytest.raises(ValueError, match="BACKUP_ENCRYPTION_KEY"):
            CloudRestoreAdapter(local_backup_dir=tmp)


def test_bootstrap_secrets_writes_private_file_and_never_overwrites(tmp_path):
    script = REPO_ROOT / "scripts" / "bootstrap_secrets.py"
    data_dir = tmp_path / "data"

    first = subprocess.run(
        [sys.executable, str(script), "--data-dir", str(data_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    secrets_file = data_dir / "secrets.env"

    assert first.stdout.strip() == str(secrets_file)
    assert secrets_file.exists()
    assert stat.S_IMODE(secrets_file.stat().st_mode) == 0o600

    content = secrets_file.read_text()
    for key in (
        "ADMIN_MASTER_KEY",
        "SECRET_KEY",
        "KEY_ENCRYPTION_KEY",
        "STORAGE_HMAC_KEY",
        "BACKUP_ENCRYPTION_KEY",
        "ATTESTATION_AUTHORITY_SEED",
    ):
        assert re.search(rf"^{key}=\S+", content, re.MULTILINE), key
    # Printed output must not contain any generated value.
    for line in content.splitlines():
        if "=" in line and not line.startswith("#"):
            assert line.split("=", 1)[1] not in first.stdout

    second = subprocess.run(
        [sys.executable, str(script), "--data-dir", str(data_dir)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert secrets_file.read_text() == content
    assert second.stdout.strip() == str(secrets_file)


def test_reconcile_runtime_secrets_fills_only_missing_values(tmp_path):
    script = REPO_ROOT / "scripts" / "reconcile_runtime_secrets.py"
    env_file = tmp_path / ".env"
    env_file.write_text(
        "ADMIN_MASTER_KEY=existing-admin-key\n"
        "BACKUP_ENCRYPTION_KEY=\n"
        "UNRELATED=keep-me\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(script), str(env_file)],
        capture_output=True,
        text=True,
        check=True,
    )

    content = env_file.read_text(encoding="utf-8")
    assert "ADMIN_MASTER_KEY=existing-admin-key" in content
    assert "UNRELATED=keep-me" in content
    assert content.count("BACKUP_ENCRYPTION_KEY=") == 1
    for key in (
        "SECRET_KEY",
        "KEY_ENCRYPTION_KEY",
        "STORAGE_HMAC_KEY",
        "BACKUP_ENCRYPTION_KEY",
        "ATTESTATION_AUTHORITY_SEED",
    ):
        assert re.search(rf"^{key}=\S+", content, re.MULTILINE), key

    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    for line in content.splitlines():
        if "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            if key != "ADMIN_MASTER_KEY":
                assert value not in result.stdout, key


def test_compose_has_no_plaintext_secret_defaults():
    compose = (REPO_ROOT / "docker-compose.yml").read_text()

    for leaked in (
        "ret_live_master_admin_secret",
        "retriever-local-dev-secret-key",
        "dGVzdC1lbmNyeXB0aW9uLWtleS0zMi1ieXRlcy1sb25nIQ",
    ):
        assert leaked not in compose

    for key in (
        "ADMIN_MASTER_KEY",
        "SECRET_KEY",
        "KEY_ENCRYPTION_KEY",
        "STORAGE_HMAC_KEY",
        "BACKUP_ENCRYPTION_KEY",
        "ATTESTATION_AUTHORITY_SEED",
    ):
        assert re.search(rf"{key}: \$\{{{key}:\?", compose), key


def test_standard_mode_requires_real_secrets_even_in_development():
    """A production-like deployment must not rely on generated dev secrets."""
    with pytest.raises(ValueError, match="ADMIN_MASTER_KEY"):
        Settings(
            ENVIRONMENT="development",
            DEPLOYMENT_MODE="standard",
            ADMIN_MASTER_KEY="",
            SECRET_KEY="",
            KEY_ENCRYPTION_KEY="",
            STORAGE_HMAC_KEY="",
            BACKUP_ENCRYPTION_KEY="",
            _env_file=None,
        )
