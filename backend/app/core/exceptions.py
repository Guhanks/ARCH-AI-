"""Errors with a stable code and a message that is safe to show."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status = 400
    code = "BAD_REQUEST"

    def __init__(self, message: str, code: str | None = None, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.code
        self.details = details


class NotFound(AppError):
    status, code = 404, "NOT_FOUND"


class Forbidden(AppError):
    status, code = 403, "FORBIDDEN"


class Unauthorised(AppError):
    status, code = 401, "UNAUTHORISED"


class Conflict(AppError):
    """The request is valid but the project is not in a state that allows it."""

    status, code = 409, "CONFLICT"


class Blocked(AppError):
    """A gate stopped the work. ``details`` lists what is missing."""

    status, code = 422, "BLOCKED"


class TooMany(AppError):
    status, code = 429, "TOO_MANY_REQUESTS"
