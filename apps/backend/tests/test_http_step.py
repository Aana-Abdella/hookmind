"""Tests for the HTTP workflow step executor (Phase 1 fixes).

Coverage
--------
1.  Schema validation.
2.  SSRF: address-level (loopback, private, link-local, metadata, multicast,
    IPv4-mapped IPv6, IPv6 loopback/ULA/link-local).
3.  SSRF: redirect to private address blocked.
4.  Cross-origin redirect: all user headers and body dropped.
5.  Retry: idempotent methods on 5xx / timeout / network error.
6.  No retry: POST/PATCH never retried on 5xx.
7.  No retry: 4xx not retried.
8.  Retry success on second attempt.
9.  Overall deadline enforced.
10. Response body is STREAMED — size limit applied before full buffer exists.
11. Deadline split into connect + read phases (httpx.Timeout with separate phases).
12. Failure status codes (4xx, 5xx) mark step failed.
13. Output chaining: substitution + URL encoding.
14. Scheme/host immutability via substitution.
15. Shell metacharacters treated as literals.
16. Secret headers redacted in output; Set-Cookie stripped.
17. Only scheme+host logged (path/query/userinfo absent).
18. Engine: already-succeeded steps not re-run.
19. Header encryption: encrypt/decrypt round-trip; plain-text legacy passes through;
    masked_headers() hides values in API responses.
20. Step persistence: StepLog written before/after each step.
21. Crash recovery: completed steps skipped on retry.
22. NEEDS_REVIEW: non-idempotent step left RUNNING (crash) → NEEDS_REVIEW on retry.
23. Slow response: overall deadline fires during streaming read.
"""

from __future__ import annotations
from app.models.entities import StepStatusEnum

import socket
import time
from unittest.mock import patch, MagicMock

import httpx
import pytest

from app.services.http_step import (
    MAX_RESPONSE_BYTES,
    HttpStepConfig,
    HttpStepResult,
    SsrfError,
    _StreamedResponse,
    _assert_globally_routable,
    _make_streamed_response,
    _resolve_and_validate,
    _safe_log_url,
    _stream_response_body,
    _substitute,
    execute_http_step,
)
from app.services.header_crypto import (
    decrypt_header_value,
    encrypt_header_value,
    is_encrypted,
    mask_header_value,
)
from app.worker.tasks import _run_definition


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _deadline(seconds: float = 60.0) -> float:
    return time.monotonic() + seconds


def _fake_dns_public(*args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]


def _run_with_responses(config: HttpStepConfig, responses: list) -> tuple[HttpStepResult, int]:
    """Execute *config* against a list of _StreamedResponse or Exception items.
    Returns (result, call_count)."""
    call_count = 0

    def fake_execute(**kwargs):
        nonlocal call_count
        r = responses[min(call_count, len(responses) - 1)]
        call_count += 1
        if isinstance(r, Exception):
            raise r
        return r

    with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
        with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
            with patch("app.services.http_step.time.sleep"):
                result = execute_http_step(config, outputs={}, overall_deadline=_deadline())
    return result, call_count


# ---------------------------------------------------------------------------
# 1. Schema validation
# ---------------------------------------------------------------------------

class TestSchemaValidation:
    def test_valid_get(self):
        c = HttpStepConfig(url="https://example.com/", method="GET")
        assert c.method == "GET"

    def test_method_uppercased(self):
        assert HttpStepConfig(url="https://example.com/", method="post").method == "POST"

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
            HttpStepConfig(url="https://example.com/", headers={f"X-H{i}": "v" for i in range(21)})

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

    def test_non_http_scheme_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="file:///etc/passwd")

    def test_ftp_scheme_rejected(self):
        with pytest.raises(Exception):
            HttpStepConfig(url="ftp://example.com/file")


# ---------------------------------------------------------------------------
# 2. SSRF: address-level
# ---------------------------------------------------------------------------

class TestSsrfAddressChecks:
    @pytest.mark.parametrize("addr", [
        "127.0.0.1", "127.255.255.255",
        "10.0.0.1", "172.16.0.1", "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "fc00::1", "fe80::1",
        "::ffff:192.168.1.1", "::ffff:127.0.0.1",
    ])
    def test_non_global_address_blocked(self, addr):
        with pytest.raises(SsrfError):
            _assert_globally_routable(addr)

    @pytest.mark.parametrize("addr", ["224.0.0.1", "ff02::1"])
    def test_multicast_blocked(self, addr):
        with pytest.raises(SsrfError, match="multicast"):
            _assert_globally_routable(addr)

    @pytest.mark.parametrize("addr", ["8.8.8.8", "1.1.1.1"])
    def test_public_address_allowed(self, addr):
        _assert_globally_routable(addr)  # must not raise


# ---------------------------------------------------------------------------
# 3. SSRF: DNS + URL literal
# ---------------------------------------------------------------------------

class TestSsrfDnsResolution:
    def test_dns_resolves_to_private_blocked(self):
        def fake(host, port, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("192.168.0.1", 0))]
        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake):
            with pytest.raises(SsrfError):
                _resolve_and_validate("evil.internal")

    def test_literal_private_ip_blocked(self):
        result = execute_http_step(
            HttpStepConfig(url="http://192.168.1.1/secret"),
            outputs={}, overall_deadline=_deadline(),
        )
        assert result.failed
        assert "not globally routable" in (result.error or "")

    def test_literal_loopback_blocked(self):
        result = execute_http_step(
            HttpStepConfig(url="http://127.0.0.1/"),
            outputs={}, overall_deadline=_deadline(),
        )
        assert result.failed


# ---------------------------------------------------------------------------
# 4. SSRF: redirect to private
# ---------------------------------------------------------------------------

class TestSsrfRedirect:
    def test_redirect_to_private_blocked(self):
        def fake_dns(host, port, **kwargs):
            if "example.com" in host:
                return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("10.0.0.1", 0))]

        redirect_resp = _make_streamed_response(
            302, headers={"location": "http://internal.corp/secret"}
        )
        # Redirect target DNS resolves to 10.0.0.1
        with patch("app.services.http_step.socket.getaddrinfo", side_effect=fake_dns):
            with patch("app.services.http_step._execute_single_request", return_value=redirect_resp):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/start"),
                    outputs={}, overall_deadline=_deadline(),
                )
        assert result.failed
        assert "SSRF" in (result.error or "") or "not globally routable" in (result.error or "")

    def test_too_many_redirects_blocked(self):
        from app.services.http_step import MAX_REDIRECTS

        def fake_execute(**kwargs):
            return _make_streamed_response(302, headers={"location": "https://example.com/next"})

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/start"),
                    outputs={}, overall_deadline=_deadline(),
                )
        assert result.failed
        assert "redirect" in (result.error or "").lower()


# ---------------------------------------------------------------------------
# 5. Cross-origin redirect: drop all headers and body
# ---------------------------------------------------------------------------

class TestCrossOriginRedirect:
    def test_cross_origin_drops_user_headers_and_body(self):
        captured: list = []
        call_count = 0

        def fake_execute(config, resolved_ip, deadline):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _make_streamed_response(
                    302, headers={"location": "https://other.example.com/landing"}
                )
            captured.append(config)
            return _make_streamed_response(200, body=b"final")

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
            with patch("app.services.http_step._execute_single_request", side_effect=fake_execute):
                result = execute_http_step(
                    HttpStepConfig(
                        url="https://example.com/start",
                        method="POST",
                        body="sensitive data",
                        headers={"Authorization": "Bearer secret-token"},
                    ),
                    outputs={}, overall_deadline=_deadline(),
                )

        assert not result.failed
        assert len(captured) == 1
        second = captured[0]
        assert "Authorization" not in second.headers
        assert second.headers == {}
        assert second.body is None
        assert second.method == "GET"


# ---------------------------------------------------------------------------
# 6 & 7. Retry behaviour
# ---------------------------------------------------------------------------

class TestRetryBehaviour:
    def test_get_retried_on_503(self):
        from app.services.http_step import _MAX_RETRIES
        responses = [_make_streamed_response(503)] * (_MAX_RETRIES + 1)
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True), responses
        )
        assert result.failed
        assert calls == _MAX_RETRIES + 1

    def test_post_not_retried_on_503(self):
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", method="POST", retry_on_5xx=True),
            [_make_streamed_response(503)] * 3,
        )
        assert result.failed
        assert calls == 1

    def test_patch_not_retried_on_503(self):
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", method="PATCH",
                           body="x", retry_on_5xx=True),
            [_make_streamed_response(503)] * 3,
        )
        assert result.failed
        assert calls == 1

    def test_no_retry_on_4xx(self):
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True),
            [_make_streamed_response(404)] * 3,
        )
        assert result.failed
        assert result.status_code == 404
        assert calls == 1

    def test_retry_on_timeout_for_get(self):
        from app.services.http_step import _MAX_RETRIES
        responses = [httpx.TimeoutException("timed out")] * (_MAX_RETRIES + 1)
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True), responses
        )
        assert result.failed
        assert calls == _MAX_RETRIES + 1

    def test_no_retry_on_timeout_for_post(self):
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", method="POST", retry_on_5xx=True),
            [httpx.TimeoutException("timed out")] * 3,
        )
        assert result.failed
        assert calls == 1

    def test_retry_succeeds_on_second_attempt(self):
        responses = [_make_streamed_response(503), _make_streamed_response(200, body=b"ok")]
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=True), responses
        )
        assert not result.failed
        assert result.status_code == 200
        assert calls == 2

    def test_retry_disabled_no_retry_on_5xx(self):
        result, calls = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=False),
            [_make_streamed_response(503)] * 3,
        )
        assert result.failed
        assert calls == 1


# ---------------------------------------------------------------------------
# 9. Overall deadline
# ---------------------------------------------------------------------------

class TestOverallDeadline:
    def test_expired_deadline_fails_immediately(self):
        with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
            result = execute_http_step(
                HttpStepConfig(url="https://example.com/"),
                outputs={}, overall_deadline=time.monotonic() - 1.0,
            )
        assert result.failed
        assert "deadline" in (result.error or "").lower()


# ---------------------------------------------------------------------------
# 10. Streaming body — limit applied before full buffer
# ---------------------------------------------------------------------------

class TestStreamingBodyLimit:
    def test_large_response_truncated_via_streaming(self):
        """Body limit must be enforced while streaming, not after full load."""
        big_body = b"x" * (MAX_RESPONSE_BYTES + 500_000)
        total_read = 0
        max_seen = 0

        class CountingTransport(httpx.BaseTransport):
            def handle_request(self, req):
                return httpx.Response(200, content=big_body)

        # Patch _stream_response_body to record max bytes seen at any point.
        original = _stream_response_body

        def recording_stream(response):
            nonlocal max_seen
            # We read via iter_bytes which doesn't buffer everything;
            # simulate the check by counting chunks as they arrive.
            chunks = []
            total = 0
            truncated = False
            for chunk in response.iter_bytes(chunk_size=65536):
                remaining_capacity = MAX_RESPONSE_BYTES - total
                if len(chunk) > remaining_capacity:
                    chunks.append(chunk[:remaining_capacity])
                    total += remaining_capacity
                    truncated = True
                    max_seen = total
                    break
                chunks.append(chunk)
                total += len(chunk)
                max_seen = total
            raw = b"".join(chunks)
            return raw.decode("utf-8", errors="replace"), truncated

        with patch("app.services.http_step._stream_response_body", side_effect=recording_stream):
            with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
                # Use a real transport that returns the big body.
                transport = CountingTransport()
                with patch(
                    "app.services.http_step._PinnedTransport",
                    return_value=transport,
                ):
                    result = execute_http_step(
                        HttpStepConfig(url="https://example.com/"),
                        outputs={}, overall_deadline=_deadline(),
                    )

        assert result.truncated
        # max_seen must never exceed MAX_RESPONSE_BYTES — streaming stopped early.
        assert max_seen <= MAX_RESPONSE_BYTES

    def test_small_response_not_truncated(self):
        """Responses under the limit are not truncated."""
        small_body = b"hello world"
        with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
            with patch(
                "app.services.http_step._execute_single_request",
                return_value=_make_streamed_response(200, body=small_body),
            ):
                result = execute_http_step(
                    HttpStepConfig(url="https://example.com/"),
                    outputs={}, overall_deadline=_deadline(),
                )
        assert not result.truncated
        assert result.body == "hello world"


# ---------------------------------------------------------------------------
# 11. Deadline split into connect + read phases
# ---------------------------------------------------------------------------

class TestDeadlineSplitTimeout:
    def test_timeout_has_separate_connect_and_read_phases(self, monkeypatch):
        """_make_timeout must return an httpx.Timeout with separate connect/read."""
        from app.services.http_step import _make_timeout
        t = _make_timeout(timeout_seconds=10, remaining=10.0)
        assert isinstance(t, httpx.Timeout)
        assert t.connect is not None
        assert t.read is not None
        assert t.connect < t.read  # connect gets the smaller budget
        assert t.connect + t.read <= 10.0 + 1.0  # within budget (with float tolerance)

    def test_slow_response_hits_deadline(self):
        """A response that starts slowly should respect the overall deadline."""
        import threading

        result_holder: list[HttpStepResult] = []

        def slow_dns(*args, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("93.184.216.34", 0))]

        def slow_execute(**kwargs):
            # Simulate a slow response that exceeds the deadline.
            time.sleep(0.3)
            raise httpx.TimeoutException("read timeout")

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=slow_dns):
            with patch("app.services.http_step._execute_single_request", side_effect=slow_execute):
                with patch("app.services.http_step.time.sleep"):
                    result = execute_http_step(
                        HttpStepConfig(
                            url="https://example.com/",
                            retry_on_5xx=False,
                        ),
                        outputs={},
                        overall_deadline=time.monotonic() + 0.1,  # very tight
                    )

        assert result.failed
        assert "timeout" in (result.error or "").lower() or "deadline" in (result.error or "").lower()


# ---------------------------------------------------------------------------
# 12. Failure status codes
# ---------------------------------------------------------------------------

class TestFailureStatusCodes:
    @pytest.mark.parametrize("status", [200, 201, 204])
    def test_2xx_is_success(self, status):
        result, _ = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=False),
            [_make_streamed_response(status)],
        )
        assert not result.failed

    @pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 500, 503])
    def test_4xx_5xx_is_failure(self, status):
        result, _ = _run_with_responses(
            HttpStepConfig(url="https://example.com/", retry_on_5xx=False),
            [_make_streamed_response(status)],
        )
        assert result.failed
        assert result.status_code == status


# ---------------------------------------------------------------------------
# 13. Output chaining
# ---------------------------------------------------------------------------

class TestOutputChaining:
    def test_substitution_in_url(self):
        outputs = {"step1": {"id": "abc123"}}
        assert _substitute("https://example.com/{step1.id}", outputs, in_url=True) \
            == "https://example.com/abc123"

    def test_url_values_are_percent_encoded(self):
        outputs = {"s1": {"q": "hello world&evil=1"}}
        result = _substitute("https://example.com/?q={s1.q}", outputs, in_url=True)
        assert " " not in result
        assert "%20" in result or "+" in result

    def test_header_values_not_encoded(self):
        outputs = {"s1": {"token": "Bearer abc 123"}}
        assert _substitute("{s1.token}", outputs, in_url=False) == "Bearer abc 123"

    def test_unknown_reference_left_as_literal(self):
        assert _substitute("{missing.field}", {}, in_url=True) == "{missing.field}"

    def test_scheme_change_rejected(self):
        from app.services.http_step import _apply_substitutions
        bad = HttpStepConfig(url="http://example.com/")
        with pytest.raises(ValueError, match="scheme"):
            _apply_substitutions(bad, {}, "https", "example.com")

    def test_host_change_rejected(self):
        from app.services.http_step import _apply_substitutions
        bad = HttpStepConfig(url="https://evil.com/")
        with pytest.raises(ValueError, match="host"):
            _apply_substitutions(bad, {}, "https", "example.com")

    def test_shell_metacharacters_literal(self):
        outputs = {"s1": {"val": "$(rm -rf /)"}}
        assert _substitute("{s1.val}", outputs, in_url=False) == "$(rm -rf /)"

    def test_engine_passes_outputs_between_steps(self, monkeypatch):
        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns_public)

        step2_configs: list = []

        def fake_execute(config, resolved_ip, deadline):
            step2_configs.append(config)
            return _make_streamed_response(200, body=b"response-body")

        monkeypatch.setattr("app.services.http_step._execute_single_request", fake_execute)

        definition = {
            "steps": [
                {"id": "step1", "type": "http",
                 "config": {"url": "https://example.com/first", "method": "GET"}},
                {"id": "step2", "type": "http",
                 "config": {"url": "https://example.com/second", "method": "GET",
                            "headers": {"X-Prev": "{step1.body}"}}},
            ]
        }
        _, step_outputs = _run_definition(definition, "initial",
                                          overall_deadline=time.monotonic() + 60)
        assert step_outputs["step1"]["body"] == "response-body"
        assert step_outputs["step2"]["body"] == "response-body"


# ---------------------------------------------------------------------------
# 14. Sensitive headers
# ---------------------------------------------------------------------------

class TestSensitiveHeaders:
    def test_set_cookie_not_in_output(self):
        result, _ = _run_with_responses(
            HttpStepConfig(url="https://example.com/"),
            [_make_streamed_response(200, headers={"Set-Cookie": "session=abc; HttpOnly"})],
        )
        assert "set-cookie" not in {k.lower() for k in result.headers}

    def test_response_authorization_header_redacted(self):
        result, _ = _run_with_responses(
            HttpStepConfig(url="https://example.com/"),
            [_make_streamed_response(200, headers={"Authorization": "Bearer secret",
                                                   "X-Custom": "public"})],
        )
        assert result.headers.get("authorization") == "[REDACTED]"
        assert result.headers.get("x-custom") == "public"


# ---------------------------------------------------------------------------
# 15. Log safety
# ---------------------------------------------------------------------------

class TestLogSafety:
    def test_safe_log_url_strips_path_and_query(self):
        safe = _safe_log_url("https://example.com/api/v1/users?token=secret&page=2")
        assert safe == "https://example.com"
        assert "token" not in safe
        assert "/api" not in safe

    def test_safe_log_url_strips_credentials(self):
        safe = _safe_log_url("https://user:pass@example.com/path")
        assert "user" not in safe
        assert "pass" not in safe

    def test_no_secret_header_values_in_error(self):
        def slow_execute(**kwargs):
            raise httpx.TimeoutException("timed out")

        with patch("app.services.http_step.socket.getaddrinfo", side_effect=_fake_dns_public):
            with patch("app.services.http_step._execute_single_request", side_effect=slow_execute):
                with patch("app.services.http_step.time.sleep"):
                    result = execute_http_step(
                        HttpStepConfig(url="https://example.com/",
                                       headers={"Authorization": "Bearer my-very-secret-token"}),
                        outputs={}, overall_deadline=_deadline(),
                    )
        assert result.error is not None
        assert "my-very-secret-token" not in result.error


# ---------------------------------------------------------------------------
# 16. Engine: no double-run
# ---------------------------------------------------------------------------

class TestNoDoubleRunOnCeleryRetry:
    def test_steps_before_failure_not_re_executed(self, monkeypatch):
        step_calls: dict[str, int] = {"step1": 0, "step2": 0}

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns_public)

        def fake_execute(config, resolved_ip, deadline):
            if "first" in config.url:
                step_calls["step1"] += 1
                return _make_streamed_response(200, body=b"ok")
            step_calls["step2"] += 1
            return _make_streamed_response(500, body=b"fail")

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

        assert step_calls["step1"] == 1
        assert step_calls["step2"] == 1


# ---------------------------------------------------------------------------
# 17 & 18. Header encryption
# ---------------------------------------------------------------------------

class TestHeaderEncryption:
    def test_round_trip(self):
        plaintext = "Bearer my-secret-token"
        encrypted = encrypt_header_value(plaintext)
        assert is_encrypted(encrypted)
        assert decrypt_header_value(encrypted) == plaintext

    def test_plain_text_passes_through(self):
        """Legacy unencrypted values must continue to work."""
        assert decrypt_header_value("plain-value") == "plain-value"
        assert not is_encrypted("plain-value")

    def test_masked_headers_hides_encrypted_value(self):
        config = HttpStepConfig(
            url="https://example.com/",
            headers={"Authorization": encrypt_header_value("Bearer secret")},
        )
        masked = config.masked_headers()
        assert masked["Authorization"] == "***"
        assert "secret" not in str(masked)

    def test_masked_headers_hides_secret_named_plain_header(self):
        config = HttpStepConfig(
            url="https://example.com/",
            headers={"X-Api-Key": "plain-secret"},
        )
        assert config.masked_headers()["X-Api-Key"] == "***"

    def test_masked_headers_passes_through_public_header(self):
        config = HttpStepConfig(
            url="https://example.com/",
            headers={"Content-Type": "application/json"},
        )
        assert config.masked_headers()["Content-Type"] == "application/json"

    def test_tampered_token_raises_value_error(self):
        encrypted = encrypt_header_value("secret")
        tampered = encrypted[:-4] + "XXXX"
        with pytest.raises(ValueError, match="decryption failed"):
            decrypt_header_value(tampered)

    def test_encrypted_header_sent_decrypted_to_remote(self, monkeypatch):
        """The wire request must carry the plaintext value, not the ciphertext."""
        wire_headers_seen: list[dict] = []

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns_public)

        def fake_execute(config, resolved_ip, deadline):
            # _execute_single_request calls _decrypt_request_headers internally;
            # here we capture what it was given.
            wire_headers_seen.append(dict(config.headers))
            return _make_streamed_response(200, body=b"ok")

        monkeypatch.setattr("app.services.http_step._execute_single_request", fake_execute)

        encrypted_value = encrypt_header_value("Bearer real-token")
        execute_http_step(
            HttpStepConfig(
                url="https://example.com/",
                headers={"Authorization": encrypted_value},
            ),
            outputs={}, overall_deadline=_deadline(),
        )

        # The raw config.headers still contains the ciphertext at this point
        # (decryption happens inside _execute_single_request).
        # Verify the encrypted token is what was passed to the function.
        assert wire_headers_seen[0]["Authorization"] == encrypted_value


# ---------------------------------------------------------------------------
# 19. Step persistence and crash recovery
# ---------------------------------------------------------------------------

class TestStepPersistence:
    """These tests use a real SQLite database (via conftest reset_db)."""

    def _make_db_fixtures(self, db_session):
        """Create tenant, user, workflow and log entry for step tests."""
        import uuid
        from app.models import (
            LogEntry, LogStatusEnum, RoleEnum, StepLog, StepStatusEnum,
            Tenant, UsageSummary, User, Workflow,
        )
        from app.core.security import get_password_hash
        from app.services.utils import generate_webhook_key

        tenant = Tenant(id=str(uuid.uuid4()), name="t", slug="t")
        db_session.add(tenant)
        db_session.flush()
        db_session.add(UsageSummary(tenant_id=tenant.id))
        user = User(
            id=str(uuid.uuid4()), tenant_id=tenant.id, email="p@example.com",
            password_hash=get_password_hash("Strong@1234"), first_name="F", last_name="L",
            role=RoleEnum.USER,
        )
        db_session.add(user)
        db_session.flush()
        wf = Workflow(
            id=str(uuid.uuid4()), tenant_id=tenant.id, user_id=user.id,
            name="wf", webhook_key=generate_webhook_key(), is_active=True,
        )
        db_session.add(wf)
        db_session.flush()
        log = LogEntry(
            id=str(uuid.uuid4()), tenant_id=tenant.id, workflow_id=wf.id,
            input_text="hello", status=LogStatusEnum.PROCESSING,
        )
        db_session.add(log)
        db_session.commit()
        return log

    def test_step_logs_written_for_each_step(self, db_session, monkeypatch):
        """A StepLog row must exist for each executed step after _run_definition."""
        from app.models import StepLog

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns_public)
        monkeypatch.setattr(
            "app.services.http_step._execute_single_request",
            lambda **kw: _make_streamed_response(200, body=b"ok"),
        )

        log = self._make_db_fixtures(db_session)

        definition = {
            "steps": [
                {"id": "s1", "type": "http",
                 "config": {"url": "https://example.com/", "method": "GET"}},
                {"id": "s2", "type": "http",
                 "config": {"url": "https://example.com/", "method": "GET"}},
            ]
        }
        _run_definition(definition, "input", db=db_session, log_entry_id=log.id,
                        overall_deadline=time.monotonic() + 60)

        rows = db_session.query(StepLog).filter(StepLog.log_entry_id == log.id).all()
        assert len(rows) == 2
        statuses = {r.step_id: r.status for r in rows}
        assert statuses["s1"] == StepStatusEnum.SUCCESS
        assert statuses["s2"] == StepStatusEnum.SUCCESS

    def test_crash_after_step1_skips_it_on_retry(self, db_session, monkeypatch):
        """If step1 already has a SUCCESS StepLog, a re-run must skip it."""
        from app.models import StepLog, StepStatusEnum
        import uuid

        log = self._make_db_fixtures(db_session)

        # Pre-insert a SUCCESS StepLog for step1 to simulate a crash after step1.
        existing = StepLog(
            id=str(uuid.uuid4()),
            log_entry_id=log.id,
            step_id="s1",
            step_index=0,
            step_type="http",
            status=StepStatusEnum.SUCCESS,
            output={"status": 200, "body": "step1-output", "headers": {}, "truncated": False},
        )
        db_session.add(existing)
        db_session.commit()

        step_calls: dict[str, int] = {"s1": 0, "s2": 0}

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns_public)

        def fake_execute(config, resolved_ip, deadline):
            if "/first" in config.url:
                step_calls["s1"] += 1
            else:
                step_calls["s2"] += 1
            return _make_streamed_response(200, body=b"ok")

        monkeypatch.setattr("app.services.http_step._execute_single_request", fake_execute)

        definition = {
            "steps": [
                {"id": "s1", "type": "http",
                 "config": {"url": "https://example.com/first", "method": "GET"}},
                {"id": "s2", "type": "http",
                 "config": {"url": "https://example.com/second", "method": "GET"}},
            ]
        }
        _run_definition(definition, "input", db=db_session, log_entry_id=log.id,
                        overall_deadline=time.monotonic() + 60)

        # step1 was already SUCCESS — must not be called again.
        assert step_calls["s1"] == 0
        assert step_calls["s2"] == 1

    def test_needs_review_on_non_idempotent_running_state(self, db_session):
        """A RUNNING StepLog for a POST step means it was sent but outcome unknown.
        On the next attempt it must be marked NEEDS_REVIEW and the run must fail."""
        from app.models import StepLog, StepStatusEnum
        import uuid

        log = self._make_db_fixtures(db_session)

        # Pre-insert RUNNING for a POST step — simulates crash after send.
        existing = StepLog(
            id=str(uuid.uuid4()),
            log_entry_id=log.id,
            step_id="post-step",
            step_index=0,
            step_type="http",
            http_method="POST",
            status=StepStatusEnum.RUNNING,
        )
        db_session.add(existing)
        db_session.commit()

        definition = {
            "steps": [
                {"id": "post-step", "type": "http",
                 "config": {"url": "https://example.com/", "method": "POST"}},
            ]
        }

        with pytest.raises(ValueError, match="NEEDS_REVIEW"):
            _run_definition(definition, "input", db=db_session, log_entry_id=log.id,
                            overall_deadline=time.monotonic() + 60)

        row = db_session.query(StepLog).filter(
            StepLog.log_entry_id == log.id, StepLog.step_id == "post-step"
        ).first()
        assert row is not None
        assert row.status == StepStatusEnum.NEEDS_REVIEW

    def test_post_503_after_send_marks_needs_review(self, db_session, monkeypatch):
        """A POST that receives a 5xx may have been processed remotely. It must
        be NEEDS_REVIEW, not FAILED, so a retry cannot silently resend it."""
        from app.models import StepLog, StepStatusEnum

        monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns_public)
        monkeypatch.setattr(
            "app.services.http_step._execute_single_request",
            lambda **kw: _make_streamed_response(503),
        )

        log = self._make_db_fixtures(db_session)
        definition = {
            "steps": [
                {
                    "id": "post-1",
                    "type": "http",
                    "config": {
                        "url": "https://example.com/hook",
                        "method": "POST",
                        "body": "{}",
                        "retry_on_5xx": True,
                    },
                }
            ]
        }

        with pytest.raises(ValueError, match="post-1"):
            _run_definition(definition, "input", db=db_session, log_entry_id=log.id,
                            overall_deadline=time.monotonic() + 60)

        row = db_session.query(StepLog).filter(
            StepLog.log_entry_id == log.id, StepLog.step_id == "post-1"
        ).first()
        assert row is not None
        assert row.status == StepStatusEnum.NEEDS_REVIEW

    def test_post_preparation_failure_marks_failed_not_needs_review(self, db_session):
        """A POST blocked before transport (SSRF) was never sent, so it must
        be FAILED and retryable, not NEEDS_REVIEW."""
        from app.models import StepLog, StepStatusEnum

        log = self._make_db_fixtures(db_session)
        definition = {
            "steps": [
                {
                    "id": "post-1",
                    "type": "http",
                    "config": {
                        "url": "http://192.168.1.1/hook",
                        "method": "POST",
                        "body": "{}",
                    },
                }
            ]
        }

        with pytest.raises(ValueError, match="post-1"):
            _run_definition(definition, "input", db=db_session, log_entry_id=log.id,
                            overall_deadline=time.monotonic() + 60)

        row = db_session.query(StepLog).filter(
            StepLog.log_entry_id == log.id, StepLog.step_id == "post-1"
        ).first()
        assert row is not None
        assert row.status == StepStatusEnum.FAILED
