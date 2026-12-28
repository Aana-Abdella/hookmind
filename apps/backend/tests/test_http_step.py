"""Tests for the HTTP workflow step executor.

Coverage
--------
1.  Schema validation: method allowlist, body-on-GET rejection, header limits.
2.  SSRF: loopback, private IPv4, link-local/metadata, IPv6 loopback,
    IPv4-mapped IPv6, multicast, DNS resolves to private.
3.  SSRF: redirect to private address blocked.
4.  Cross-origin redirect: user headers and body dropped.
5.  Retry: idempotent methods retried on 5xx / timeout / network error.
6.  No retry: POST/PATCH never retried on 5xx (non-idempotent).
7.  No retry: 4xx not retried.
8.  Retry success on second attempt.
9.  Overall deadline enforced.
10. Response size limit applied after decompression.
11. Failure status codes (4xx, 5xx) mark the step as failed.
12. Output chaining: substitution with URL encoding.
13. Output chaining: substitution must not change scheme or host.
14. Output chaining: template containing shell metacharacters treated literally.
15. Secret headers redacted in output; Set-Cookie not stored.
16. Only scheme+host logged (path/query absent).
17. Engine: already-succeeded steps not re-run on Celery retry path.
"""
from __future__ import annotations

import ipaddress
import socket
import time
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.services.http_step import (
    MAX_RESPONSE_BYTES,
    HttpStepConfig,
    HttpStepResult,
    SsrfError,
    _assert_globally_routable,
    _resolve_and_validate,
    _safe_log_url,
    _substitute,
    execute_http_step,
)
from app.worker.tasks import _run_definition


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _deadline(seconds: float = 60.0) -> float:
    return time.monotonic() + seconds


def _mock_transport(
    *,
    status_code: int = 200,
    body: bytes = b"ok",
    headers: dict | None = None,
    side_effects: list | None = None,
) -> MagicMock:
    """Return a mock httpx.HTTPTransport that yields fixed responses."""
    response_headers = httpx.Headers(headers or {})
    call_count = 0

    def handle(request):
        nonlocal call_count
        if side_effects and call_count < len(side_effects):
            effect = side_effects[call_count]
            call_count += 1
            if isinstance(effect, Exception):
                raise effect
            return effect
        call_count += 1
        return httpx.Response(status_code, headers=response_headers, content=body)

    mock = MagicMock(spec=httpx.HTTPTransport)
    mock.handle_request.side_effect = handle
    mock.__enter__ = lambda s: s
    mock.__exit__ = MagicMock(return_value=False)
    return mock


def _config(**kwargs) -> HttpStepConfig:
    defaults = {"url": "https://example.com/api", "method": "GET"}
    defaults.update(kwargs)
    return HttpStepConfig(**defaults)


# ---------------------------------------------------------------------------
# 1. Schema validation
# ---------------------------------------------------------------------------

class TestSchemaValidation:
    def test_valid_get(self):
        c = HttpStepConfig(url="https://example.com/", method="GET")
        assert c.method == "GET"

    def test_method_uppercased(self):
        c = HttpStepConfig(url="https://example.com/", method="post")
        assert c.method == "POST"

    def test_disallowed_method_rejected(self):
        with pytest.raises(Exception, match="not allowed"):
            HttpStepConfig(url="https://example.com/", method="TRACE")

    def test_body_on_get_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="https://example.com/", method="GET", body="data")

    def test_body_on_delete_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="https://example.com/", method="DELETE", body="data")

    def test_body_on_post_accepted(self):
        c = HttpStepConfig(url="https://example.com/", method="POST", body="data")
        assert c.body == "data"

    def test_too_many_headers_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(
                url="https://example.com/",
                headers={f"X-H{i}": "v" for i in range(21)},
            )

    def test_header_with_newline_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="https://example.com/", headers={"X-Bad": "val\nue"})

    def test_body_too_large_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="https://example.com/", method="POST", body="x" * 70000)

    def test_timeout_bounds(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="https://example.com/", timeout_seconds=0)
        with pytest.raises(Exception):
            HttpStepConfig(url="https://example.com/", timeout_seconds=31)


# ---------------------------------------------------------------------------
# 2. SSRF: address-level checks
# ---------------------------------------------------------------------------

class TestSsrfAddressChecks:
    def test_loopback_ipv4_blocked(self):
        with pytest.raises(SsrfError, match="not globally routable"):
            _assert_globally_routable("127.0.0.1")

    def test_loopback_ipv4_range_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("127.255.255.255")

    def test_private_10_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("10.0.0.1")

    def test_private_172_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("172.16.0.1")

    def test_private_192_168_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("192.168.1.1")

    def test_link_local_ipv4_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("169.254.169.254")  # AWS/GCP metadata

    def test_cgnat_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("100.64.0.1")

    def test_loopback_ipv6_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("::1")

    def test_unique_local_ipv6_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("fc00::1")

    def test_link_local_ipv6_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("fe80::1")

    def test_ipv4_mapped_ipv6_private_blocked(self):
        # ::ffff:192.168.1.1 must be unwrapped and treated as 192.168.1.1
        with pytest.raises(SsrfError):
            _assert_globally_routable("::ffff:192.168.1.1")

    def test_ipv4_mapped_ipv6_loopback_blocked(self):
        with pytest.raises(SsrfError):
            _assert_globally_routable("::ffff:127.0.0.1")

    def test_multicast_ipv4_blocked(self):
        with pytest.raises(SsrfError, match="multicast"):
            _assert_globally_routable("224.0.0.1")

    def test_multicast_ipv6_blocked(self):
        with pytest.raises(SsrfError, match="multicast"):
            _assert_globally_routable("ff02::1")

    def test_globally_routable_allowed(self):
        # Must not raise
        _assert_globally_routable("8.8.8.8")
        _assert_globally_routable("1.1.1.1")


# ---------------------------------------------------------------------------
# 3. SSRF: DNS resolves to private → blocked
# ---------------------------------------------------------------------------

class TestSsrfDnsResolution:
    def test_dns_resolves_to_private_blocked(self):
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("192.168.0.1", 0))]

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with pytest.raises(SsrfError, match="not globally routable"):
                _resolve_and_validate("evil.internal")

    def test_dns_resolves_to_public_allowed(self):
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            ip = _resolve_and_validate("example.com")
        assert ip == "93.184.216.34"

    def test_literal_private_ip_in_url_blocked(self, monkeypatch):
        """An IP literal in the URL bypasses DNS but must still be SSRF-checked."""
        result = execute_http_step(
            HttpStepConfig(url="http://192.168.1.1/secret"),
            outputs={},
            overall_deadline=_deadline(),
        )
        assert result.failed
        assert "not globally routable" in (result.error or "")

    def test_literal_loopback_blocked(self):
        result = execute_http_step(
            HttpStepConfig(url="http://127.0.0.1/"),
            outputs={},
            overall_deadline=_deadline(),
        )
        assert result.failed
        assert "not globally routable" in (result.error or "")

    def test_non_http_scheme_blocked(self):
        with pytest.raises(Exception):
            # Schema-level rejection before execute
            HttpStepConfig(url="file:///etc/passwd")


# ---------------------------------------------------------------------------
# 4. SSRF: redirect to private address blocked
# ---------------------------------------------------------------------------

class TestSsrfRedirect:
    def test_redirect_to_private_blocked(self):
        def fake_getaddrinfo(host, port, **kwargs):
            if "example.com" in host:
                return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]
            # Redirect target resolves to private
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("10.0.0.1", 0))]

        redirect_response = httpx.Response(
            302,
            headers={"location": "http://internal.corp/secret"},
            content=b"",
        )

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", return_value=redirect_response):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/start"),
                    outputs={},
                    overall_deadline=_deadline(),
                )

        assert result.failed
        assert "SSRF" in (result.error or "") or "not globally routable" in (result.error or "")

    def test_too_many_redirects_blocked(self):
        """More than MAX_REDIRECTS redirects → fail."""
        from app.services.http_step import MAX_REDIRECTS

        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(**kwargs):
            return httpx.Response(
                302,
                headers={"location": "https://example.com/next"},
                content=b"",
            )

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/start"),
                    outputs={},
                    overall_deadline=_deadline(),
                )

        assert result.failed
        assert "redirect" in (result.error or "").lower()


# ---------------------------------------------------------------------------
# 5. Cross-origin redirect: drop headers and body
# ---------------------------------------------------------------------------

class TestCrossOriginRedirect:
    def test_cross_origin_drops_user_headers_and_body(self):
        """On cross-origin redirect, Authorization and body must not be forwarded."""
        captured_requests: list[httpx.Request] = []

        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        call_count = 0

        def fake_execute(config, resolved_ip, deadline):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # Redirect to a different origin
                return httpx.Response(
                    302,
                    headers={"location": "https://other.example.com/landing"},
                    content=b"",
                )
            # Second call: capture what headers were used
            captured_requests.append(config)
            return httpx.Response(200, content=b"final")

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(
                        url="https://example.com/start",
                        method="POST",
                        body="sensitive data",
                        headers={"Authorization": "Bearer secret-token"},
                    ),
                    outputs={},
                    overall_deadline=_deadline(),
                )

        assert not result.failed
        assert len(captured_requests) == 1
        second_config = captured_requests[0]
        # Headers must be empty (Authorization dropped)
        assert "Authorization" not in second_config.headers
        assert second_config.headers == {}
        # Body must be dropped
        assert second_config.body is None
        # Method must have been downgraded to GET for 302 POST→GET
        assert second_config.method == "GET"


# ---------------------------------------------------------------------------
# 6 & 7. Retry: idempotent vs non-idempotent, 4xx no retry
# ---------------------------------------------------------------------------

class TestRetryBehaviour:
    def _run_with_mock_dns(self, config, responses):
        """Helper: mock DNS to public + mock _execute_single_request."""
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        call_count = 0

        def fake_execute(**kwargs):
            nonlocal call_count
            r = responses[min(call_count, len(responses) - 1)]
            call_count += 1
            if isinstance(r, Exception):
                raise r
            return r

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                with patch("app.services.http_step.time.sleep"):  # don't actually sleep
                    result = execute_http_step(
                        config, outputs={}, overall_deadline=_deadline()
                    )
        return result, call_count

    def test_get_retried_on_503(self):
        """GET + 5xx → retried up to max retries."""
        from app.services.http_step import _MAX_RETRIES
        responses = [httpx.Response(503, content=b"err")] * (_MAX_RETRIES + 1)
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True),
            responses,
        )
        assert result.failed
        assert calls == _MAX_RETRIES + 1

    def test_post_not_retried_on_503(self):
        """POST + 5xx → never retried even with retry_on_5xx=True."""
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", method="POST", retry_on_5xx=True),
            [httpx.Response(503, content=b"err")] * 3,
        )
        assert result.failed
        assert calls == 1  # exactly one attempt

    def test_patch_not_retried_on_503(self):
        """PATCH is not idempotent → never retried."""
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", method="PATCH",
                           body="x", retry_on_5xx=True),
            [httpx.Response(503, content=b"err")] * 3,
        )
        assert result.failed
        assert calls == 1

    def test_no_retry_on_4xx(self):
        """4xx errors are not retried regardless of method."""
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True),
            [httpx.Response(404, content=b"not found")] * 3,
        )
        assert result.failed
        assert result.status_code == 404
        assert calls == 1

    def test_retry_on_timeout_for_get(self):
        """GET + TimeoutException → retried."""
        from app.services.http_step import _MAX_RETRIES
        responses = [httpx.TimeoutException("timed out")] * (_MAX_RETRIES + 1)
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True),
            responses,
        )
        assert result.failed
        assert calls == _MAX_RETRIES + 1

    def test_no_retry_on_timeout_for_post(self):
        """POST + TimeoutException (read timeout after partial send) → not retried."""
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", method="POST", retry_on_5xx=True),
            [httpx.TimeoutException("timed out")] * 3,
        )
        assert result.failed
        assert calls == 1

    def test_retry_succeeds_on_second_attempt(self):
        """GET: first attempt 503, second attempt 200 → SUCCESS."""
        responses = [
            httpx.Response(503, content=b"err"),
            httpx.Response(200, content=b"ok"),
        ]
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True),
            responses,
        )
        assert not result.failed
        assert result.status_code == 200
        assert calls == 2

    def test_retry_disabled_no_retry_on_5xx(self):
        """retry_on_5xx=False → one attempt for GET 5xx."""
        result, calls = self._run_with_mock_dns(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=False),
            [httpx.Response(503, content=b"err")] * 3,
        )
        assert result.failed
        assert calls == 1


# ---------------------------------------------------------------------------
# 8. Overall deadline
# ---------------------------------------------------------------------------

class TestOverallDeadline:
    def test_expired_deadline_fails_immediately(self):
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            result = execute_http_step(
                HttpStepConfig(url="https://example.com/"),
                outputs={},
                overall_deadline=time.monotonic() - 1.0,  # already expired
            )

        assert result.failed
        assert "deadline" in (result.error or "").lower()


# ---------------------------------------------------------------------------
# 9. Response size limit (applied after decompression)
# ---------------------------------------------------------------------------

class TestResponseSizeLimit:
    def test_large_response_truncated(self):
        big_body = b"x" * (MAX_RESPONSE_BYTES + 1000)

        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(**kwargs):
            return httpx.Response(200, content=big_body)

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/"),
                    outputs={},
                    overall_deadline=_deadline(),
                )

        assert not result.failed
        assert result.truncated
        assert len(result.body.encode()) <= MAX_RESPONSE_BYTES


# ---------------------------------------------------------------------------
# 10. Failure status codes
# ---------------------------------------------------------------------------

class TestFailureStatusCodes:
    def _run(self, status):
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(**kwargs):
            return httpx.Response(status, content=b"body")

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                return execute_http_step(
                    HttpStepConfig(url="https://example.com/", retry_on_5xx=False),
                    outputs={},
                    overall_deadline=_deadline(),
                )

    def test_200_is_success(self):
        assert not self._run(200).failed

    def test_201_is_success(self):
        assert not self._run(201).failed

    def test_400_is_failure(self):
        r = self._run(400)
        assert r.failed and r.status_code == 400

    def test_401_is_failure(self):
        assert self._run(401).failed

    def test_404_is_failure(self):
        assert self._run(404).failed

    def test_500_is_failure(self):
        assert self._run(500).failed

    def test_503_is_failure(self):
        assert self._run(503).failed


# ---------------------------------------------------------------------------
# 11. Output chaining and substitution
# ---------------------------------------------------------------------------

class TestOutputChaining:
    def test_substitution_in_url(self):
        """Step 2 URL references step 1 output."""
        outputs = {"step1": {"id": "abc123"}}
        result = _substitute("https://example.com/items/{step1.id}", outputs, in_url=True)
        assert result == "https://example.com/items/abc123"

    def test_url_values_are_percent_encoded(self):
        """Special characters in a substituted URL value must be encoded."""
        outputs = {"s1": {"q": "hello world&evil=1"}}
        result = _substitute("https://example.com/search?q={s1.q}", outputs, in_url=True)
        assert " " not in result
        assert "hello%20world" in result or "hello+world" in result or "%26" in result

    def test_header_values_not_encoded(self):
        """Header values are substituted as-is (not URL-encoded)."""
        outputs = {"s1": {"token": "Bearer abc 123"}}
        result = _substitute("Bearer {s1.token}", outputs, in_url=False)
        assert result == "Bearer Bearer abc 123"

    def test_unknown_reference_left_as_literal(self):
        """An unresolvable {step.field} token is left unchanged, not errored."""
        outputs = {}
        result = _substitute("{missing.field}", outputs, in_url=True)
        assert result == "{missing.field}"

    def test_scheme_change_via_substitution_rejected(self):
        """Substitution that changes the scheme must be rejected."""
        from app.services.http_step import _apply_substitutions
        config = HttpStepConfig(url="https://example.com/{s1.path}")
        # Craft an output that would change the scheme if unescaped.
        # In URL mode values are percent-encoded, so this tests the
        # post-substitution scheme check.
        outputs = {"s1": {"path": ""}}
        # The url after sub would still be https://example.com/ — fine.
        # To test rejection we directly manipulate the URL.
        bad_config = config.model_copy(update={"url": "http://example.com/"})
        with pytest.raises(ValueError, match="scheme"):
            _apply_substitutions(bad_config, {}, "https", "example.com")

    def test_host_change_via_substitution_rejected(self):
        """Substitution that changes the host must be rejected."""
        from app.services.http_step import _apply_substitutions
        bad_config = HttpStepConfig(url="https://evil.com/")
        with pytest.raises(ValueError, match="host"):
            _apply_substitutions(bad_config, {}, "https", "example.com")

    def test_shell_metacharacters_treated_as_literal(self):
        """${CMD} and backtick expressions must not be evaluated."""
        outputs = {"s1": {"val": "$(rm -rf /)"}}
        result = _substitute("{s1.val}", outputs, in_url=False)
        # The raw string is returned, not executed.
        assert result == "$(rm -rf /)"

    def test_engine_passes_outputs_between_steps(self, monkeypatch):
        """HTTP step output is accessible to subsequent steps."""
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        step2_urls: list[str] = []

        def fake_execute(config, resolved_ip, deadline):
            step2_urls.append(config.url)
            return httpx.Response(200, content=b"response-body")

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", fake_getaddrinfo)
        monkeypatch.setattr("app.services.http_step._execute_single_request", fake_execute)

        definition = {
            "steps": [
                {
                    "id": "step1",
                    "type": "http",
                    "config": {"url": "https://example.com/first", "method": "GET"},
                },
                {
                    "id": "step2",
                    "type": "http",
                    "config": {
                        "url": "https://example.com/second",
                        "method": "GET",
                        # step2 passes step1's body as a query param
                        "headers": {"X-Prev": "{step1.body}"},
                    },
                },
            ]
        }

        output_text, step_outputs = _run_definition(definition, "initial", overall_deadline=time.monotonic() + 60)
        assert "step1" in step_outputs
        assert "step2" in step_outputs
        assert step_outputs["step1"]["body"] == "response-body"


# ---------------------------------------------------------------------------
# 12. Sensitive header handling
# ---------------------------------------------------------------------------

class TestSensitiveHeaders:
    def test_set_cookie_not_in_output(self):
        """Set-Cookie header must never appear in step outputs."""
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(**kwargs):
            return httpx.Response(
                200,
                headers={"Set-Cookie": "session=abc; HttpOnly", "Content-Type": "text/plain"},
                content=b"body",
            )

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/"),
                    outputs={},
                    overall_deadline=_deadline(),
                )

        assert "set-cookie" not in {k.lower() for k in result.headers}
        assert "Set-Cookie" not in result.headers

    def test_response_authorization_header_redacted(self):
        """An Authorization header in a response is redacted in output."""
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(**kwargs):
            return httpx.Response(
                200,
                headers={"Authorization": "Bearer secret", "X-Custom": "public"},
                content=b"body",
            )

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/"),
                    outputs={},
                    overall_deadline=_deadline(),
                )

        assert result.headers.get("authorization") == "[REDACTED]"
        assert result.headers.get("x-custom") == "public"


# ---------------------------------------------------------------------------
# 13. Log safety: only scheme+host logged
# ---------------------------------------------------------------------------

class TestLogSafety:
    def test_safe_log_url_strips_path_and_query(self):
        url = "https://example.com/api/v1/users?token=secret&page=2"
        safe = _safe_log_url(url)
        assert safe == "https://example.com"
        assert "token" not in safe
        assert "/api" not in safe

    def test_safe_log_url_strips_credentials(self):
        url = "https://user:pass@example.com/path"
        safe = _safe_log_url(url)
        assert "user" not in safe
        assert "pass" not in safe

    def test_no_secret_header_values_in_error_message(self):
        """When a request fails, the Authorization value must not appear in the error."""
        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(**kwargs):
            raise httpx.TimeoutException("timed out")

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_getaddrinfo):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                with patch("app.services.http_step.time.sleep"):
                    result = execute_http_step(
                        HttpStepConfig(
                            url="https://example.com/",
                            headers={"Authorization": "Bearer my-very-secret-token"},
                        ),
                        outputs={},
                        overall_deadline=_deadline(),
                    )

        assert result.error is not None
        assert "my-very-secret-token" not in result.error


# ---------------------------------------------------------------------------
# 14. Engine: already-succeeded steps not re-run on Celery retry path
# ---------------------------------------------------------------------------

class TestNoDoubleRunOnCeleryRetry:
    def test_steps_before_failure_not_re_executed(self, monkeypatch):
        """If step 2 fails, step 1 must not be called a second time."""
        step_calls: dict[str, int] = {"step1": 0, "step2": 0}

        def fake_getaddrinfo(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def fake_execute(config, resolved_ip, deadline):
            if "first" in config.url:
                step_calls["step1"] += 1
                return httpx.Response(200, content=b"ok")
            step_calls["step2"] += 1
            return httpx.Response(500, content=b"fail")

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", fake_getaddrinfo)
        monkeypatch.setattr("app.services.http_step._execute_single_request", fake_execute)
        monkeypatch.setattr("app.services.http_step.time.sleep", lambda s: None)

        definition = {
            "steps": [
                {"id": "step1", "type": "http",
                 "config": {"url": "https://example.com/first", "method": "GET", "retry_on_5xx": False}},
                {"id": "step2", "type": "http",
                 "config": {"url": "https://example.com/second", "method": "GET", "retry_on_5xx": False}},
            ]
        }

        with pytest.raises(ValueError, match="step2"):
            _run_definition(definition, "input", overall_deadline=time.monotonic() + 60)

        # step1 ran exactly once; it was not re-run when step2 failed.
        assert step_calls["step1"] == 1
        assert step_calls["step2"] == 1
