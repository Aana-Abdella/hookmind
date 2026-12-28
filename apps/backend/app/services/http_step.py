"""HTTP workflow step executor.

Design constraints (approved Phase 1 spec):
- Schema: method, headers, body, timeout_seconds validated strictly.
- SSRF: only globally-routable, non-multicast addresses; IPv4-mapped IPv6
  unwrapped; every redirect re-validated; pinned IP connect with original
  Host header and TLS SNI; trust_env=False; follow_redirects=False;
  certificate verification always on.
- Cross-origin redirect: drop all user-supplied headers and body before
  following; re-validate the new URL completely.
- Logging: only scheme+host logged, never path or query; Authorization,
  Cookie and secret-flavoured headers redacted; Set-Cookie never stored.
- Substitution: values URL-encoded when placed in URLs; final URL and
  headers re-validated after substitution; scheme+host must not change.
- One overall deadline covering all retries + redirects.
- Size limit applied after decompression.
- Explicit step-failure status codes.
- Retries: only safe/idempotent methods (GET, HEAD, DELETE, OPTIONS, PUT);
  only on network/timeout errors or 5xx; never on 4xx; exponential back-off.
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

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Methods that may be retried safely (RFC 7231 §4.2.2 idempotent methods
# plus OPTIONS which is always safe). POST and PATCH are never retried.
_IDEMPOTENT_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "DELETE", "OPTIONS", "PUT"})

# HTTP status codes that mean the step itself failed (not a transient error).
# 4xx are caller errors — do not retry; mark step FAILED immediately.
# 5xx are server errors — may be retried for idempotent methods.
STEP_FAIL_STATUS_CODES: frozenset[int] = frozenset(range(400, 600))

# Header names whose values must never appear in logs or API responses.
_SECRET_HEADER_PATTERN = re.compile(
    r"(authorization|cookie|x-api-key|x-auth-token|secret|token|key|auth)",
    re.IGNORECASE,
)

# Maximum decompressed response body size (bytes).
MAX_RESPONSE_BYTES: int = 1 * 1024 * 1024  # 1 MB

# Maximum number of redirects to follow.
MAX_REDIRECTS: int = 3

# Back-off delays between retries (seconds).
_RETRY_BACKOFF: tuple[float, ...] = (1.0, 2.0)
_MAX_RETRIES: int = len(_RETRY_BACKOFF)

# Substitution key pattern: {step-id.field}
_SUBST_KEY_RE = re.compile(r"\{([a-zA-Z0-9_-]+\.[a-zA-Z0-9_]+)\}")


# ---------------------------------------------------------------------------
# SSRF guard
# ---------------------------------------------------------------------------

class SsrfError(ValueError):
    """Raised when a URL or resolved address fails the SSRF safety check."""


def _assert_globally_routable(addr_str: str) -> None:
    """Raise SsrfError if addr_str is not a globally-routable, non-multicast
    unicast address.  IPv4-mapped IPv6 addresses are unwrapped before checking.
    """
    try:
        ip = ipaddress.ip_address(addr_str)
    except ValueError:
        raise SsrfError(f"Cannot parse address: {addr_str!r}")

    # Unwrap IPv4-mapped IPv6 (::ffff:a.b.c.d) so the IPv4 rules apply.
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
    """Resolve *hostname* to its first globally-routable address.

    Returns the validated IP string so the caller can pin the connection.
    Raises SsrfError if any resolved address is non-global or if resolution
    fails.
    """
    try:
        results = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SsrfError(f"DNS resolution failed for {hostname!r}: {exc}") from exc

    if not results:
        raise SsrfError(f"No addresses resolved for {hostname!r}")

    first_valid: str | None = None
    for _family, _type, _proto, _canonname, sockaddr in results:
        addr_str = sockaddr[0]
        _assert_globally_routable(addr_str)  # raises on first bad address
        if first_valid is None:
            first_valid = addr_str

    return first_valid  # type: ignore[return-value]


def _validate_url_ssrf(url: str) -> tuple[str, str, str]:
    """Parse *url*, enforce https/http scheme, validate SSRF safety.

    Returns (scheme, host, resolved_ip).
    Raises SsrfError or ValueError for disallowed URLs.
    """
    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise SsrfError(f"Scheme {scheme!r} is not allowed; only http and https are permitted")

    host = parsed.hostname
    if not host:
        raise SsrfError("URL has no host")

    # If the host is already a literal IP, validate it directly.
    try:
        ipaddress.ip_address(host)
        _assert_globally_routable(host)
        resolved_ip = host
    except ValueError:
        # Not a literal IP — resolve via DNS.
        resolved_ip = _resolve_and_validate(host)

    return scheme, host, resolved_ip


# ---------------------------------------------------------------------------
# Header utilities
# ---------------------------------------------------------------------------

def _is_secret_header(name: str) -> bool:
    return bool(_SECRET_HEADER_PATTERN.search(name))


def _redact_headers(headers: dict[str, str]) -> dict[str, str]:
    """Return a copy of *headers* with secret values replaced by [REDACTED]."""
    return {
        k: "[REDACTED]" if _is_secret_header(k) else v
        for k, v in headers.items()
    }


def _validate_headers(headers: dict[str, str]) -> None:
    """Raise ValueError if any header name or value contains newlines."""
    for name, value in headers.items():
        if "\n" in name or "\r" in name:
            raise ValueError(f"Header name contains newline: {name!r}")
        if "\n" in value or "\r" in value:
            raise ValueError(f"Header value for {name!r} contains newline")


# ---------------------------------------------------------------------------
# Step config schema
# ---------------------------------------------------------------------------

class HttpStepConfig(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    method: str = Field(default="GET")
    headers: dict[str, str] = Field(default_factory=dict)
    body: str | None = None
    timeout_seconds: int = Field(default=10, ge=1, le=30)
    # retry_on_5xx applies only to idempotent methods; POST/PATCH are never retried.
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
            if len(name) > 256 or len(value) > 2048:
                raise ValueError(f"Header {name!r} name or value exceeds length limit")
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


# ---------------------------------------------------------------------------
# Output substitution
# ---------------------------------------------------------------------------

def _substitute(template: str, outputs: dict[str, dict[str, Any]], *, in_url: bool) -> str:
    """Replace {step-id.field} tokens with values from *outputs*.

    - Only keys matching [a-zA-Z0-9_-]+\\.[a-zA-Z0-9_]+ are substituted.
    - Values placed into a URL position are percent-encoded.
    - Anything that doesn't match is left as a literal string.
    - The substitution never evaluates code.
    """
    def _replace(m: re.Match) -> str:
        ref = m.group(1)
        step_id, field = ref.split(".", 1)
        step_out = outputs.get(step_id, {})
        if field not in step_out:
            return m.group(0)  # leave as literal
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
    """Apply output substitutions to url, headers and body.

    Enforces that the scheme and host cannot change via substitution.
    Re-validates headers after substitution.
    """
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

    # Scheme and host must not change.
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

    # Re-validate headers after substitution.
    _validate_headers(new_headers)

    return config.model_copy(update={"url": new_url, "headers": new_headers, "body": new_body})


# ---------------------------------------------------------------------------
# Pinned transport
# ---------------------------------------------------------------------------

class _PinnedTransport(httpx.HTTPTransport):
    """HTTPTransport that connects to a pre-validated IP while preserving
    the original Host header and TLS SNI.  Certificate verification is
    always enabled.
    """

    def __init__(self, *, resolved_ip: str, original_host: str, **kwargs: Any) -> None:
        # Always verify TLS; never accept trust_env=False-related overrides.
        super().__init__(verify=True, **kwargs)
        self._resolved_ip = resolved_ip
        self._original_host = original_host

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        # Rewrite the URL to point at the pinned IP while preserving the
        # Host header and SNI (httpx sets SNI from the URL host, so we keep
        # the original host in the URL and only override the socket address
        # via the network_backend if supported — here we patch the URL host).
        url = request.url
        pinned_url = url.copy_with(host=self._resolved_ip)
        # Preserve Host header with the original hostname.
        headers = dict(request.headers)
        headers["host"] = self._original_host
        request = request.stream  # type: ignore[assignment]
        new_request = httpx.Request(
            method=request.method if hasattr(request, "method") else request,
            url=pinned_url,
            headers=headers,
            stream=request.stream if hasattr(request, "stream") else None,
            extensions={"sni_hostname": self._original_host},
        )
        return super().handle_request(new_request)


# ---------------------------------------------------------------------------
# Core executor
# ---------------------------------------------------------------------------

class HttpStepResult(BaseModel):
    status_code: int
    headers: dict[str, str]  # Set-Cookie stripped; secret headers redacted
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


def _execute_single_request(
    *,
    config: HttpStepConfig,
    resolved_ip: str,
    deadline: float,
) -> httpx.Response:
    """Make one HTTP request (no retries) using a pinned transport.

    Raises httpx exceptions on network/timeout errors.
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise httpx.TimeoutException("Overall deadline exceeded before request")

    per_request_timeout = min(config.timeout_seconds, remaining)

    parsed = urllib.parse.urlparse(config.url)
    original_host = parsed.hostname or ""

    transport = _PinnedTransport(
        resolved_ip=resolved_ip,
        original_host=original_host,
    )

    with httpx.Client(
        transport=transport,
        follow_redirects=False,  # we handle redirects ourselves
        trust_env=False,          # never read proxy env vars or CA bundles from env
        verify=True,              # certificate verification always on
        timeout=per_request_timeout,
    ) as client:
        response = client.request(
            method=config.method,
            url=config.url,
            headers=config.headers,
            content=config.body.encode() if config.body else None,
        )

    return response


def _read_response_body(response: httpx.Response) -> tuple[str, bool]:
    """Read the decompressed response body up to MAX_RESPONSE_BYTES.

    Returns (body_text, truncated).  httpx decompresses transparently.
    """
    # httpx reads the body lazily; for a Response already received,
    # response.content holds the full bytes.
    raw = response.content
    truncated = False
    if len(raw) > MAX_RESPONSE_BYTES:
        raw = raw[:MAX_RESPONSE_BYTES]
        truncated = True
    try:
        body = raw.decode("utf-8", errors="replace")
    except Exception:
        body = repr(raw[:200])
    return body, truncated


def _strip_sensitive_response_headers(headers: httpx.Headers) -> dict[str, str]:
    """Return response headers with Set-Cookie removed and secret values redacted."""
    result: dict[str, str] = {}
    for name, value in headers.items():
        lower = name.lower()
        if lower == "set-cookie":
            continue  # never store cookies
        result[name] = "[REDACTED]" if _is_secret_header(name) else value
    return result


def execute_http_step(
    config: HttpStepConfig,
    outputs: dict[str, dict[str, Any]],
    *,
    overall_deadline: float,
) -> HttpStepResult:
    """Execute one HTTP step, respecting the overall deadline.

    Handles SSRF validation, output substitution, redirects (up to
    MAX_REDIRECTS), retries for idempotent methods, and size limits.

    Parameters
    ----------
    config:
        Validated step configuration.
    outputs:
        Accumulated step outputs for substitution.
    overall_deadline:
        ``time.monotonic()`` value after which no new attempts are made.
    """
    # --- SSRF + scheme validation on the original URL ---
    try:
        original_scheme, original_host, resolved_ip = _validate_url_ssrf(config.url)
    except SsrfError as exc:
        logger.warning("SSRF guard blocked URL %s: %s", _safe_log_url(config.url), exc)
        return HttpStepResult(
            status_code=0, headers={}, body="", failed=True, error=str(exc)
        )

    # --- Output substitution (after SSRF validation of original URL) ---
    try:
        config = _apply_substitutions(config, outputs, original_scheme, original_host)
    except ValueError as exc:
        return HttpStepResult(
            status_code=0, headers={}, body="", failed=True, error=f"Substitution error: {exc}"
        )

    # --- After substitution, re-validate the final URL ---
    try:
        _, _, resolved_ip = _validate_url_ssrf(config.url)
    except SsrfError as exc:
        logger.warning(
            "SSRF guard blocked substituted URL %s: %s", _safe_log_url(config.url), exc
        )
        return HttpStepResult(
            status_code=0, headers={}, body="", failed=True, error=str(exc)
        )

    can_retry = (
        config.retry_on_5xx
        and config.method in _IDEMPOTENT_METHODS
    )

    # Track current URL, method, body, and resolved_ip across redirects.
    current_url = config.url
    current_method = config.method
    current_body: str | None = config.body
    current_headers = dict(config.headers)
    current_resolved_ip = resolved_ip
    current_host = original_host

    redirect_count = 0
    attempt = 0

    while True:
        # Build a per-attempt config from current state.
        attempt_config = config.model_copy(update={
            "url": current_url,
            "method": current_method,
            "body": current_body,
            "headers": current_headers,
        })

        logger.info(
            "HTTP step attempt=%d method=%s url=%s",
            attempt + 1,
            current_method,
            _safe_log_url(current_url),
        )

        try:
            response = _execute_single_request(
                config=attempt_config,
                resolved_ip=current_resolved_ip,
                deadline=overall_deadline,
            )
        except httpx.TimeoutException as exc:
            if can_retry and attempt < _MAX_RETRIES:
                delay = _RETRY_BACKOFF[attempt]
                logger.warning(
                    "HTTP step timeout on attempt %d, retrying in %.1fs", attempt + 1, delay
                )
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
                    "HTTP step network error on attempt %d, retrying in %.1fs: %s",
                    attempt + 1, delay, exc,
                )
                time.sleep(delay)
                attempt += 1
                continue
            return HttpStepResult(
                status_code=0, headers={}, body="", failed=True,
                error=f"Network error after {attempt + 1} attempt(s): {exc}",
            )

        status_code = response.status_code

        # --- Redirect handling ---
        if status_code in (301, 302, 303, 307, 308):
            if redirect_count >= MAX_REDIRECTS:
                return HttpStepResult(
                    status_code=status_code, headers={}, body="", failed=True,
                    error=f"Too many redirects (>{MAX_REDIRECTS})",
                )

            location = response.headers.get("location", "")
            if not location:
                return HttpStepResult(
                    status_code=status_code, headers={}, body="", failed=True,
                    error="Redirect with no Location header",
                )

            # Resolve relative redirects.
            new_url = urllib.parse.urljoin(current_url, location)

            # SSRF-check the redirect target.
            try:
                new_scheme, new_host, new_resolved_ip = _validate_url_ssrf(new_url)
            except SsrfError as exc:
                logger.warning(
                    "SSRF guard blocked redirect to %s: %s", _safe_log_url(new_url), exc
                )
                return HttpStepResult(
                    status_code=status_code, headers={}, body="", failed=True,
                    error=f"Redirect target blocked by SSRF guard: {exc}",
                )

            # Cross-origin redirect: drop user-supplied headers and body.
            original_origin = f"{original_scheme}://{original_host}"
            new_origin = f"{new_scheme}://{new_host}"
            if new_origin != original_origin:
                logger.info(
                    "Cross-origin redirect from %s to %s — dropping headers and body",
                    original_origin, new_origin,
                )
                current_headers = {}
                current_body = None

            # 303 always becomes GET with no body.
            if status_code == 303 or (
                status_code in (301, 302) and current_method == "POST"
            ):
                current_method = "GET"
                current_body = None

            current_url = new_url
            current_resolved_ip = new_resolved_ip
            current_host = new_host
            redirect_count += 1
            # Reset retry counter on redirect — it's a new request.
            attempt = 0
            continue

        # --- 5xx retry (idempotent methods only) ---
        if status_code >= 500 and can_retry and attempt < _MAX_RETRIES:
            delay = _RETRY_BACKOFF[attempt]
            logger.warning(
                "HTTP step got %d on attempt %d, retrying in %.1fs",
                status_code, attempt + 1, delay,
            )
            time.sleep(delay)
            attempt += 1
            continue

        # --- Read body ---
        body, truncated = _read_response_body(response)

        # --- Build output headers (strip Set-Cookie, redact secrets) ---
        out_headers = _strip_sensitive_response_headers(response.headers)

        failed = status_code in STEP_FAIL_STATUS_CODES

        if failed:
            logger.warning(
                "HTTP step failed: status=%d url=%s", status_code, _safe_log_url(current_url)
            )
        else:
            logger.info(
                "HTTP step succeeded: status=%d size=%d url=%s",
                status_code, len(body), _safe_log_url(current_url),
            )

        return HttpStepResult(
            status_code=status_code,
            headers=out_headers,
            body=body,
            truncated=truncated,
            failed=failed,
        )
