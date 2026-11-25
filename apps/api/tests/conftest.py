import os
import sys

_repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

_processing_core = os.path.join(_repo_root, "packages", "processing-core", "src")
if _processing_core not in sys.path:
    sys.path.insert(0, _processing_core)

import pytest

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
