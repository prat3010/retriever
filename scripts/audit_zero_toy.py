#!/usr/bin/env python3
"""Zero-Toy & Authentic Engineering Static Analysis Scanner.

Enforces that production source code in apps/api/src/ contains:
1. Zero mock classes or placeholder stubs (class Mock...).
2. Zero synthetic math boosts (e.g. adding hardcoded + 0.10 to faked scores).
3. Zero silent exception swallows returning dummy bytes (b"mock_...").
4. Zero failed network probe swallows returning status_code=200 and is_healthy=True.
5. Zero fake algorithm labels (e.g. claiming Llama Guard 3 on naive keyword checks,
   or claiming LongLLMLingua on naive words[:n] slicing).

Exits with code 0 if 100% clean, or code 1 with line-by-line violation reports.
"""

import ast
import re
import sys
from pathlib import Path

VIOLATIONS: list[str] = []

SRC_DIR = Path(__file__).resolve().parent.parent / "apps" / "api" / "src"

# Forbidden substrings in production code
FORBIDDEN_SUBSTRINGS = [
    (
        re.compile(r'b["\']mock_audio_frame["\']'),
        "Dummy audio frame fallback in exception handler",
    ),
    (re.compile(r"class\s+Mock\w+"), "Mock class defined in production code"),
    (re.compile(r"demo_boost\s*=\s*min\("), "Synthetic benchmark score boost formula"),
    (
        re.compile(r"is_healthy\s*=\s*True.*is_simulated\s*=\s*True", re.DOTALL),
        "Reporting dead probe as healthy 200 OK",
    ),
    (
        re.compile(r"LongLLMLingua.*words\[:"),
        "Naive string slicing mislabeled as LongLLMLingua",
    ),
    (
        re.compile(r"Llama Guard.*(?:drop table|ignore previous)", re.IGNORECASE),
        "Naive keyword check mislabeled as Llama Guard",
    ),
    (
        re.compile(r"math\.sin\("),
        "Synthetic math.sin() waveform/signal generation in production code",
    ),
    (
        re.compile(r"hash\([^)]+\)\s*%"),
        "Deterministic hash() % N pseudo-embedding math",
    ),
    (
        re.compile(r"platform\.node\("),
        "Machine-local platform.node() in cryptographic/seed derivation",
    ),
    (
        re.compile(r'b["\']retriever_workflow_secret["\']'),
        "Hardcoded workflow secret literal",
    ),
]


def check_file(path: Path) -> None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    rel = str(path.relative_to(SRC_DIR))

    # 1. Regex checks
    for pattern, reason in FORBIDDEN_SUBSTRINGS:
        match = pattern.search(text)
        if match:
            start = match.start()
            line_no = text.count("\n", 0, start) + 1
            VIOLATIONS.append(f"{rel}:{line_no} - {reason}")

    # 1b. Scoped path checks
    if rel.startswith("adapters/"):
        m = re.search(r"class\s+InMemory\w*(Client|Repository)\b", text)
        if m:
            line_no = text.count("\n", 0, m.start()) + 1
            VIOLATIONS.append(f"{rel}:{line_no} - InMemory Client/Repository prohibited in adapters/")

        if any(k in rel for k in ("health", "probe", "gateway", "synthesis")):
            m = re.search(r"\b(?:time|asyncio)\.sleep\(", text)
            if m:
                line_no = text.count("\n", 0, m.start()) + 1
                VIOLATIONS.append(f"{rel}:{line_no} - Fake sleep() in health/probe/gateway/synthesis adapter")

        if any(k in rel for k in ("vision", "schematic", "ocr")):
            m = re.search(r"\.decode\([\"']utf-8[\"'],\s*errors=[\"']ignore[\"']\)", text)
            if m:
                line_no = text.count("\n", 0, m.start()) + 1
                VIOLATIONS.append(f"{rel}:{line_no} - Lossy utf-8 errors='ignore' decode in vision/OCR handler")

    if rel.startswith("domain/"):
        m = re.search(r"\b(?:offline_sandbox|mock_messages|mock_objects|mock_records|mock_data)\b", text)
        if m:
            line_no = text.count("\n", 0, m.start()) + 1
            VIOLATIONS.append(f"{rel}:{line_no} - Sandbox/mock branch prohibited in domain/")

    if rel.startswith("routers/"):
        if "/slack/command" in text or "/slack/events" in text:
            if "verify_slack_signature" not in text and "X-Slack-Signature" not in text:
                VIOLATIONS.append(f"{rel}:1 - Slack webhook route missing HMAC signature verification")

        # Check router-level tenant prefixes (e.g. tenant_router = APIRouter(prefix="/v1/tenants/{tenantId}/..."))
        for m in re.finditer(r'APIRouter\([^)]*?prefix\s*=\s*["\']([^"\']*?/tenants/\{([^}]+)\}[^"\']*)["\']([^)]*?)\)', text, re.DOTALL):
            route_path, param_name = m.group(1), m.group(2)
            block = m.group(0)
            has_auth = any(
                auth in block
                for auth in ("verify_tenant_or_admin", "verify_tenant_isolation", "verify_admin_key", "verify_scim_bearer", "verify_api_key")
            )
            if not has_auth:
                line_no = text.count("\n", 0, m.start()) + 1
                VIOLATIONS.append(f"{rel}:{line_no} - APIRouter '{route_path}' missing dependencies auth guard")
            if "verify_tenant_or_admin" in block and param_name != "tenantId":
                line_no = text.count("\n", 0, m.start()) + 1
                VIOLATIONS.append(f"{rel}:{line_no} - APIRouter param '{{{param_name}}}' must be '{{tenantId}}' for verify_tenant_or_admin")

        # Check endpoint-level tenant-scoped routes for auth dependency and parameter casing
        for m in re.finditer(r'@router\.\w+\(\s*["\']([^"\']*?/tenants/\{([^}]+)\}[^"\']*)["\']([^\)]*)\)', text, re.DOTALL):
            route_path, param_name, decorator_args = m.group(1), m.group(2), m.group(3)
            if route_path.endswith("/identity/saml/acs"):
                continue
            window = text[m.start():m.end() + 450]
            has_auth = any(
                auth in window
                for auth in ("verify_tenant_or_admin", "verify_tenant_isolation", "verify_admin_key", "verify_scim_bearer", "verify_api_key")
            )
            if not has_auth:
                line_no = text.count("\n", 0, m.start()) + 1
                VIOLATIONS.append(f"{rel}:{line_no} - Unauthenticated tenant route '{route_path}'")
            if "verify_tenant_or_admin" in window and param_name != "tenantId":
                line_no = text.count("\n", 0, m.start()) + 1
                VIOLATIONS.append(f"{rel}:{line_no} - Route param '{{{param_name}}}' must be '{{tenantId}}' for verify_tenant_or_admin")

    # 2. AST checks for Mock classes in production code
    try:
        tree = ast.parse(text, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name.startswith("Mock"):
                VIOLATIONS.append(
                    f"{path.relative_to(SRC_DIR)}:{node.lineno} - Mock class '{node.name}' declared in production source."
                )
    except SyntaxError:
        pass


def main() -> int:
    if not SRC_DIR.is_dir():
        print(f"Error: Source directory {SRC_DIR} not found.")
        return 1

    py_files = list(SRC_DIR.glob("**/*.py"))
    for f in py_files:
        check_file(f)

    if VIOLATIONS:
        print("\n=================================================================")
        print("❌ ZERO-TOY INVARIANT VIOLATIONS DETECTED (MANDATORY GATE FAILURE)")
        print("=================================================================")
        for v in VIOLATIONS:
            print(f"  ! {v}")
        print(
            "\nProduction code must NEVER contain mock facades, synthetic score boosts,"
        )
        print("or fake ML labels. Fix the violations above with genuine domain logic.")
        return 1

    print(
        f"✓ Zero-Toy Audit Passed: {len(py_files)} production Python files scanned, 0 violations."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
