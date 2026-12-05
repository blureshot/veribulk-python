"""Verify VeriBulk webhook signatures.

VeriBulk sends ``POST`` requests with the event ``bulk.completed`` when a bulk job finishes.
The raw body is signed with your webhook secret::

    X-VeriBulk-Event: bulk.completed
    X-VeriBulk-Signature: sha256=<hex HMAC-SHA256 of the raw body>
"""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any, Dict, Union

from .errors import VeriBulkError

SIGNATURE_HEADER = "X-VeriBulk-Signature"
EVENT_HEADER = "X-VeriBulk-Event"


class SignatureVerificationError(VeriBulkError):
    """The webhook signature is missing or does not match the payload."""


def compute_signature(payload: Union[bytes, str], secret: Union[bytes, str]) -> str:
    """Return the expected header value, ``sha256=<hex>``, for a raw payload."""
    body = payload.encode("utf-8") if isinstance(payload, str) else payload
    key = secret.encode("utf-8") if isinstance(secret, str) else secret
    return "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()


def verify_signature(payload: Union[bytes, str], signature: str, secret: Union[bytes, str]) -> bool:
    """Constant-time check of an ``X-VeriBulk-Signature`` header against the raw body."""
    if not signature or not secret:
        return False
    expected = compute_signature(payload, secret)
    provided = signature.strip()
    if not provided.startswith("sha256="):
        provided = "sha256=" + provided
    return hmac.compare_digest(expected, provided)


def construct_event(
    payload: Union[bytes, str], signature: str, secret: Union[bytes, str]
) -> Dict[str, Any]:
    """Verify the signature and return the parsed event dictionary.

    Raises :class:`SignatureVerificationError` when the signature does not match.
    """
    if not verify_signature(payload, signature, secret):
        raise SignatureVerificationError("Invalid VeriBulk webhook signature")
    body = payload.decode("utf-8") if isinstance(payload, bytes) else payload
    return json.loads(body)
