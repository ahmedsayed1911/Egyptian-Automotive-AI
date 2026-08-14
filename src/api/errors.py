"""Stable application errors that never leak internal exceptions."""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = details or {}


def unknown_session(session_id: str) -> ApiError:
    return ApiError(
        404,
        "SESSION_NOT_FOUND",
        "The diagnostic session does not exist or has expired.",
        details={"session_id": session_id},
    )
