import time
from collections import defaultdict
from typing import ClassVar

from fastapi import status
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class TenantRateLimiterMiddleware:
    """
    Sliding window in-memory rate limiter per tenant_id / client IP.
    Implemented as pure ASGI middleware so StreamingResponse SSE streams pass
    through without BaseHTTPMiddleware buffering or stream-lifecycle stalls.
    """

    _instances: ClassVar[list["TenantRateLimiterMiddleware"]] = []

    def __init__(self, app: ASGIApp, default_limit: int = 120, window_seconds: int = 60):
        self.app = app
        self.default_limit = default_limit
        self.window_seconds = window_seconds
        # In-memory sliding log: key -> list of timestamps
        self._requests: dict[str, list[float]] = defaultdict(list)
        TenantRateLimiterMiddleware._instances.append(self)

    @classmethod
    def reset_all(cls) -> None:
        for inst in cls._instances:
            inst._requests.clear()

    def _get_key(self, scope: Scope) -> str:
        for header_name, header_val in scope.get("headers", []):
            if header_name.lower() == b"x-tenant-id" and header_val:
                return f"tenant:{header_val.decode('latin-1')}"

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"
        return f"ip:{client_ip}"

    def _is_rate_limited(self, key: str, limit: int) -> tuple[bool, int, int]:
        now = time.time()
        window_start = now - self.window_seconds
        timestamps = self._requests[key]

        # Prune timestamps outside window
        valid_timestamps = [t for t in timestamps if t > window_start]
        self._requests[key] = valid_timestamps

        count = len(valid_timestamps)
        remaining = max(0, limit - count)
        reset_in = (
            int(self.window_seconds - (now - valid_timestamps[0]))
            if valid_timestamps
            else self.window_seconds
        )

        if count >= limit:
            return True, remaining, max(1, reset_in)

        # Record this request
        self._requests[key].append(now)
        return False, remaining - 1, reset_in

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")

        # Skip health check & options preflight
        if (
            path.startswith("/health")
            or path.startswith("/v1/health")
            or path in ("/", "/health", "/v1/health", "/docs", "/openapi.json")
            or method == "OPTIONS"
        ):
            await self.app(scope, receive, send)
            return

        key = self._get_key(scope)
        is_limited, remaining, reset_in = self._is_rate_limited(key, self.default_limit)

        if is_limited:
            response = JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": "Tenant request rate limit exceeded. Please throttle requests.",
                    "retry_after_seconds": reset_in,
                },
                headers={
                    "Retry-After": str(reset_in),
                    "X-RateLimit-Limit": str(self.default_limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(reset_in),
                },
            )
            await response(scope, receive, send)
            return

        limit_bytes = str(self.default_limit).encode("latin-1")
        remaining_bytes = str(remaining).encode("latin-1")

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() not in (b"x-ratelimit-limit", b"x-ratelimit-remaining")
                ]
                headers.append((b"x-ratelimit-limit", limit_bytes))
                headers.append((b"x-ratelimit-remaining", remaining_bytes))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_wrapper)
