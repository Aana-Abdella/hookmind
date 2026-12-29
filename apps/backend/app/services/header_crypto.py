"""Symmetric encryption for secret HTTP step header values stored at rest.

Uses Fernet (AES-128-CBC + HMAC-SHA256) from the ``cryptography`` package.
The key is derived from HEADER_ENCRYPTION_KEY in Settings via PBKDF2-HMAC-SHA256
so that an arbitrary-length passphrase can be used in configuration without
exposing a raw 32-byte key.

Design
------
- encrypt_header_value(plaintext)  → "fernet:<base64url-token>"
- decrypt_header_value(stored)     → plaintext str (or raises ValueError)
- mask_header_value(stored)        → "***" for any secret value (plain or encrypted)
- is_encrypted(stored)             → True when the value begins with the token prefix

The "fernet:" prefix lets us distinguish encrypted values from plain ones
in existing workflow definitions, so old unencrypted configs keep working
(they are readable as-is; new writes are always encrypted).

Environment
-----------
HEADER_ENCRYPTION_KEY must be set to a non-empty string in non-test environments.
In test environments (ENV=test) a fixed test key is used automatically.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)

_FERNET_PREFIX = "fernet:"
_TEST_KEY_MATERIAL = b"test-header-encryption-key-00001"


def _derive_fernet_key(passphrase: str) -> bytes:
    """Derive a 32-byte key from *passphrase* using PBKDF2-HMAC-SHA256."""
    salt = b"hookmind-header-v1"  # fixed salt — per-value salts stored with ciphertext via Fernet
    key_bytes = hashlib.pbkdf2_hmac("sha256", passphrase.encode(), salt, iterations=100_000, dklen=32)
    return base64.urlsafe_b64encode(key_bytes)


def _get_fernet() -> Fernet:
    """Return a Fernet instance keyed from HEADER_ENCRYPTION_KEY.

    Falls back to a fixed test key when ENV=test so unit tests run without
    a real key configured.  Raises RuntimeError in all other environments
    when the key is absent.
    """
    env = os.environ.get("ENV", "development").lower()
    raw_key = os.environ.get("HEADER_ENCRYPTION_KEY", "").strip()

    if not raw_key:
        if env == "test":
            raw_key = _TEST_KEY_MATERIAL.decode()
        else:
            raise RuntimeError(
                "HEADER_ENCRYPTION_KEY is not set. "
                "Set it to a strong random value before starting the server."
            )

    return Fernet(_derive_fernet_key(raw_key))


def is_encrypted(value: str) -> bool:
    """Return True if *value* is a Fernet-encrypted header value."""
    return value.startswith(_FERNET_PREFIX)


def encrypt_header_value(plaintext: str) -> str:
    """Encrypt a header value and return a prefixed token string."""
    token = _get_fernet().encrypt(plaintext.encode()).decode()
    return f"{_FERNET_PREFIX}{token}"


def decrypt_header_value(stored: str) -> str:
    """Decrypt a stored header value.  Returns plaintext.

    Accepts both encrypted ("fernet:…") and plain-text values so that
    existing workflow configs that pre-date encryption keep working.

    Raises ValueError on a malformed or tampered token.
    """
    if not is_encrypted(stored):
        # Plain-text — legacy value, return as-is.
        return stored
    token = stored[len(_FERNET_PREFIX):]
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Header value decryption failed: invalid or tampered token") from exc


def mask_header_value(stored: str) -> str:
    """Return a masked representation safe for API responses and logs."""
    return "***"
