"""DP-009: retention cleanup, advisory locks, and Lite-mode scheduling."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.adapters.maintenance import jobs
from src.adapters.maintenance import scheduler as scheduler_module
from src.adapters.maintenance.scheduler import (
    MaintenanceScheduler,
    in_process_scheduler_enabled,
    next_daily_run,
    parse_daily_cron,
)


class _Result:
    def __init__(self, value=None, rows=None):
        self._value = value
        self._rows = rows or []

    def scalar(self):
        return self._value

    def fetchall(self):
        return self._rows

    @property
    def rowcount(self):
        return len(self._rows)


class _Connection:
    def __init__(self, acquired=True):
        self.acquired = acquired
        self.statements: list[str] = []

    async def execute(self, statement, params=None):
        self.statements.append(str(statement))
        return _Result(self.acquired)

    async def commit(self):
        return None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None


class _Engine:
    def __init__(self, acquired_values):
        self._acquired = list(acquired_values)
        self.connections: list[_Connection] = []

    def connect(self):
        conn = _Connection(self._acquired.pop(0))
        self.connections.append(conn)
        return conn


@pytest.mark.asyncio
async def test_advisory_lock_prevents_second_runner():
    engine = _Engine([True, False])
    runs: list[str] = []

    async def job():
        runs.append("ran")

    sched = MaintenanceScheduler(engine, clock=lambda: datetime.now(UTC))
    first = await sched._run_locked(123, job)
    second = await sched._run_locked(123, job)

    assert first is True
    assert second is False
    assert runs == ["ran"]


@pytest.mark.asyncio
async def test_retention_purges_only_expired_documents(monkeypatch):
    purged: list[tuple[str, str]] = []

    class _Purge:
        async def hard_purge_document(self, tenant_id, document_id):
            purged.append((tenant_id, document_id))
            return {
                "document_purged": 1,
                "chunks_purged": 2,
                "vectors_purged": 2,
                "cache_purged": 1,
                "graph_triples_purged": 3,
            }

    async def fake_ttls(engine):
        return [("tenant-1", 30)]

    async def fake_expired(engine, tenant_id, cutoff):
        # Only the old document is expired; the new one must be left alone.
        assert tenant_id == "tenant-1"
        assert cutoff < datetime.now(UTC)
        return ["old-document"]

    async def fake_chat(engine, tenant_id, cutoff):
        return 2, 1

    monkeypatch.setattr(jobs, "_retention_ttls", fake_ttls)
    monkeypatch.setattr(jobs, "_expired_document_ids", fake_expired)
    monkeypatch.setattr(jobs, "_purge_expired_chat_sessions", fake_chat)

    stats = await jobs.run_retention_cleanup(object(), purge_service=_Purge())

    assert purged == [("tenant-1", "old-document")]
    assert stats["documents_purged"] == 1
    assert stats["chunks_purged"] == 2
    assert stats["vectors_purged"] == 2
    assert stats["cache_purged"] == 1
    assert stats["graph_triples_purged"] == 3
    assert stats["chat_messages_purged"] == 2
    assert stats["chat_sessions_purged"] == 1


def test_parse_daily_cron_and_next_run():
    assert parse_daily_cron("0 2 * * *") == (2, 0)

    now = datetime(2026, 12, 9, 1, 30, tzinfo=UTC)
    assert next_daily_run(now, 2, 0) == datetime(2026, 12, 9, 2, 0, tzinfo=UTC)

    after = datetime(2026, 12, 9, 2, 1, tzinfo=UTC)
    assert next_daily_run(after, 2, 0) == datetime(2026, 12, 10, 2, 0, tzinfo=UTC)


def test_parse_daily_cron_rejects_unsupported_patterns():
    with pytest.raises(ValueError):
        parse_daily_cron("*/5 * * * *")
    with pytest.raises(ValueError):
        parse_daily_cron("0 2 1 * *")
    with pytest.raises(ValueError):
        parse_daily_cron("not-a-cron")


@pytest.mark.asyncio
async def test_run_due_runs_only_due_jobs_and_advances_schedule():
    engine = _Engine([True] * 10)
    calls: list[str] = []

    async def reconcile():
        calls.append("reconcile")

    async def retention():
        calls.append("retention")

    async def cache():
        calls.append("cache")

    start = datetime(2026, 12, 9, 0, 0, tzinfo=UTC)
    sched = MaintenanceScheduler(
        engine,
        reconcile_job=reconcile,
        retention_job=retention,
        cache_job=cache,
        clock=lambda: start,
        reconcile_minutes=15,
        cache_minutes=60,
    )

    # Before any deadline: no job runs.
    assert await sched.run_due(start) == {}

    # Reconcile is due after 15 minutes.
    result = await sched.run_due(start + timedelta(minutes=15))
    assert result == {"reconcile": True}
    assert calls == ["reconcile"]

    # Cache cleanup is due after 60 minutes; retention is still not due.
    result = await sched.run_due(start + timedelta(hours=1))
    assert result.get("cache_cleanup") is True
    assert result.get("retention") is None
    assert "retention" not in calls

    # Retention is due at 02:00 UTC.
    result = await sched.run_due(start + timedelta(hours=2))
    assert result.get("retention") is True
    assert "retention" in calls


def test_lite_mode_enables_in_process_scheduler(monkeypatch):
    monkeypatch.setattr(
        scheduler_module, "settings", SimpleNamespace(
            MAINTENANCE_SCHEDULER_ENABLED=True, ENVIRONMENT="production"
        )
    )
    monkeypatch.setattr(
        scheduler_module, "infra", SimpleNamespace(workers_enabled=False)
    )
    assert in_process_scheduler_enabled() is True

    monkeypatch.setattr(
        scheduler_module, "infra", SimpleNamespace(workers_enabled=True)
    )
    assert in_process_scheduler_enabled() is False


def test_testing_environment_does_not_start_scheduler(monkeypatch):
    monkeypatch.setattr(
        scheduler_module, "settings", SimpleNamespace(
            MAINTENANCE_SCHEDULER_ENABLED=True, ENVIRONMENT="testing"
        )
    )
    monkeypatch.setattr(
        scheduler_module, "infra", SimpleNamespace(workers_enabled=False)
    )
    assert in_process_scheduler_enabled() is False


@pytest.mark.asyncio
async def test_cache_cleanup_executes_delete(monkeypatch):
    engine = MagicMock()
    conn = AsyncMock()
    conn.execute.return_value = _Result(rows=[1, 2, 3])
    engine.begin.return_value.__aenter__.return_value = conn

    deleted = await jobs.run_cache_cleanup(engine)

    assert deleted == 3
    statement = str(conn.execute.await_args.args[0])
    assert "semantic_cache" in statement
    assert "expires_at" in statement


@pytest.mark.asyncio
async def test_run_due_advances_schedule_even_when_job_fails():
    engine = _Engine([True] * 4)

    async def failing_reconcile():
        raise RuntimeError("transient db error")

    start = datetime(2026, 12, 9, 0, 0, tzinfo=UTC)
    sched = MaintenanceScheduler(
        engine,
        reconcile_job=failing_reconcile,
        clock=lambda: start,
        reconcile_minutes=15,
    )

    with pytest.raises(RuntimeError, match="transient db error"):
        await sched.run_due(start + timedelta(minutes=15))

    assert sched._next_reconcile == start + timedelta(minutes=30)


@pytest.mark.asyncio
async def test_find_stalled_documents_passes_datetime_cutoff():
    engine = MagicMock()
    conn = AsyncMock()
    conn.execute.return_value = _Result(rows=[])
    engine.connect.return_value.__aenter__.return_value = conn

    rows = await jobs.find_stalled_documents(engine, stale_minutes=15)

    assert rows == []
    query_call = conn.execute.await_args_list[-1]
    assert "updated_at < :cutoff" in str(query_call.args[0])
    assert isinstance(query_call.args[1]["cutoff"], datetime)
