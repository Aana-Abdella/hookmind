"""HTTP workflow step executor.

Fixes applied vs Phase 1:
1. Streaming body read — iter_bytes with a hard decompressed-byte limit;
   the full body is never buffered in memory before truncation.
2. Deadline-aware timeout — remaining budget split into connect (25%) and
   read (75%) phases, both capped at config.timeout_seconds, so a slow
   server cannot consume 4× the per-request timeout across phases.
3. Header encryption — secret request headers are stored encrypted at rest
   via header_crypto.  Plain-text legacy values still work (decrypt_header_value
   is transparent to unencrypted values).  Encrypted values are always masked
   in API responses.
4. SSRF, redirect, retry, substitution, and logging as per Phase 1 spec.
"""
from __future__ import annotations

import ipaddress
import logging
import re
import socket
import time
import urllib.parse
from typing import Any

import httpx
from pydantic import BaseModel, Field, field_validator, model_validator

from app.services.header_crypto import decrypt_header_value, is_encrypted, mask_header_value

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_IDEMPOTENT_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "DELETE", "OPTIONS", "PUT"})

STEP_FAIL_STATUS_CODES: frozenset[int] = frozenset(range(400, 600))

_SECRET_HEADER_PATTERN = re.compile(
    r"(authorization|cookie|x-api-key|x-auth-token|secret|token|key|auth)",
    re.IGNORECASE,
)

MAX_RESPONSE_BYTES: int = 1 * 1024 * 1024  # 1 MB

MAX_REDIRECTS: int = 3

_RETRY_BACKOFF: tuple[float, ...] = (1.0, 2.0)
_MAX_RETRIES: int = len(_RETRY_BACKOFF)

_SUBST_KEY_RE = re.compile(r"\{([a-zA-Z0-9_-]+\.[a-zA-Z0-9_]+)\}")

# Fraction of per-request timeout allocated to the connect phase.
_CONNECT_FRACTION = 0.25


# ---------------------------------------------------------------------------
# SSRF guard
# ---------------------------------------------------------------------------

class SsrfError(ValueError):
    """Raised when a URL or resolved address fails the SSRF safety check."""


def _assert_globally_routable(addr_str: str) -> None:
    try:
        ip = ipaddress.ip_address(addr_str)
    except ValueError:
        raise SsrfError(f"Cannot parse address: {addr_str!r}")

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped

    if ip.is_multicast:
        raise SsrfError(f"Address {ip} is multicast")
    if not ip.is_global:
        raise SsrfError(
            f"Address {ip} is not globally routable "
            f"(loopback={ip.is_loopback}, private={ip.is_private}, "
            f"link_local={ip.is_link_local}, reserved={ip.is_reserved})"
        )


def _resolve_and_validate(hostname: str) -> str:
    try:
        results = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SsrfError(f"DNS resolution failed for {hostname!r}: {exc}") from exc

    if not results:
        raise SsrfError(f"No addresses resolved for {hostname!r}")

    first_valid: str | None = None
    for _family, _type, _proto, _canonname, sockaddr in results:
        addr_str = sockaddr[0]
        _assert_globally_routable(addr_str)
        if first_valid is None:
            first_valid = addr_str

    return first_valid  # type: ignore[return-value]


def _validate_url_ssrf(url: str) -> tuple[str, str, str]:
    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise SsrfError(f"Scheme {scheme!r} is not allowed; only http and https are permitted")

    host = parsed.hostname
    if not host:
        raise SsrfError("URL has no host")

    try:
        ipaddress.ip_address(host)
        _assert_globally_routable(host)
        resolved_ip = host
    except ValueError:
        resolved_ip = _resolve_and_validate(host)

    return scheme, host, resolved_ip


# ---------------------------------------------------------------------------
# Header utilities
# ---------------------------------------------------------------------------

def _is_secret_header(name: str) -> bool:
    return bool(_SECRET_HEADER_PATTERN.search(name))


def _redact_headers(headers: dict[str, str]) -> dict[str, str]:
    return {
        k: "[REDACTED]" if _is_secret_header(k) else v
        for k, v in headers.items()
    }


def _validate_headers(headers: dict[str, str]) -> None:
    for name, value in headers.items():
        if "\n" in name or "\r" in name:
            raise ValueError(f"Header name contains newline: {name!r}")
        if "\n" in value or "\r" in value:
            raise ValueError(f"Header value for {name!r} contains newline")


def _decrypt_request_headers(headers: dict[str, str]) -> dict[str, str]:
    """Decrypt any Fernet-encrypted header values before sending.

    Plain-text values pass through unchanged (legacy compatibility).
    """
    result: dict[str, str] = {}
    for name, value in headers.items():
        result[name] = decrypt_header_value(value)
    return result


# ---------------------------------------------------------------------------
# Step config schema
# ---------------------------------------------------------------------------

class HttpStepConfig(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    method: str = Field(default="GET")
    # Header values may be plain-text or Fernet-encrypted ("fernet:…").
    # Encrypted values are decrypted immediately before the request is sent
    # and never logged or stored in outputs.
    headers: dict[str, str] = Field(default_factory=dict)
    body: str | None = None
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    retry_on_5xx: bool = True

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, v: str) -> str:
        parsed = urllib.parse.urlparse(v)
        if parsed.scheme.lower() not in ("http", "https"):
            raise ValueError(f"URL scheme {parsed.scheme!r} is not allowed; only http and https are permitted")
        if not parsed.hostname:
            raise ValueError("URL has no host")
        return v

    @field_validator("method")
    @classmethod
    def validate_method(cls, v: str) -> str:
        allowed = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
        upper = v.upper()
        if upper not in allowed:
            raise ValueError(f"Method {v!r} is not allowed")
        return upper

    @field_validator("headers")
    @classmethod
    def validate_header_count(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 20:
            raise ValueError("Maximum 20 headers allowed")
        for name, value in v.items():
            if len(name) > 256:
                raise ValueError(f"Header name {name!r} exceeds 256-char limit")
            # For encrypted values we validate the ciphertext length, not plaintext.
            if len(value) > 4096:
                raise ValueError(f"Header {name!r} value exceeds length limit")
            if "\n" in name or "\r" in name or "\n" in value or "\r" in value:
                raise ValueError(f"Header {name!r} contains newline")
        return v

    @field_validator("body")
    @classmethod
    def validate_body_size(cls, v: str | None) -> str | None:
        if v is not None and len(v.encode()) > 65536:
            raise ValueError("Request body exceeds 64 KB limit")
        return v

    @model_validator(mode="after")
    def body_only_for_mutating_methods(self) -> "HttpStepConfig":
        if self.body is not None and self.method in ("GET", "DELETE", "HEAD", "OPTIONS"):
            raise ValueError(f"body is not allowed for {self.method} requests")
        return self

    def masked_headers(self) -> dict[str, str]:
        """Return headers safe for API responses — encrypted/secret values masked."""
        return {
            k: mask_header_value(v) if (is_encrypted(v) or _is_secret_header(k)) else v
            for k, v in self.headers.items()
        }


# ---------------------------------------------------------------------------
# Output substitution
# ---------------------------------------------------------------------------

def _substitute(template: str, outputs: dict[str, dict[str, Any]], *, in_url: bool) -> str:
    def _replace(m: re.Match) -> str:
        ref = m.group(1)
        step_id, field = ref.split(".", 1)
        step_out = outputs.get(step_id, {})
        if field not in step_out:
            return m.group(0)
        value = str(step_out[field])
        if in_url:
            return urllib.parse.quote(value, safe="")
        return value

    return _SUBST_KEY_RE.sub(_replace, template)


def _apply_substitutions(
    config: HttpStepConfig,
    outputs: dict[str, dict[str, Any]],
    original_scheme: str,
    original_host: str,
) -> HttpStepConfig:
    new_url = _substitute(config.url, outputs, in_url=True)
    new_headers = {
        k: _substitute(v, outputs, in_url=False)
        for k, v in config.headers.items()
    }
    new_body = (
        _substitute(config.body, outputs, in_url=False)
        if config.body is not None
        else None
    )

    parsed = urllib.parse.urlparse(new_url)
    if parsed.scheme.lower() != original_scheme:
        raise ValueError(
            f"Substitution changed URL scheme from {original_scheme!r} to {parsed.scheme!r}"
        )
    new_host = parsed.hostname or ""
    if new_host.lower() != original_host.lower():
        raise ValueError(
            f"Substitution changed URL host from {original_host!r} to {new_host!r}"
        )

    _validate_headers(new_headers)

    return config.model_copy(update={"url": new_url, "headers": new_headers, "body": new_body})


# ---------------------------------------------------------------------------
# Pinned transport
# ---------------------------------------------------------------------------

class _PinnedTransport(httpx.HTTPTransport):
    """Connect to a pre-validated IP while preserving Host header and TLS SNI."""

    def __init__(self, *, resolved_ip: str, original_host: str, **kwargs: Any) -> None:
        super().__init__(verify=True, **kwargs)
        self._resolved_ip = resolved_ip
        self._original_host = original_host

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        pinned_url = url.copy_with(host=self._resolved_ip)
        headers = dict(request.headers)
        headers["host"] = self._original_host
        new_request = httpx.Request(
            method=request.method,
            url=pinned_url,
            headers=headers,
            stream=request.stream,
            extensions={"sni_hostname": self._original_host},
        )
        return super().handle_request(new_request)


# ---------------------------------------------------------------------------
# Core executor
# ---------------------------------------------------------------------------

class HttpStepResult(BaseModel):
    status_code: int
    headers: dict[str, str]
    body: str
    truncated: bool = False
    failed: bool = False
    error: str | None = None


def _safe_log_url(url: str) -> str:
    """Return only scheme://host[:port] — no userinfo, path, query, or fragment."""
    p = urllib.parse.urlparse(url)
    host = p.hostname or ""
    port_part = f":{p.port}" if p.port else ""
    return f"{p.scheme}://{host}{port_part}"


def _make_timeout(*, timeout_seconds: int, remaining: float) -> httpx.Timeout:
    """Build a deadline-aware httpx.Timeout.

    The remaining budget is split: 25% connect, 75% read, both capped at
    config.timeout_seconds.  This prevents a slow server from consuming
    4× the per-request timeout across all phases.
    """
    budget = min(float(timeout_seconds), remaining)
    connect_t = max(1.0, budget * _CONNECT_FRACTION)
    read_t = max(1.0, budget * (1.0 - _CONNECT_FRACTION))
    return httpx.Timeout(timeout=budget, connect=connect_t, read=read_t)


def _stream_response_body(response: httpx.Response) -> tuple[str, bool]:
    """Read the response body by streaming chunks up to MAX_RESPONSE_BYTES.

    Applies the size limit after decompression (httpx decompresses
    transparently via Accept-Encoding negotiation).  The full body is
    never buffered — reading stops as soon as the limit is exceeded.
    """
    chunks: list[bytes] = []
    total = 0
    truncated = False

    for chunk in response.iter_bytes(chunk_size=65536):
        remaining_capacity = MAX_RESPONSE_BYTES - total
        if len(chunk) > remaining_capacity:
            chunks.append(chunk[:remaining_capacity])
            total += remaining_capacity
            truncated = True
            break
        chunks.append(chunk)
        total += len(chunk)

    raw = b"".join(chunks)
    try:
        body = raw.decode("utf-8", errors="replace")
    except Exception:
        body = repr(raw[:200])
    return body, truncated


def _strip_sensitive_response_headers(headers: httpx.Headers) -> dict[str, str]:
    result: dict[str, str] = {}
    for name, value in headers.items():
        lower = name.lower()
        if lower == "set-cookie":
            continue
        result[name] = "[REDACTED]" if _is_secret_header(name) else value
    return result


def _execute_single_request(
    *,
    config: HttpStepConfig,
    resolved_ip: str,
    deadline: float,
) -> httpx.Response:
    """Make one HTTP request with a streaming body read and deadline-split timeout."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise httpx.TimeoutException("Overall deadline exceeded before request")

    parsed = urllib.parse.urlparse(config.url)
    original_host = parsed.hostname or ""

    timeout = _make_timeout(timeout_seconds=config.timeout_seconds, remaining=remaining)

    transport = _PinnedTransport(
        resolved_ip=resolved_ip,
        original_host=original_host,
    )

    # Decrypt secret headers immediately before sending — never log plaintext.
    wire_headers = _decrypt_request_headers(config.headers)

    with httpx.Client(
        transport=transport,
        follow_redirects=False,
        trust_env=False,
        verify=True,
        timeout=timeout,
    ) as client:
        # Use stream() so the body is read incrementally via _stream_response_body.
        with client.stream(
            method=config.method,
            url=config.url,
            headers=wire_headers,
            content=config.body.encode() if config.body else None,
        ) as response:
            body, truncated = _stream_response_body(response)
            # Snapshot headers before the context manager closes.
            out_headers = _strip_sensitive_response_headers(response.headers)
            status_code = response.status_code

    return _StreamedResponse(
        status_code=status_code,
        out_headers=out_headers,
        body=body,
        truncated=truncated,
        raw_headers=response.headers,
    )


class _StreamedResponse:
    """Lightweight result holder from _execute_single_request."""

    def __init__(
        self,
        *,
        status_code: int,
        out_headers: dict[str, str],
        body: str,
        truncated: bool,
        raw_headers: httpx.Headers,
    ) -> None:
        self.status_code = status_code
        self.out_headers = out_headers
        self.body = body
        self.truncated = truncated
        self.raw_headers = raw_headers

    def get_location(self) -> str:
        return self.raw_headers.get("location", "")


def _make_streamed_response(
    status_code: int,
    *,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
) -> "_StreamedResponse":
    """Convenience constructor for tests and mocks."""
    h = httpx.Headers(headers or {})
    out_headers = _strip_sensitive_response_headers(h)
    body_str, truncated = _stream_bytes(body)
    return _StreamedResponse(
        status_code=status_code,
        out_headers=out_headers,
        body=body_str,
        truncated=truncated,
        raw_headers=h,
    )


def _stream_bytes(raw: bytes) -> tuple[str, bool]:
    """Truncate *raw* to MAX_RESPONSE_BYTES without streaming (for mocks/tests)."""
    truncated = False
    if len(raw) > MAX_RESPONSE_BYTES:
        raw = raw[:MAX_RESPONSE_BYTES]
        truncated = True
    return raw.decode("utf-8", errors="replace"), truncated


class HttpPreparationError(ValueError):
    """Raised when an HTTP step cannot be prepared without sending a request."""


def _prepare_http_request(
    config: HttpStepConfig,
    outputs: dict[str, dict[str, Any]],
) -> tuple[HttpStepConfig, str, str, str]:
    """Validate/substitute an HTTP step without touching the network.

    Returns the effective config, the resolved IP, the original host and the
    original scheme. Raises HttpPreparationError when no request may be sent
    (SSRF block or unresolved/invalid substitution).
    """
    try:
        original_scheme, original_host, resolved_ip = _validate_url_ssrf(config.url)
    except SsrfError as exc:
        raise HttpPreparationError(str(exc)) from exc

    try:
        config = _apply_substitutions(config, outputs, original_scheme, original_host)
    except ValueError as exc:
        raise HttpPreparationError(f"Substitution error: {exc}") from exc

    try:
        _, _, resolved_ip = _validate_url_ssrf(config.url)
    except SsrfError as exc:
        raise HttpPreparationError(str(exc)) from exc

    return config, resolved_ip, original_host, original_scheme


def execute_http_step(
    config: HttpStepConfig,
    outputs: dict[str, dict[str, Any]],
    *,
    overall_deadline: float,
) -> HttpStepResult:
    """Execute one HTTP step, respecting the overall deadline."""
    try:
        prepared, resolved_ip, original_host, original_scheme = _prepare_http_request(config, outputs)
    except HttpPreparationError as exc:
        logger.warning("HTTP step preparation failed: %s", exc)
        return HttpStepResult(
            status_code=0, headers={}, body="", failed=True, error=str(exc)
        )
    return _execute_http_step_prepared(
        prepared, resolved_ip, original_host, original_scheme, overall_deadline
    )


def _execute_http_step_prepared(
    config: HttpStepConfig,
    resolved_ip: str,
    original_host: str,
    original_scheme: str,
    overall_deadline: float,
) -> HttpStepResult:
    """Execute a prepared HTTP step. Callers must prepare first when a failed
    attempt must not be classified as a sent non-idempotent request."""
    can_retry = config.retry_on_5xx and config.method in _IDEMPOTENT_METHODS

    current_url = config.url
    current_method = config.method
    current_body: str | None = config.body
    current_headers = dict(config.headers)
    current_resolved_ip = resolved_ip
    current_host = original_host

    redirect_count = 0
    attempt = 0

    while True:
        attempt_config = config.model_copy(update={
            "url": current_url,
            "method": current_method,
            "body": current_body,
            "headers": current_headers,
        })

        logger.info(
            "HTTP step attempt=%d method=%s url=%s",
            attempt + 1, current_method, _safe_log_url(current_url),
        )

        try:
            resp = _execute_single_request(
                config=attempt_config,
                resolved_ip=current_resolved_ip,
                deadline=overall_deadline,
            )
        except httpx.TimeoutException as exc:
            if can_retry and attempt < _MAX_RETRIES:
                delay = _RETRY_BACKOFF[attempt]
                logger.warning("HTTP step timeout attempt %d, retrying in %.1fs", attempt + 1, delay)
                time.sleep(delay)
                attempt += 1
                continue
            return HttpStepResult(
                status_code=0, headers={}, body="", failed=True,
                error=f"Timeout after {attempt + 1} attempt(s): {exc}",
            )
        except httpx.RequestError as exc:
            if can_retry and attempt < _MAX_RETRIES:
                delay = _RETRY_BACKOFF[attempt]
                logger.warning(
                    "HTTP step network error attempt %d, retrying in %.1fs: %s",
                    attempt + 1, delay, exc,
                )
                time.sleep(delay)
                attempt += 1
                continue
            return HttpStepResult(
                status_code=0, headers={}, body="", failed=True,
                error=f"Network error after {attempt + 1} attempt(s): {exc}",
            )

        status_code = resp.status_code

        # --- Redirect ---
        if status_code in (301, 302, 303, 307, 308):
            if redirect_count >= MAX_REDIRECTS:
                return HttpStepResult(
                    status_code=status_code, headers={}, body="", failed=True,
                    error=f"Too many redirects (>{MAX_REDIRECTS})",
                )

            location = resp.get_location()
            if not location:
                return HttpStepResult(
                    status_code=status_code, headers={}, body="", failed=True,
                    error="Redirect with no Location header",
                )

            new_url = urllib.parse.urljoin(current_url, location)

            try:
                new_scheme, new_host, new_resolved_ip = _validate_url_ssrf(new_url)
            except SsrfError as exc:
                logger.warning("SSRF guard blocked redirect to %s: %s", _safe_log_url(new_url), exc)
                return HttpStepResult(
                    status_code=status_code, headers={}, body="", failed=True,
                    error=f"Redirect target blocked by SSRF guard: {exc}",
                )

            original_origin = f"{original_scheme}://{original_host}"
            new_origin = f"{new_scheme}://{new_host}"
            if new_origin != original_origin:
                logger.info(
                    "Cross-origin redirect %s → %s — dropping all headers and body",
                    original_origin, new_origin,
                )
                current_headers = {}
                current_body = None

            if status_code == 303 or (status_code in (301, 302) and current_method == "POST"):
                current_method = "GET"
                current_body = None

            current_url = new_url
            current_resolved_ip = new_resolved_ip
            current_host = new_host
            redirect_count += 1
            attempt = 0
            continue

        # --- 5xx retry ---
        if status_code >= 500 and can_retry and attempt < _MAX_RETRIES:
            delay = _RETRY_BACKOFF[attempt]
            logger.warning(
                "HTTP step got %d attempt %d, retrying in %.1fs", status_code, attempt + 1, delay
            )
            time.sleep(delay)
            attempt += 1
            continue

        failed = status_code in STEP_FAIL_STATUS_CODES

        if failed:
            logger.warning("HTTP step failed: status=%d url=%s", status_code, _safe_log_url(current_url))
        else:
            logger.info(
                "HTTP step succeeded: status=%d size=%d url=%s",
                status_code, len(resp.body), _safe_log_url(current_url),
            )

        return HttpStepResult(
            status_code=status_code,
            headers=resp.out_headers,
            body=resp.body,
            truncated=resp.truncated,
            failed=failed,
        )
