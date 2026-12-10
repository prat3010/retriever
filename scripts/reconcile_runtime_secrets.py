#!/usr/bin/env python3
"""Reconcile required runtime secrets in a shared production .env file.

This is the deploy-time companion to ``scripts/bootstrap_secrets.py``. It
never overwrites a non-empty value; it only fills missing or blank required
keys, so re-running it on every deploy is safe. Values are never printed.

Usage:
    python scripts/reconcile_runtime_secrets.py /opt/retriever/.env
"""

import argparse
import base64
import os
import secrets
import sys
from pathlib import Path

REQUIRED_KEYS = (
    "ADMIN_MASTER_KEY",
    "SECRET_KEY",
    "KEY_ENCRYPTION_KEY",
    "STORAGE_HMAC_KEY",
    "BACKUP_ENCRYPTION_KEY",
    "ATTESTATION_AUTHORITY_SEED",
)


def _generate(key: str) -> str:
    if key == "KEY_ENCRYPTION_KEY":
        return base64.urlsafe_b64encode(os.urandom(32)).decode()
    if key == "ADMIN_MASTER_KEY":
        return secrets.token_urlsafe(32)
    return secrets.token_urlsafe(48)


def reconcile(env_file: Path) -> list[str]:
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    present: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        present[key.strip()] = value.strip()

    generated: list[str] = []
    for key in REQUIRED_KEYS:
        if present.get(key):
            continue
        value = _generate(key)
        present[key] = value
        generated.append(key)

        replaced = False
        for index, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith(f"{key}="):
                lines[index] = f"{key}={value}"
                replaced = True
                break
        if not replaced:
            lines.append(f"{key}={value}")

    if generated:
        env_file.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
        finally:
            os.chmod(env_file, 0o600)

    return generated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("env_file", type=Path, help="Shared production .env path.")
    args = parser.parse_args()

    generated = reconcile(args.env_file)
    if generated:
        print("Generated missing runtime secrets: " + ", ".join(generated))
        if "ADMIN_MASTER_KEY" in generated:
            print(
                "WARNING: generated ADMIN_MASTER_KEY; update the website "
                "RETRIEVER_ADMIN_KEY to the same value."
            )
    else:
        print("Runtime secrets already present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
