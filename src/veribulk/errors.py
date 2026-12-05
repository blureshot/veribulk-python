from __future__ import annotations

from typing import Any, Mapping, Optional


class VeriBulkError(Exception):
    """Base exception for the VeriBulk SDK."""


class ConnectionError(VeriBulkError):
    """The VeriBulk API could not be reached."""


class TimeoutError(VeriBulkError):
    """A bulk job did not finish within the requested time."""


class APIError(VeriBulkError):
    """The VeriBulk API returned an unsuccessful response."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        code: Optional[str] = None,
        response: Optional[Mapping[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.response = response

    def __str__(self) -> str:
        base = super().__str__()
        return f"{base} (HTTP {self.status_code}, code={self.code})" if self.code else base


class ValidationError(APIError):
    """HTTP 400: missing_email, invalid_json, missing_emails, invalid_file, invalid_filter."""


class AuthenticationError(APIError):
    """HTTP 401: missing_api_key or invalid_api_key."""


class InsufficientCreditsError(APIError):
    """HTTP 402: insufficient_credits."""


class NotFoundError(APIError):
    """HTTP 404: not_found."""


class NotReadyError(APIError):
    """HTTP 409: not_ready (bulk results are not available yet)."""


class RateLimitError(APIError):
    """HTTP 429: too many requests."""


STATUS_EXCEPTIONS = {
    400: ValidationError,
    401: AuthenticationError,
    402: InsufficientCreditsError,
    404: NotFoundError,
    409: NotReadyError,
    429: RateLimitError,
}
