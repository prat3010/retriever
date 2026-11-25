#!/usr/bin/env python3
"""Retriever CLI (Developer Verification & Platform Diagnostics).

Provides AST Hexagonal boundary verification for domain modules and inspects
active Platform Batteries registered in the core domain service.

Usage:
  # Verify Python code against Hexagonal AST boundaries
  python3 scripts/retriever_cli.py verify apps/api/src/domain/

  # List active Platform Batteries from the core domain catalog
  python3 scripts/retriever_cli.py batteries
"""

import argparse
import ast
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
API_ROOT = REPO_ROOT / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

FORBIDDEN_DOMAIN_IMPORTS = {
    "adapters",
    "aiohttp",
    "asyncpg",
    "boto3",
    "celery",
    "fastapi",
    "fastembed",
    "grpc",
    "httpx",
    "networkx",
    "numpy",
    "onnxruntime",
    "openai",
    "pika",
    "qdrant_client",
    "redis",
    "requests",
    "routers",
    "sqlalchemy",
    "tiktoken",
    "torch",
}


def find_domain_import_violations(file_path: Path) -> list[str]:
    """Return any forbidden infrastructure/framework imports found via AST."""
    violations: list[str] = []
    source = file_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(file_path))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_pkg = alias.name.split(".")[0]
                if top_pkg in FORBIDDEN_DOMAIN_IMPORTS:
                    violations.append(
                        f"Line {node.lineno}: Forbidden import '{alias.name}' in domain layer"
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            for forbidden in FORBIDDEN_DOMAIN_IMPORTS:
                if forbidden in parts:
                    violations.append(
                        f"Line {node.lineno}: Forbidden import 'from {node.module}' in domain layer"
                    )
                    break

    return violations


def cmd_verify(args: argparse.Namespace) -> int:
    """Verify source code file or directory against Hexagonal AST boundaries."""
    target = Path(args.path).resolve()
    if not target.exists():
        print(f"Error: Path '{target}' does not exist.")
        return 1

    py_files = [target] if target.is_file() else sorted(target.rglob("*.py"))
    domain_files = [f for f in py_files if "domain" in f.parts]
    print(
        f"\n[AST Boundary Gate] Inspecting {len(domain_files)} domain file(s) in {target}..."
    )

    violations_found = 0
    for f in domain_files:
        violations = find_domain_import_violations(f)
        if violations:
            violations_found += len(violations)
            print(f"\nViolations in {f}:")
            for v in violations:
                print(f"  - {v}")

    if violations_found == 0:
        print(
            f"All {len(domain_files)} domain files strictly conform to Hexagonal boundaries."
        )
        return 0

    print(f"\nFailed with {violations_found} architectural boundary violation(s).")
    return 1


def cmd_batteries(args: argparse.Namespace) -> int:
    """List registered Platform Batteries from the core domain catalog."""
    from src.domain.batteries.battery_service import BatteryService

    catalog = BatteryService().get_platform_batteries()
    print(
        f"\nPlatform Batteries: {catalog.active_count}/{catalog.total_batteries} active"
    )
    for b in catalog.batteries:
        if args.category and b.category.value != args.category:
            continue
        print(
            f"  [{b.status.value.upper()}] {b.id} ({b.category.value}) -> {b.health_check_endpoint}"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Retriever Hexagonal Verification & Diagnostics CLI"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_verify = subparsers.add_parser("verify", help="Check AST Hexagonal boundaries")
    p_verify.add_argument("path", help="Path to Python file or directory")

    p_batteries = subparsers.add_parser(
        "batteries", help="List active Platform Batteries"
    )
    p_batteries.add_argument(
        "--category", default=None, help="Filter by battery category"
    )

    args = parser.parse_args()
    if args.command == "verify":
        return cmd_verify(args)
    if args.command == "batteries":
        return cmd_batteries(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
