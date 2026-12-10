"""Rate limiters with a Redis fast path and an in-process Lite fallback.

Both implementations enforce the same sliding-window contract. In Lite mode
(no Redis) the in-memory limiter is authoritative; if Redis is configured but
unhealthy, the Redis limiter degrades to the in-memory window instead of
silently failing open.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

from src.domain.abstractions.telemetry import RateLimiter, RateLimitResult

logger = logging.getLogger(__name__)


class InMemorySlidingWindowRateLimiter(RateLimiter):
    """Process-local sliding window for Lite mode and Redis outages.

    Uses a monotonic clock, bounds the number of tracked keys (evicting the
    least recently used), and periodically prunes expired entries so a
    long-running process does not leak memory.
    """

    def __init__(
        self,
        window_seconds: int = 60,
        max_requests: int = 100,
        max_keys: int = 10_000,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._window = float(window_seconds)
        self._max_requests = max_requests
        self._max_keys = max_keys
        self._clock = clock or time.monotonic
        self._events: dict[str, list[tuple[float, float]]] = {}
        self._last_cleanup = self._clock()

    def _prune(self, key: str, now: float) -> list[tuple[float, float]]:
        cutoff = now - self._window
        events = [event for event in self._events.get(key, []) if event[0] > cutoff]
        if events:
            self._events[key] = events
        else:
            self._events.pop(key, None)
        return events

    def _evict_if_needed(self) -> None:
        while len(self._events) > self._max_keys:
            oldest_key = min(
                self._events,
                key=lambda k: self._events[k][-1][0] if self._events[k] else 0.0,
            )
            self._events.pop(oldest_key, None)

    def _maybe_cleanup(self, now: float) -> None:
        if now - self._last_cleanup < self._window:
            return
        for key in list(self._events):
            self._prune(key, now)
        self._last_cleanup = now

    async def acquire(
        self,
        key: str,
        cost: float = 1.0,
        max_requests_override: int | None = None,
    ) -> RateLimitResult:
        now = self._clock()
        self._maybe_cleanup(now)
        limit = (
            max_requests_override
            if max_requests_override is not None
            else self._max_requests
        )
        events = self._prune(key, now)
        used = sum(event_cost for _, event_cost in events)
        allowed = used + cost <= limit

        if allowed:
            events.append((now, cost))
            self._events[key] = events
            used += cost
            self._evict_if_needed()

        oldest = events[0][0] if events else now
        reset_after = max(0, int(oldest + self._window - now)) if events else 0
        return RateLimitResult(
            allowed=allowed,
            limit=limit,
            remaining=max(0, int(limit - used)),
            reset_after=reset_after,
            engine="memory",
        )

_SLIDING_WINDOW_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local max_reqs = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])
local suffix = ARGV[5]
local cutoff = now - window

redis.call('ZREMRANGEBYSCORE', key, 0, cutoff)

local count = redis.call('ZCARD', key)

local allowed = 1
if count + cost > max_reqs then
    allowed = 0
else
    redis.call('ZADD', key, now, now .. ':' .. suffix)
    redis.call('EXPIRE', key, window + 1)
    count = count + cost
end

local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
local reset_after = 0
if #oldest > 0 then
    local oldest_time = tonumber(oldest[2])
    reset_after = math.max(0, math.ceil(oldest_time + window - now))
else
    reset_after = window
end

return {allowed, max_reqs, max_reqs - count, reset_after}
"""


def _parse_rate_limit_result(res: Any, max_requests: int) -> RateLimitResult:
    if res and len(res) == 4:
        return RateLimitResult(
            allowed=bool(res[0]),
            limit=int(res[1]),
            remaining=int(res[2]),
            reset_after=int(res[3]),
            engine="redis",
        )
    return RateLimitResult(
        allowed=True,
        limit=max_requests,
        remaining=max_requests,
        reset_after=0,
        engine="redis",
    )


class RedisSlidingWindowRateLimiter(RateLimiter):
    """Sliding-window rate limiter using Redis sorted sets.

    Each *key* (e.g. ``rate_limit:{tenant_id}:{scope}``) tracks request
    timestamps in a sorted set.  The window slides by removing entries
    older than *window_seconds*.

    Args:
        redis_client: An async Redis client instance.
        window_seconds: Duration of the sliding window (default 60).
        max_requests: Maximum number of requests allowed per window.
    """

    def __init__(
        self,
        redis_client: Any,
        window_seconds: int = 60,
        max_requests: int = 100,
        fallback: RateLimiter | None = None,
    ) -> None:
        self._redis = redis_client
        self._window = window_seconds
        self._max_requests = max_requests
        self._fallback = fallback or InMemorySlidingWindowRateLimiter(
            window_seconds=window_seconds,
            max_requests=max_requests,
        )

    async def acquire(
        self,
        key: str,
        cost: float = 1.0,
        max_requests_override: int | None = None,
    ) -> RateLimitResult:
        """Attempt to consume *cost* tokens for *key*.

        Uses a Lua script for atomic sliding-window check-and-add.
        """
        import uuid

        now = time.time()
        suffix = uuid.uuid4().hex
        effective_limit = (
            max_requests_override
            if max_requests_override is not None
            else self._max_requests
        )
        try:
            res = await self._redis.eval(
                _SLIDING_WINDOW_SCRIPT,
                1,
                key,
                now,
                self._window,
                effective_limit,
                cost,
                suffix,
            )
            return _parse_rate_limit_result(res, effective_limit)
        except Exception as err:
            logger.warning(
                "redis_rate_limiter_unavailable key=%s error=%s; "
                "enforcing via in-memory fallback",
                key,
                err,
            )
            result = await self._fallback.acquire(
                key, cost=cost, max_requests_override=effective_limit
            )
            result.engine = "memory"
            return result
