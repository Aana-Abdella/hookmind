"""Inbound webhook authentication.

The webhook URL token is not treated as the only credential. Producers sign
the exact raw body with a per-workflow secret using HMAC-SHA256 over
``<timestamp>.<body>`` and send:

    X-Flowforge-Timestamp: <unix seconds>
    X-Flowforge-Signature: v1=<hex digest>

Signatures are checked with a constant-time comparison and a timestamp
tolerance window so captured requests cannot be replayed indefinitely.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

from fastapi import HTTPException, Request, status


class WebhookAuthError(Exception):
    pass


def compute_webhook_signature(secret: str, timestamp: str, raw_body: bytes) -> str:
    message = f"{timestamp}.".encode("utf-8") + raw_body
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def verify_webhook_signature(
    *,
    secret: str,
    timestamp: str | None,
    signature: str | None,
    raw_body: bytes,
    tolerance_seconds: int,
) -> None:
    if not timestamp or not signature:
        raise WebhookAuthError("missing signature headers")

    try:
        issued_at = int(timestamp)
    except (TypeError, ValueError) as exc:
        raise WebhookAuthError("invalid timestamp") from exc

    now = int(time.time())
    if abs(now - issued_at) > tolerance_seconds:
        raise WebhookAuthError("timestamp outside tolerance window")

    provided = signature[3:] if signature.startswith("v1=") else signature
    expected = compute_webhook_signature(secret, timestamp, raw_body)
    if not hmac.compare_digest(expected, provided.lower()):
        raise WebhookAuthError("invalid signature")


async def read_body_with_limit(request: Request, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Payload too large",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def decrypt_webhook_secret(encrypted: str | None) -> str | None:
    if not encrypted:
        return None
    from app.services.header_crypto import decrypt_header_value

    try:
        return decrypt_header_value(encrypted)
    except Exception:
        return None


def sign_event(secret: str, raw_body: bytes) -> dict[str, Any]:
    """Helper used by tests and local integration scripts."""
    timestamp = str(int(time.time()))
    return {
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": f"v1={compute_webhook_signature(secret, timestamp, raw_body)}",
    }