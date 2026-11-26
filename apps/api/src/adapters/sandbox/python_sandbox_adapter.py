"""Restricted Python REPL Sandbox Adapter.

Implements ReplSandboxProvider using AST validation and an ephemeral
resource-limited subprocess to safely execute data-processing Python scripts.
"""

import ast
import asyncio
import json
import logging
import math
import os
import resource
import signal
import sys
import time
from typing import Any

from src.domain.rlm.abstractions import ReplExecutionResult, ReplSandboxProvider

logger = logging.getLogger(__name__)

# Forbidden module names and built-in function identifiers
PROHIBITED_NAMES: set[str] = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "shutil",
    "importlib",
    "open",
    "eval",
    "exec",
    "compile",
    "__import__",
    "globals",
    "locals",
    "getattr",
    "setattr",
    "delattr",
    "input",
    "Formatter",
}

PROHIBITED_ATTRS: set[str] = {"format", "format_map"}

SAFE_MODULES: set[str] = {"math", "re", "json", "datetime"}

# Memory cap (512 MiB) for ephemeral sandbox child process
SANDBOX_MEMORY_LIMIT_BYTES: int = 512 * 1024 * 1024


class SecurityError(Exception):
    """Exception raised when Python code violates AST security constraints."""


class RestrictedASTValidator(ast.NodeVisitor):
    """AST visitor that raises SecurityError if prohibited nodes or names are encountered."""

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            base_mod = alias.name.split(".")[0]
            if base_mod not in SAFE_MODULES:
                raise SecurityError(
                    f"Import of module '{alias.name}' is prohibited inside the REPL sandbox."
                )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if not node.module or node.module.split(".")[0] not in SAFE_MODULES:
            raise SecurityError(
                f"Import from module '{node.module}' is prohibited inside the REPL sandbox."
            )

    def visit_Name(self, node: ast.Name) -> None:
        if node.id in PROHIBITED_NAMES:
            raise SecurityError(f"Use of prohibited identifier '{node.id}' is blocked.")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if node.attr.startswith("__") or node.attr in PROHIBITED_ATTRS:
            raise SecurityError(
                f"Access to prohibited attribute '{node.attr}' is blocked."
            )
        self.generic_visit(node)

    def visit_FormattedValue(self, node: ast.FormattedValue) -> None:
        self.visit(node.value)
        if node.format_spec is not None:
            self.visit(node.format_spec)


_SANDBOX_RUNNER_CODE = """
import datetime
import io
import json
import math
import re
import sys

SAFE_MODULES = {"math", "re", "json", "datetime"}

def _safe_import(name, *args, **kwargs):
    if name.split(".")[0] not in SAFE_MODULES:
        raise ImportError(f"Import of module '{name}' is prohibited in the sandbox.")
    return __import__(name, *args, **kwargs)

def _main():
    orig_stdout = sys.stdout
    raw = sys.stdin.read()
    payload = json.loads(raw)
    code = payload["code"]
    context = payload.get("context") or {}

    stdout_capture = io.StringIO()
    def _custom_print(*args, **kwargs):
        sep = kwargs.get("sep", " ")
        end = kwargs.get("end", "\\n")
        stdout_capture.write(sep.join(str(a) for a in args) + end)

    safe_builtins = {
        "len": len, "sum": sum, "range": range, "sorted": sorted,
        "min": min, "max": max, "filter": filter, "map": map,
        "list": list, "dict": dict, "set": set, "tuple": tuple,
        "str": str, "int": int, "float": float, "bool": bool,
        "round": round, "abs": abs, "zip": zip, "enumerate": enumerate,
        "any": any, "all": all,
        "print": _custom_print,
        "__import__": _safe_import,
    }
    safe_globals = {
        "__builtins__": safe_builtins,
        "math": math,
        "re": re,
        "json": json,
        "datetime": datetime,
    }
    local_vars = dict(context)
    try:
        sys.stdout = stdout_capture
        compiled = compile(code, "<sandbox>", "exec")
        exec(compiled, safe_globals, local_vars)
        res_val = local_vars.get("result", local_vars.get("output", None))
        out = {"output": stdout_capture.getvalue(), "return_value": res_val, "is_error": False}
    except Exception as exc:
        out = {
            "output": stdout_capture.getvalue(),
            "return_value": f"Execution Error: {exc!s}",
            "is_error": True,
        }
    finally:
        sys.stdout = orig_stdout

    orig_stdout.write(json.dumps(out, default=str))
    orig_stdout.flush()

_main()
"""


def _make_preexec_fn(cpu_seconds: int, memory_bytes: int):
    """Build a preexec_fn that applies CPU and address-space limits in the child."""

    def _apply_limits() -> None:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
        try:
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        except (ValueError, OSError):
            try:
                resource.setrlimit(resource.RLIMIT_DATA, (memory_bytes, memory_bytes))
            except (ValueError, OSError):
                # macOS Darwin kernels may reject lowering RLIMIT_AS/RLIMIT_DATA
                # below RLIM_INFINITY; Linux enforces RLIMIT_AS above.
                pass

    return _apply_limits


class RestrictedPythonSandboxAdapter(ReplSandboxProvider):
    """Safe tenant-isolated Python AST execution sandbox adapter."""

    def __init__(self, memory_limit_bytes: int = SANDBOX_MEMORY_LIMIT_BYTES) -> None:
        self._memory_limit_bytes = memory_limit_bytes

    async def execute_script(
        self,
        tenant_id: str,
        code: str,
        context_dict: dict[str, Any] | None = None,
        timeout_seconds: float = 15.0,
    ) -> ReplExecutionResult:
        """Execute Python code string in an isolated subprocess within AST and resource limits."""
        start_time = time.monotonic()
        if not code.strip():
            return ReplExecutionResult(
                output="", return_value=None, is_error=False, execution_time_ms=0.0
            )

        # 1. AST Safety Check
        try:
            parsed_ast = ast.parse(code, mode="exec")
            RestrictedASTValidator().visit(parsed_ast)
        except Exception as err:
            return ReplExecutionResult(
                output=f"Safety validation error: {err}",
                return_value=f"SecurityError: {err}",
                is_error=True,
                execution_time_ms=round((time.monotonic() - start_time) * 1000, 2),
            )

        # 2. Ephemeral Subprocess Execution
        payload_bytes = json.dumps(
            {"code": code, "context": context_dict or {}}, default=str
        ).encode("utf-8")
        cpu_limit = max(1, math.ceil(timeout_seconds))

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",
            "-c",
            _SANDBOX_RUNNER_CODE,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
            preexec_fn=_make_preexec_fn(cpu_limit, self._memory_limit_bytes),
        )

        try:
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(input=payload_bytes), timeout=timeout_seconds
            )
        except TimeoutError:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()
            elapsed_ms = (time.monotonic() - start_time) * 1000
            return ReplExecutionResult(
                output="",
                return_value=f"TimeoutError: Script execution exceeded {timeout_seconds}s limit.",
                is_error=True,
                execution_time_ms=round(elapsed_ms, 2),
            )

        elapsed_ms = (time.monotonic() - start_time) * 1000
        if proc.returncode != 0:
            err_detail = stderr_bytes.decode("utf-8", errors="replace").strip()
            return ReplExecutionResult(
                output=err_detail,
                return_value=f"Execution Error: Sandbox process exited with code {proc.returncode}.",
                is_error=True,
                execution_time_ms=round(elapsed_ms, 2),
            )

        try:
            result_data = json.loads(stdout_bytes.decode("utf-8"))
        except json.JSONDecodeError as exc:
            return ReplExecutionResult(
                output="",
                return_value=f"Execution Error: Invalid sandbox output ({exc}).",
                is_error=True,
                execution_time_ms=round(elapsed_ms, 2),
            )

        return ReplExecutionResult(
            output=str(result_data.get("output", "")).strip(),
            return_value=result_data.get("return_value"),
            is_error=bool(result_data.get("is_error", False)),
            execution_time_ms=round(elapsed_ms, 2),
        )
