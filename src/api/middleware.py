"""Request IDs, bounded requests, rate limiting and content-free access logs."""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import ApiConfig
from .errors import ApiError

LOGGER = logging.getLogger("automotive.api")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class InMemoryRateLimiter:
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        threshold = now - self.window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= threshold:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True


def error_payload(error: ApiError, request_id: str) -> dict[str, object]:
    return {
        "error": {
            "code": error.code,
            "message": error.message,
            "retryable": error.retryable,
            "request_id": request_id,
            "details": error.details,
        }
    }


def install_boundary_middleware(app: FastAPI, config: ApiConfig) -> None:
    limiter = InMemoryRateLimiter(
        config.rate_limit_requests, config.rate_limit_window_seconds
    )
    app.state.rate_limiter = limiter

    @app.middleware("http")
    async def product_boundary(request: Request, call_next):  # type: ignore[no-untyped-def]
        supplied = request.headers.get("X-Request-ID", "")
        request_id = supplied if _REQUEST_ID.fullmatch(supplied) else uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                too_large = int(content_length) > config.max_request_body_bytes
            except ValueError:
                too_large = True
            if too_large:
                error = ApiError(
                    413,
                    "REQUEST_TOO_LARGE",
                    "The request body exceeds the configured size limit.",
                    details={"maximum_bytes": config.max_request_body_bytes},
                )
                return JSONResponse(
                    status_code=error.status_code,
                    content=error_payload(error, request_id),
                    headers={"X-Request-ID": request_id},
                )
        if (
            request.url.path.startswith("/api/v1")
            and request.method in {"POST", "PATCH", "DELETE"}
        ):
            client_key = request.client.host if request.client else "unknown"
            if not limiter.allow(client_key):
                error = ApiError(
                    429,
                    "RATE_LIMITED",
                    "Too many requests. Please retry shortly.",
                    retryable=True,
                    details={"window_seconds": config.rate_limit_window_seconds},
                )
                return JSONResponse(
                    status_code=error.status_code,
                    content=error_payload(error, request_id),
                    headers={"X-Request-ID": request_id},
                )
        response = await call_next(request)
        elapsed = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        LOGGER.info(
            "request_complete method=%s path=%s status=%s duration_ms=%.3f request_id=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed,
            request_id,
        )
        return response
