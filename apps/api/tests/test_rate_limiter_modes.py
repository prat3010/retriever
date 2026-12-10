"""DP-020: rate limits work in Lite mode and degrade safely without Redis."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.responses import Response

from src.adapters.telemetry.rate_limiter import InMemorySlidingWindowRateLimiter
from src.adapters.telemetry.rate_limiter_dep import rate_limit


class FakeClock:
    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.mark.asyncio
async def test_lite_mode_enforces_thirty_per_minute_ingest_limit():
    clock = FakeClock()
    limiter = InMemorySlidingWindowRateLimiter(
        window_seconds=60, max_requests=30, clock=clock
    )

    for _ in range(30):
        result = await limiter.acquire("rate_limit:tenant-a:ingest")
        assert result.allowed is True
        assert result.engine == "memory"

    rejected = await limiter.acquire("rate_limit:tenant-a:ingest")
    assert rejected.allowed is False
    assert rejected.remaining == 0
    assert rejected.reset_after > 0


@pytest.mark.asyncio
async def test_window_slides_after_expiry():
    clock = FakeClock()
    limiter = InMemorySlidingWindowRateLimiter(
        window_seconds=60, max_requests=2, clock=clock
    )

    assert (await limiter.acquire("k")).allowed is True
    assert (await limiter.acquire("k")).allowed is True
    assert (await limiter.acquire("k")).allowed is False

    clock.advance(61)
    assert (await limiter.acquire("k")).allowed is True


@pytest.mark.asyncio
async def test_cost_is_accounted_and_keys_are_bounded():
    clock = FakeClock()
    limiter = InMemorySlidingWindowRateLimiter(
        window_seconds=60, max_requests=10, max_keys=2, clock=clock
    )

    assert (await limiter.acquire("k1", cost=6)).allowed is True
    assert (await limiter.acquire("k1", cost=5)).allowed is False
    await limiter.acquire("k2")
    await limiter.acquire("k3")

    assert len(limiter._events) <= 2


@pytest.mark.asyncio
async def test_redis_failure_degrades_to_memory_and_enforces_limit():
    from src.adapters.telemetry.rate_limiter import RedisSlidingWindowRateLimiter

    redis = AsyncMock()
    redis.eval.side_effect = ConnectionError("redis down")
    limiter = RedisSlidingWindowRateLimiter(
        redis_client=redis, window_seconds=60, max_requests=2
    )

    first = await limiter.acquire("tenant:ingest")
    second = await limiter.acquire("tenant:ingest")
    third = await limiter.acquire("tenant:ingest")

    assert first.allowed is True
    assert second.allowed is True
    assert third.allowed is False
    assert third.engine == "memory"


@pytest.mark.asyncio
async def test_redis_success_reports_redis_backend():
    from src.adapters.telemetry.rate_limiter import RedisSlidingWindowRateLimiter

    redis = AsyncMock()
    redis.eval.return_value = [1, 10, 9, 60]
    limiter = RedisSlidingWindowRateLimiter(
        redis_client=redis, window_seconds=60, max_requests=10
    )

    result = await limiter.acquire("tenant:search")

    assert result.allowed is True
    assert result.engine == "redis"


@pytest.mark.asyncio
async def test_dependency_exposes_backend_header():
    limiter = InMemorySlidingWindowRateLimiter(window_seconds=60, max_requests=5)
    with patch(
        "src.adapters.telemetry.rate_limiter_dep.get_rate_limiter",
        return_value=limiter,
    ):
        dependency = rate_limit(scope="search")
        response = Response()
        await dependency(request=AsyncMock(), response=response, tenantId="tenant-a")

    assert response.headers["X-RateLimit-Backend"] == "memory"
    assert response.headers["X-RateLimit-Limit"] == "5"
    assert response.headers["X-RateLimit-Remaining"] == "4"
