"""Simple sliding-window rate limiter (per client IP). In-memory: suitable for a single API instance.

For multi-instance deployments, put the API behind a gateway with rate limiting or swap the
store for Redis (interface kept small on purpose).
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = int(window - (now - hits[0])) + 1
                return False, retry_after
            hits.append(now)
            return True, 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, general_limit: int, auth_limit: int, auth_prefix: str):
        super().__init__(app)
        self.general_limit = general_limit
        self.auth_limit = auth_limit
        self.auth_prefix = auth_prefix
        self.limiter = SlidingWindowLimiter()

    async def dispatch(self, request: Request, call_next):
        client = request.client.host if request.client else "unknown"
        path = request.url.path
        if path.startswith(self.auth_prefix) and request.method == "POST":
            ok, retry = self.limiter.allow(f"auth:{client}", self.auth_limit)
        else:
            ok, retry = self.limiter.allow(f"all:{client}", self.general_limit)
        if not ok:
            return JSONResponse(
                {"error": {"code": "rate_limited", "message": "Too many requests. Please retry later."}},
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
        return await call_next(request)
