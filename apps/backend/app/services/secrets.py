"""Secret header handling for workflow definitions.

The workflow API is write-only for secret header values: new plain-text values
are encrypted before persistence and every read masks them. Already-encrypted
values are preserved. Non-secret headers are left readable.
"""
from __future__ import annotations

import re
from typing import Any

from app.services.header_crypto import encrypt_header_value, is_encrypted

_SECRET_HEADER_PATTERN = re.compile(
    r"(authorization|cookie|x-api-key|x-auth-token|secret|token|key|auth)",
    re.IGNORECASE,
)

MASKED = "***"


def is_secret_header(name: str) -> bool:
    return bool(_SECRET_HEADER_PATTERN.search(name))


def encrypt_secret_headers(definition: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of *definition* with plain-text secret headers encrypted."""
    if not isinstance(definition, dict):
        return definition
    steps = definition.get("steps")
    if not isinstance(steps, list):
        return definition

    encrypted_steps: list[Any] = []
    for step in steps:
        if not isinstance(step, dict) or step.get("type") != "http":
            encrypted_steps.append(step)
            continue
        config = step.get("config")
        if not isinstance(config, dict):
            encrypted_steps.append(step)
            continue
        headers = config.get("headers")
        if not isinstance(headers, dict):
            encrypted_steps.append(step)
            continue
        new_headers: dict[str, Any] = {}
        for name, value in headers.items():
            if (
                isinstance(value, str)
                and is_secret_header(name)
                and not is_encrypted(value)
            ):
                new_headers[name] = encrypt_header_value(value)
            else:
                new_headers[name] = value
        encrypted_steps.append({**step, "config": {**config, "headers": new_headers}})

    return {**definition, "steps": encrypted_steps}


def mask_workflow_definition(definition: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of *definition* safe to expose over the API."""
    if not isinstance(definition, dict):
        return definition
    steps = definition.get("steps")
    if not isinstance(steps, list):
        return definition

    masked_steps: list[Any] = []
    for step in steps:
        if not isinstance(step, dict) or step.get("type") != "http":
            masked_steps.append(step)
            continue
        config = step.get("config")
        if not isinstance(config, dict):
            masked_steps.append(step)
            continue
        headers = config.get("headers")
        if not isinstance(headers, dict):
            masked_steps.append(step)
            continue
        new_headers: dict[str, Any] = {}
        for name, value in headers.items():
            if is_secret_header(name) or (isinstance(value, str) and is_encrypted(value)):
                new_headers[name] = MASKED
            else:
                new_headers[name] = value
        masked_steps.append({**step, "config": {**config, "headers": new_headers}})

    return {**definition, "steps": masked_steps}