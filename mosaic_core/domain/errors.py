"""Domain errors and exception hierarchy (framework-agnostic)."""

from typing import Any


class MosaicError(Exception):
    """Base domain error mapped cleanly to structured API errors."""

    code: str = "MOSAIC_ERROR"
    http_status: int = 400

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        http_status: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        self.details = details or {}


class ValidationError(MosaicError):
    code = "VALIDATION_ERROR"
    http_status = 400


class UnauthorizedError(MosaicError):
    code = "UNAUTHORIZED"
    http_status = 401


class ForbiddenError(MosaicError):
    code = "FORBIDDEN"
    http_status = 403


class NotFoundError(MosaicError):
    code = "NOT_FOUND"
    http_status = 404


class ConflictError(MosaicError):
    code = "CONFLICT"
    http_status = 409


class PayloadTooLargeError(MosaicError):
    code = "PAYLOAD_TOO_LARGE"
    http_status = 413


class UnsupportedMediaTypeError(MosaicError):
    code = "UNSUPPORTED_MEDIA_TYPE"
    http_status = 415


class QuotaExceededError(MosaicError):
    code = "QUOTA_EXCEEDED"
    http_status = 429


class BudgetExhaustedError(MosaicError):
    code = "BUDGET_EXHAUSTED"
    http_status = 422


class UnsupportedProblemError(MosaicError):
    code = "UNSUPPORTED_PROBLEM"
    http_status = 422


class SecurityViolationError(MosaicError):
    code = "SECURITY_VIOLATION"
    http_status = 400
