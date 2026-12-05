"""Python SDK for the VeriBulk email verification API (https://veribulk.com)."""

__version__ = "0.1.0"

from .client import DEFAULT_BASE_URL, VeriBulk  # noqa: E402
from .errors import (  # noqa: E402
    APIError,
    AuthenticationError,
    ConnectionError,
    InsufficientCreditsError,
    NotFoundError,
    NotReadyError,
    RateLimitError,
    TimeoutError,
    ValidationError,
    VeriBulkError,
)
from .webhooks import (  # noqa: E402
    SignatureVerificationError,
    compute_signature,
    construct_event,
    verify_signature,
)

__all__ = [
    "DEFAULT_BASE_URL",
    "APIError",
    "AuthenticationError",
    "ConnectionError",
    "InsufficientCreditsError",
    "NotFoundError",
    "NotReadyError",
    "RateLimitError",
    "SignatureVerificationError",
    "TimeoutError",
    "ValidationError",
    "VeriBulk",
    "VeriBulkError",
    "__version__",
    "compute_signature",
    "construct_event",
    "verify_signature",
]
