"""Simple sliding-window rate limiter (per client IP) with periodic stale-key pruning.

For multi-instance deployments, put the API behind an edge/gateway rate limiter or back this
with Redis.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


class SlidingWindowLimiter:
    def __init__(self, max_keys: int = 10_000) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._max_keys = max_keys
        self._last_prune = time.monotonic()

    def _prune(self, now: float, window: float) -> None:
        if now - self._last_prune < window and len(self._hits) < self._max_keys:
            return
        stale = [k for k, q in self._hits.items() if not q or now - q[-1] > window]
        for k in stale:
            del self._hits[k]
        self._last_prune = now

    def allow(self, key: str, limit: int, window: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            self._prune(now, window)
            hits = self._hits[key]
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = int(window - (now - hits[0])) + 1
                return False, retry_after
            hits.append(now)
            return True, 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, general_limit: int, auth_limit: int, auth_prefix: str, trust_proxy: bool = False):
        super().__init__(app)
        self.general_limit = general_limit
        self.auth_limit = auth_limit
        self.auth_prefix = auth_prefix
        self.trust_proxy = trust_proxy
        self.limiter = SlidingWindowLimiter()

    def _client_key(self, request: Request) -> str:
        if self.trust_proxy:
            fwd = request.headers.get("x-forwarded-for")
            if fwd:
                return fwd.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next):
        client = self._client_key(request)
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


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add baseline HTTP security headers to every API response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Cache-Control", "no-store")
        return response
