"""In-process maintenance scheduler for Lite mode (DP-009).

Lite deployments have no Celery worker or beat process. This scheduler runs the
same maintenance jobs inside the API process, guarded by Postgres advisory locks
so multiple API instances never double-run a job.

Standard/Full deployments use Celery beat instead; ``in_process_scheduler_enabled``
keeps the two schedulers mutually exclusive.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from src.adapters.maintenance import jobs
from src.config import infra, settings

logger = logging.getLogger(__name__)

# Stable, arbitrary 64-bit keys. Never reuse a key for a different job.
RECONCILE_LOCK_KEY = 0x4450303031
RETENTION_LOCK_KEY = 0x4450303032
CACHE_CLEANUP_LOCK_KEY = 0x4450303033

Job = Callable[[], Awaitable[object]]


def in_process_scheduler_enabled() -> bool:
    """Lite mode only, unless disabled or running tests."""
    return (
        settings.MAINTENANCE_SCHEDULER_ENABLED
        and settings.ENVIRONMENT != "testing"
        and not infra.workers_enabled
    )


def parse_daily_cron(expression: str) -> tuple[int, int]:
    """Parse a five-field daily cron (``M H * * *``) into (hour, minute).

    The setting exists for operators; a full cron engine is unnecessary for the
    single daily retention job. Reject anything else loudly instead of silently
    running at an unexpected time.
    """
    fields = expression.split()
    if len(fields) != 5:
        raise ValueError("RETENTION_SCHEDULE_CRON must have five fields")
    minute, hour, day_of_month, month, day_of_week = fields
    if (day_of_month, month, day_of_week) != ("*", "*", "*"):
        raise ValueError("RETENTION_SCHEDULE_CRON must be a daily 'M H * * *'")
    try:
        minute_value = int(minute)
        hour_value = int(hour)
    except ValueError as exc:
        raise ValueError("RETENTION_SCHEDULE_CRON minute/hour must be integers") from exc
    if not 0 <= minute_value <= 59 or not 0 <= hour_value <= 23:
        raise ValueError("RETENTION_SCHEDULE_CRON is out of range")
    return hour_value, minute_value


def next_daily_run(now: datetime, hour: int, minute: int) -> datetime:
    candidate = now.astimezone(UTC).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if candidate <= now.astimezone(UTC):
        candidate += timedelta(days=1)
    return candidate


class MaintenanceScheduler:
    """Run reconcile/retention/cache jobs on a schedule in Lite mode."""

    def __init__(
        self,
        engine: AsyncEngine,
        *,
        reconcile_job: Job | None = None,
        retention_job: Job | None = None,
        cache_job: Job | None = None,
        retention_cron: str | None = None,
        reconcile_minutes: int | None = None,
        cache_minutes: int = 60,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.engine = engine
        self.clock = clock or (lambda: datetime.now(UTC))
        self.reconcile_minutes = max(
            1,
            reconcile_minutes
            if reconcile_minutes is not None
            else settings.INGEST_RECONCILE_AFTER_MINUTES,
        )
        self.cache_minutes = max(1, cache_minutes)
        self.retention_hour, self.retention_minute = parse_daily_cron(
            retention_cron or settings.RETENTION_SCHEDULE_CRON
        )

        self._reconcile_job = reconcile_job or (
            lambda: jobs.reconcile_stalled_documents(self.engine)
        )
        self._retention_job = retention_job or (
            lambda: jobs.run_retention_cleanup(self.engine)
        )
        self._cache_job = cache_job or (lambda: jobs.run_cache_cleanup(self.engine))

        now = self.clock()
        self._next_reconcile = now + timedelta(minutes=self.reconcile_minutes)
        self._next_cache = now + timedelta(minutes=self.cache_minutes)
        self._next_retention = next_daily_run(
            now, self.retention_hour, self.retention_minute
        )
        self._task: asyncio.Task | None = None
        self._stopping = asyncio.Event()

    async def start(self) -> None:
        if self._task is None:
            self._stopping.clear()
            self._task = asyncio.create_task(self._loop(), name="maintenance-scheduler")
            logger.info(
                "Maintenance scheduler started (reconcile=%s min, retention=%02d:%02d UTC, cache=%s min)",
                self.reconcile_minutes,
                self.retention_hour,
                self.retention_minute,
                self.cache_minutes,
            )

    async def stop(self) -> None:
        self._stopping.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None

    async def _loop(self) -> None:
        while not self._stopping.is_set():
            now = self.clock()
            next_run = min(
                self._next_reconcile, self._next_cache, self._next_retention
            )
            delay = max(1.0, min(60.0, (next_run - now).total_seconds()))
            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=delay)
            except TimeoutError:
                pass
            if self._stopping.is_set():
                return
            try:
                await self.run_due(self.clock())
            except Exception:
                logger.exception("Maintenance scheduler tick failed")

    async def run_due(self, now: datetime | None = None) -> dict[str, bool]:
        """Run every job whose next-run time has passed. Returns job -> ran."""
        reference = now or self.clock()
        results: dict[str, bool] = {}

        if reference >= self._next_reconcile:
            try:
                results["reconcile"] = await self._run_locked(
                    RECONCILE_LOCK_KEY, self._reconcile_job
                )
            finally:
                self._next_reconcile = reference + timedelta(
                    minutes=self.reconcile_minutes
                )

        if reference >= self._next_cache:
            try:
                results["cache_cleanup"] = await self._run_locked(
                    CACHE_CLEANUP_LOCK_KEY, self._cache_job
                )
            finally:
                self._next_cache = reference + timedelta(minutes=self.cache_minutes)

        if reference >= self._next_retention:
            try:
                results["retention"] = await self._run_locked(
                    RETENTION_LOCK_KEY, self._retention_job
                )
            finally:
                self._next_retention = next_daily_run(
                    reference + timedelta(minutes=1),
                    self.retention_hour,
                    self.retention_minute,
                )

        return results

    async def _run_locked(self, key: int, job: Job) -> bool:
        """Run ``job`` only if this process acquires the advisory lock.

        Session-level advisory locks survive the commit that ends the acquire
        transaction, so the job may use other connections while the lock is held.
        """
        async with self.engine.connect() as conn:
            acquired = (
                await conn.execute(
                    text("SELECT pg_try_advisory_lock(:key)"), {"key": key}
                )
            ).scalar()
            await conn.commit()
            if not acquired:
                logger.debug("Maintenance job %s skipped: lock held elsewhere", key)
                return False
            try:
                await job()
                return True
            finally:
                await conn.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": key}
                )
                await conn.commit()
