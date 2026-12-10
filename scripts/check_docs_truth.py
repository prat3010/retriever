#!/usr/bin/env python3
"""Fail CI when deployment docs regress to the old mandatory-topology claims."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
ARCHITECTURE = ROOT / "docs" / "architecture.md"
DEPLOYMENT = ROOT / "docs" / "infrastructure" / "DEPLOYMENT.md"
LEAN_MODE = ROOT / "docs" / "operations" / "LEAN_MODE.md"

REQUIRED_ARCHITECTURE = [
    "## Operating Modes",
    "| Mode | Processes | Required | Optional |",
    "There is **no RabbitMQ dependency**",
]

# Exact legacy claims. Correct mentions such as "No RabbitMQ dependency" or
# "Celery uses Redis as its broker" do not match these strings.
FORBIDDEN = [
    "Broker: RabbitMQ (ADR-004)",
    "RabbitMQ is mandatory",
    "RabbitMQ is a hard dependency",
    "RabbitMQ for async workers",
    "RabbitMQ / Event Bus Broker",
    "RabbitMQ re-queues task",
]

DOC_GLOBS = ["README.md", "docs/**/*.md"]


def main() -> int:
    errors: list[str] = []

    if not ARCHITECTURE.is_file():
        errors.append(f"missing {ARCHITECTURE.relative_to(ROOT)}")
    else:
        architecture = ARCHITECTURE.read_text(encoding="utf-8")
        for required in REQUIRED_ARCHITECTURE:
            if required not in architecture:
                errors.append(f"architecture.md is missing required text: {required!r}")

    if not LEAN_MODE.is_file():
        errors.append(f"missing {LEAN_MODE.relative_to(ROOT)}")
    if not DEPLOYMENT.is_file():
        errors.append(f"missing {DEPLOYMENT.relative_to(ROOT)}")
    elif "02:00 UTC" not in DEPLOYMENT.read_text(encoding="utf-8"):
        errors.append("DEPLOYMENT.md must document the 02:00 UTC backup schedule")

    for pattern in DOC_GLOBS:
        for path in ROOT.glob(pattern):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for claim in FORBIDDEN:
                if claim in text:
                    errors.append(
                        f"{path.relative_to(ROOT)} contains legacy mandatory-topology claim: {claim!r}"
                    )

    if errors:
        print("Docs truth check failed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("Docs truth check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
