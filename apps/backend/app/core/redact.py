"""Best-effort redaction for logs and error messages.

This is a defence-in-depth measure. The primary rule is to never log request
headers, bodies, or response bodies in the first place.
"""
from __future__ import annotations

import re

_FERNET_RE = re.compile(r"fernet:[A-Za-z0-9_-]+")
_SECRET_RE = re.compile(
    r"(?i)\b(authorization|api[_-]?key|token|secret|password|bearer)\b\s*[:=]\s*\S+"
)
_QUERY_RE = re.compile(r"([?&][^=\s&]+)=([^&\s]+)")


def redact_text(value: str | None, max_length: int = 1000) -> str | None:
    if value is None:
        return None
    text = str(value)
    text = _FERNET_RE.sub("fernet:***", text)
    text = _SECRET_RE.sub(lambda match: f"{match.group(1)}=***", text)
    text = _QUERY_RE.sub(r"\1=***", text)
    if len(text) > max_length:
        text = text[:max_length] + "..."
    return text