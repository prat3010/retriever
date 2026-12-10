"""Deployment-mode resolution: explicit modes win, auto follows physical RAM."""

from types import SimpleNamespace

import pytest

from src.config import InfraCapabilities


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in (
        "DEPLOYMENT_MODE",
        "REDIS_ENABLED",
        "BROKER_ENABLED",
        "WORKERS_ENABLED",
        "NEO4J_ENABLED",
    ):
        monkeypatch.delenv(key, raising=False)


def _host(monkeypatch, ram_gb: float, cpu_cores: int, swap_gb: float = 0.0):
    import psutil

    monkeypatch.setattr("src.config._read_cgroup_memory_limit_bytes", lambda: None)
    monkeypatch.setattr("src.config._read_cgroup_cpu_count", lambda: None)
    monkeypatch.setattr(
        psutil,
        "virtual_memory",
        lambda: SimpleNamespace(total=int(ram_gb * 1024**3)),
    )
    monkeypatch.setattr(
        psutil,
        "swap_memory",
        lambda: SimpleNamespace(total=int(swap_gb * 1024**3)),
    )
    monkeypatch.setattr("os.cpu_count", lambda: cpu_cores)


def test_explicit_lite_disables_optional_services_on_big_hosts(monkeypatch):
    _host(monkeypatch, ram_gb=64, cpu_cores=16)
    infra = InfraCapabilities("lite")

    assert infra.mode == "lite"
    assert infra.lean_mode is True
    assert infra.redis_enabled is False
    assert infra.broker_enabled is False
    assert infra.workers_enabled is False
    assert infra.neo4j_viable is False


def test_explicit_standard_enables_workers_even_on_small_hosts(monkeypatch):
    _host(monkeypatch, ram_gb=2, cpu_cores=1)
    infra = InfraCapabilities("standard")

    assert infra.mode == "standard"
    assert infra.redis_enabled is True
    assert infra.workers_enabled is True


def test_auto_picks_lite_below_worker_threshold(monkeypatch):
    _host(monkeypatch, ram_gb=2, cpu_cores=2)
    infra = InfraCapabilities("auto")

    assert infra.mode == "lite"
    assert infra.redis_enabled is False
    assert infra.workers_enabled is False
    assert any(">=4 GB" in reason for reason in infra.reasons)


def test_auto_ignores_swap_when_deciding(monkeypatch):
    _host(monkeypatch, ram_gb=2, cpu_cores=2, swap_gb=8)
    infra = InfraCapabilities("auto")

    assert infra.ram_gb == pytest.approx(2, abs=0.01)
    assert infra.effective_memory_gb > 9
    assert infra.mode == "lite"
    assert infra.workers_enabled is False


def test_auto_picks_standard_when_workers_are_viable(monkeypatch):
    _host(monkeypatch, ram_gb=6, cpu_cores=2)
    infra = InfraCapabilities("auto")

    assert infra.mode == "standard"
    assert infra.redis_enabled is True
    assert infra.broker_enabled is True
    assert infra.workers_enabled is True


def test_auto_picks_full_only_with_8gb_and_4_cores(monkeypatch):
    _host(monkeypatch, ram_gb=8, cpu_cores=2)
    assert InfraCapabilities("auto").mode == "standard"

    _host(monkeypatch, ram_gb=16, cpu_cores=8)
    full = InfraCapabilities("auto")
    assert full.mode == "full"
    assert full.neo4j_viable is True


def test_auto_honours_explicit_component_overrides(monkeypatch):
    _host(monkeypatch, ram_gb=2, cpu_cores=2)
    monkeypatch.setenv("REDIS_ENABLED", "true")
    monkeypatch.setenv("WORKERS_ENABLED", "true")

    infra = InfraCapabilities("auto")
    assert infra.redis_enabled is True
    assert infra.workers_enabled is True
    assert infra.mode == "standard"


def test_explicit_mode_ignores_component_overrides(monkeypatch):
    _host(monkeypatch, ram_gb=64, cpu_cores=16)
    monkeypatch.setenv("REDIS_ENABLED", "true")
    monkeypatch.setenv("WORKERS_ENABLED", "true")

    infra = InfraCapabilities("lite")
    assert infra.redis_enabled is False
    assert infra.workers_enabled is False


def test_unknown_mode_falls_back_to_auto(monkeypatch, caplog):
    _host(monkeypatch, ram_gb=2, cpu_cores=2)

    infra = InfraCapabilities("bogus")

    assert infra.mode == "lite"
    assert any("Unknown DEPLOYMENT_MODE" in r.message for r in caplog.records)


def test_legacy_viable_aliases_track_enabled_properties(monkeypatch):
    _host(monkeypatch, ram_gb=6, cpu_cores=2)
    infra = InfraCapabilities("auto")

    assert infra.redis_viable is infra.redis_enabled
    assert infra.broker_viable is infra.broker_enabled
    assert infra.workers_viable is infra.workers_enabled


def test_cgroup_v2_memory_limit_is_used(monkeypatch):
    from src.config import _read_cgroup_memory_limit_bytes

    def fake_read_text(self, encoding=None, errors=None):
        if str(self) == "/sys/fs/cgroup/memory.max":
            return "1073741824\n"
        raise FileNotFoundError

    monkeypatch.setattr("src.config.Path.read_text", fake_read_text)
    assert _read_cgroup_memory_limit_bytes() == 1024**3


def test_cgroup_v1_memory_limit_is_used(monkeypatch):
    from src.config import _read_cgroup_memory_limit_bytes

    def fake_read_text(self, encoding=None, errors=None):
        if str(self) == "/sys/fs/cgroup/memory/memory.limit_in_bytes":
            return "2147483648\n"
        raise FileNotFoundError

    monkeypatch.setattr("src.config.Path.read_text", fake_read_text)
    assert _read_cgroup_memory_limit_bytes() == 2 * 1024**3


def test_cgroup_cpu_quota_rounds_up(monkeypatch):
    from src.config import _read_cgroup_cpu_count

    def fake_read_text(self, encoding=None, errors=None):
        if str(self) == "/sys/fs/cgroup/cpu.max":
            return "150000 100000\n"
        raise FileNotFoundError

    monkeypatch.setattr("src.config.Path.read_text", fake_read_text)
    assert _read_cgroup_cpu_count() == 2


def test_cgroup_cpu_max_means_unlimited(monkeypatch):
    from src.config import _read_cgroup_cpu_count

    def fake_read_text(self, encoding=None, errors=None):
        if str(self) == "/sys/fs/cgroup/cpu.max":
            return "max 100000\n"
        raise FileNotFoundError

    monkeypatch.setattr("src.config.Path.read_text", fake_read_text)
    assert _read_cgroup_cpu_count() is None


def test_readiness_ignores_disabled_redis(monkeypatch):
    from unittest.mock import AsyncMock, MagicMock

    from fastapi.testclient import TestClient

    from src.main import app

    class _Infra:
        redis_enabled = False

    class _Connect:
        async def __aenter__(self):
            return AsyncMock()

        async def __aexit__(self, *args):
            return None

    class _Engine:
        def connect(self):
            return _Connect()

    monkeypatch.setattr("src.routers.health.infra", _Infra())
    monkeypatch.setattr("src.routers.health.engine", _Engine())
    monkeypatch.setattr("src.routers.health.local_storage", MagicMock())

    response = TestClient(app).get("/health/readiness")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
