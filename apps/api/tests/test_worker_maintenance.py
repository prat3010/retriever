"""DP-009: worker maintenance delegates to the shared retention/cache jobs."""

import inspect
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from workers.src.celery_app import celery_app
from workers.src.tasks import cleanup_expired_cache, cleanup_expired_data


def test_cleanup_expired_data_has_no_config_data_column() -> None:
    source = inspect.getsource(cleanup_expired_data)
    assert "config_data" not in source
    assert "run_retention_cleanup" in source


def test_beat_schedule_covers_lite_maintenance_jobs() -> None:
    schedule = celery_app.conf.beat_schedule
    assert "reconcile-stalled-documents" in schedule
    assert schedule["retention-cleanup"]["task"] == "workers.src.tasks.cleanup_expired_data"
    assert schedule["semantic-cache-cleanup"]["task"] == (
        "workers.src.tasks.cleanup_expired_cache"
    )
    # Retention is daily at 02:00 UTC.
    assert schedule["retention-cleanup"]["schedule"].hour == {2}
    assert schedule["retention-cleanup"]["schedule"].minute == {0}


@pytest.mark.parametrize(
    ("task", "target"),
    [
        (cleanup_expired_data, "src.adapters.maintenance.jobs.run_retention_cleanup"),
        (cleanup_expired_cache, "src.adapters.maintenance.jobs.run_cache_cleanup"),
    ],
)
def test_worker_tasks_delegate_to_shared_jobs(task, target) -> None:
    engine = MagicMock()
    engine.dispose = AsyncMock()

    with (
        patch("workers.src.tasks.get_engine", return_value=engine),
        patch(target, new_callable=AsyncMock) as job,
    ):
        task.run()

    job.assert_awaited_once()
    engine.dispose.assert_awaited_once()
