"""
Request logging and rate limiting middleware.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("agentforge.middleware")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log every request with timing information."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.monotonic()
        method = request.method
        path = request.url.path

        try:
            response = await call_next(request)
            elapsed = (time.monotonic() - start) * 1000

            logger.info(
                f"{method} {path} -> {response.status_code} ({elapsed:.1f}ms)"
            )
            response.headers["X-Response-Time"] = f"{elapsed:.1f}ms"
            return response

        except Exception as e:
            elapsed = (time.monotonic() - start) * 1000
            logger.error(f"{method} {path} -> ERROR ({elapsed:.1f}ms): {e}")
            raise


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory rate limiter per client IP."""

    def __init__(self, app, max_requests: int = 100, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, list[float]] = defaultdict(list)

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()

        # Clean old entries
        bucket = self._buckets[client_ip]
        cutoff = now - self.window_seconds
        self._buckets[client_ip] = [t for t in bucket if t > cutoff]

        if len(self._buckets[client_ip]) >= self.max_requests:
            return Response(
                content='{"detail": "Rate limit exceeded"}',
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": str(self.window_seconds)},
            )

        self._buckets[client_ip].append(now)
        return await call_next(request)
