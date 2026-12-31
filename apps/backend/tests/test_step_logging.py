import json
import logging
import time

import httpx
import pytest

from app.models import LogEntry, Workflow
from app.services.http_step import _make_streamed_response
from app.services.webhook_auth import compute_webhook_signature
from app.worker.tasks import process_log_task

SECRET_HEADER = "Bearer super-secret-header"
SECRET_QUERY = "super-secret-query"
SECRET_RESPONSE_HEADER = "super-secret-response"
SECRET_BODY = "super-secret-body"


def register_and_login(client, email: str) -> str:
    client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Strong@1234",
            "firstName": "Logging",
            "lastName": "User",
        },
    )
    login = client.post("/api/auth/login", json={"email": email, "password": "Strong@1234"})
    return login.json()["data"]["accessToken"]


def _fake_dns(host, *args, **kwargs):
    return [(2, 1, 0, "", ("93.184.216.34", 0))]


def _run_http_execution(client, db_session, monkeypatch, *, response_mode: str):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr("app.services.http_step.socket.getaddrinfo", _fake_dns)
    if response_mode == "error":
        def raise_request(**kwargs):
            raise httpx.ConnectError(f"connect failed for {kwargs['config'].url}")
        monkeypatch.setattr("app.services.http_step._execute_single_request", raise_request)
    else:
        def fail_response(**kwargs):
            return _streamed_response(
                500,
                body=SECRET_BODY,
                headers={"X-Secret-Response": SECRET_RESPONSE_HEADER},
            )
        monkeypatch.setattr("app.services.http_step._execute_single_request", fail_response)

    monkeypatch.setattr("app.worker.tasks.process_log_task.delay", lambda _id: None)

    definition = {
        "trigger": {"type": "webhook", "config": {}},
        "steps": [
            {
                "id": "http-1",
                "type": "http",
                "config": {
                    "method": "POST",
                    "url": f"https://example.com/hook?token={SECRET_QUERY}",
                    "headers": {"Authorization": SECRET_HEADER},
                    "body": "{}",
                },
            }
        ],
    }
    token = register_and_login(client, f"logging-{response_mode}@example.com")
    created = client.post(
        "/api/workflows",
        json={"name": "Logging Flow", "definition": definition},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert created.status_code == 200, created.text
    workflow = created.json()["data"]

    body = json.dumps({"text": "secret input"}).encode()
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": f"v1={compute_webhook_signature(workflow['webhookSecret'], timestamp, body)}",
        "X-Flowforge-Event-Id": f"evt-log-{response_mode}",
    }
    triggered = client.post(
        f"/api/webhook/{workflow['webhookKey']}",
        content=body,
        headers=headers,
    )
    assert triggered.status_code == 200, triggered.text
    job_id = triggered.json()["data"]["jobId"]

    process_log_task.apply(args=[job_id]).get()
    db_session.expire_all()
    return token, job_id


def _streamed_response(status_code, *, body=b"", headers=None):
    return _make_streamed_response(status_code, body=body, headers=headers or {})


def test_step_logs_redact_url_secrets_and_expose_metadata_with_monkeypatch(
    client, db_session, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    token, job_id = _run_http_execution(client, db_session, monkeypatch, response_mode="error")

    detail = client.get(
        f"/api/executions/{job_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["status"] == "FAILED"
    assert len(data["steps"]) == 1
    step = data["steps"][0]
    assert step["stepId"] == "http-1"
    assert step["status"] == "NEEDS_REVIEW"
    assert step["durationMs"] is not None
    assert "output" not in step
    assert step["errorMessage"] is not None
    for secret in (SECRET_HEADER, SECRET_QUERY, SECRET_RESPONSE_HEADER, SECRET_BODY):
        assert secret not in json.dumps(step)
        assert secret not in json.dumps(data)
    assert "workflow_step_start" in caplog.text
    assert "workflow_step_finish" in caplog.text
    for secret in (SECRET_HEADER, SECRET_QUERY, SECRET_RESPONSE_HEADER, SECRET_BODY):
        assert secret not in caplog.text


def test_step_logs_do_not_expose_response_body_or_headers(
    client, db_session, monkeypatch, caplog
):
    caplog.set_level(logging.INFO)
    token, job_id = _run_http_execution(client, db_session, monkeypatch, response_mode="response")

    detail = client.get(
        f"/api/executions/{job_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["status"] == "FAILED"
    step = data["steps"][0]
    assert step["status"] == "NEEDS_REVIEW"
    assert step["hasOutput"] is False
    assert "output" not in step
    for secret in (SECRET_HEADER, SECRET_QUERY, SECRET_RESPONSE_HEADER, SECRET_BODY):
        assert secret not in json.dumps(step)
        assert secret not in json.dumps(data)
    for secret in (SECRET_HEADER, SECRET_QUERY, SECRET_RESPONSE_HEADER, SECRET_BODY):
        assert secret not in caplog.text