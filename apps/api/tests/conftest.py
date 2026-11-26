import os
import sys
from urllib.parse import urlparse

_LOCAL_TEST_DB_URL = "postgresql+asyncpg://postgres:postgres@localhost:5432/retriever_test"

if os.environ.get("ALLOW_REMOTE_TEST_DB") != "1":
    os.environ["ENVIRONMENT"] = "testing"
    os.environ["DATABASE_URL"] = _LOCAL_TEST_DB_URL
    for _replica_var in (
        "REPLICA_US_EAST_DATABASE_URL",
        "REPLICA_EU_CENTRAL_DATABASE_URL",
        "REPLICA_AP_SOUTH_DATABASE_URL",
    ):
        os.environ.pop(_replica_var, None)

_repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

_processing_core = os.path.join(_repo_root, "packages", "processing-core", "src")
if _processing_core not in sys.path:
    sys.path.insert(0, _processing_core)

import pytest

from src.config import settings

if os.environ.get("ALLOW_REMOTE_TEST_DB") != "1":
    _parsed_host = (urlparse(settings.DATABASE_URL).hostname or "").lower()
    if _parsed_host not in ("localhost", "127.0.0.1", "::1", ""):
        raise RuntimeError(
            f"Refusing to run non-integration tests against non-localhost DB host '{_parsed_host}'. "
            "Set ALLOW_REMOTE_TEST_DB=1 to override."
        )

import src.adapters  # noqa: F401


@pytest.fixture(autouse=True)
def reset_rate_limit_state():
    try:
        from src.adapters.api.rate_limiter import TenantRateLimiterMiddleware
        from src.adapters.api.security import reset_revoked_tokens

        TenantRateLimiterMiddleware.reset_all()
        reset_revoked_tokens()
    except Exception:
        pass
    yield
    try:
        from src.adapters.api.rate_limiter import TenantRateLimiterMiddleware
        from src.adapters.api.security import reset_revoked_tokens

        TenantRateLimiterMiddleware.reset_all()
        reset_revoked_tokens()
    except Exception:
        pass


def pytest_sessionfinish(session, exitstatus):
    try:
        from src.adapters.telemetry.setup import _tracer

        if _tracer is not None:
            _tracer.shutdown()
    except Exception:
        pass
