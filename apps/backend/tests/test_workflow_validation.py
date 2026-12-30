import json
import time

from app.models import LogEntry, StepLog, Workflow
from app.services.webhook_auth import compute_webhook_signature
from app.worker.tasks import process_log_task


def register_and_login(client, email: str) -> str:
    client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Strong@1234",
            "firstName": "Validator",
            "lastName": "User",
        },
    )
    login = client.post("/api/auth/login", json={"email": email, "password": "Strong@1234"})
    return login.json()["data"]["accessToken"]


def _definition(steps: list[dict], *, trigger_config: dict | None = None) -> dict:
    return {
        "trigger": {"type": "webhook", "config": trigger_config or {}},
        "steps": steps,
    }


def _http(step_id: str, url: str, method: str = "GET", **config) -> dict:
    step = {"id": step_id, "type": "http", "config": {"method": method, "url": url}}
    step["config"].update(config)
    return step


def _create(client, token: str, definition: dict) -> dict:
    response = client.post(
        "/api/workflows",
        json={"name": "Validation Flow", "definition": definition},
        headers={"Authorization": f"Bearer {token}"},
    )
    return response


def test_valid_workflow_with_step_reference_is_accepted(client):
    token = register_and_login(client, "valid-ref@example.com")
    definition = _definition(
        [
            _http("fetch", "https://example.com/items"),
            _http(
                "use",
                "https://example.com/use/{fetch.body}",
                method="POST",
                body="{}",
            ),
        ]
    )
    response = _create(client, token, definition)
    assert response.status_code == 200, response.text


def test_unknown_top_level_key_is_rejected(client):
    token = register_and_login(client, "invalid-extra@example.com")
    definition = _definition([{"id": "ai-1", "type": "ai", "operation": "summarize"}])
    definition["legacy_action"] = "summarize"
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_unknown_trigger_config_key_is_rejected(client):
    token = register_and_login(client, "invalid-trigger@example.com")
    definition = _definition(
        [{"id": "ai-1", "type": "ai", "operation": "summarize"}],
        trigger_config={"authentication": "none"},
    )
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_unknown_step_type_is_rejected(client):
    token = register_and_login(client, "invalid-type@example.com")
    definition = _definition([{"id": "db-1", "type": "database", "config": {}}])
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_unsupported_ai_operation_is_rejected(client):
    token = register_and_login(client, "invalid-ai@example.com")
    definition = _definition([{"id": "ai-1", "type": "ai", "operation": "extract"}])
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_duplicate_step_ids_are_rejected(client):
    token = register_and_login(client, "invalid-duplicate@example.com")
    definition = _definition(
        [
            {"id": "same", "type": "ai", "operation": "summarize"},
            {"id": "same", "type": "ai", "operation": "summarize"},
        ]
    )
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_step_count_bounds_are_enforced(client):
    token = register_and_login(client, "invalid-count@example.com")
    assert _create(client, token, _definition([])).status_code == 422
    too_many = _definition(
        [{"id": f"step-{index}", "type": "ai", "operation": "summarize"} for index in range(21)]
    )
    assert _create(client, token, too_many).status_code == 422


def test_body_on_get_is_rejected(client):
    token = register_and_login(client, "invalid-body@example.com")
    definition = _definition([_http("get-1", "https://example.com", method="GET", body="{}")])
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_unknown_http_config_key_is_rejected(client):
    token = register_and_login(client, "invalid-http-config@example.com")
    definition = _definition(
        [_http("get-1", "https://example.com", timeout_ms=5)]
    )
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_undefined_step_reference_is_rejected(client):
    token = register_and_login(client, "invalid-ref@example.com")
    definition = _definition([_http("http-1", "https://example.com/{missing.id}")])
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_forward_step_reference_is_rejected(client):
    token = register_and_login(client, "invalid-forward@example.com")
    definition = _definition(
        [
            _http("use-later", "https://example.com/use/{later.body}", method="POST", body="{}"),
            _http("later", "https://example.com/later"),
        ]
    )
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_unknown_output_field_is_rejected(client):
    token = register_and_login(client, "invalid-field@example.com")
    definition = _definition(
        [
            _http("first", "https://example.com/first"),
            _http("second", "https://example.com/use/{first.missing}", method="POST", body="{}"),
        ]
    )
    response = _create(client, token, definition)
    assert response.status_code == 422


def test_worker_rejects_invalid_stored_definition(client, db_session, monkeypatch):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr("app.worker.tasks.process_log_task.delay", lambda _id: None)
    token = register_and_login(client, "worker-invalid@example.com")
    created = _create(
        client,
        token,
        _definition([{"id": "ai-1", "type": "ai", "operation": "summarize"}]),
    )
    assert created.status_code == 200, created.text
    workflow = created.json()["data"]

    db_session.query(Workflow).filter(Workflow.id == workflow["id"]).update(
        {"definition": _definition([{"id": "db-1", "type": "database", "config": {}}])}
    )
    db_session.commit()

    body = json.dumps({"text": "run me"}).encode()
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": f"v1={compute_webhook_signature(workflow['webhookSecret'], timestamp, body)}",
        "X-Flowforge-Event-Id": "evt-invalid-worker",
    }
    triggered = client.post(
        f"/api/webhook/{workflow['webhookKey']}",
        content=body,
        headers=headers,
    )
    assert triggered.status_code == 200, triggered.text
    job_id = triggered.json()["data"]["jobId"]

    process_log_task.apply(args=[job_id]).get()

    log = db_session.query(LogEntry).filter(LogEntry.id == job_id).first()
    assert log is not None
    assert log.status.value == "FAILED"
    assert log.error_message and "Invalid workflow definition" in log.error_message
    assert db_session.query(StepLog).filter(StepLog.log_entry_id == job_id).count() == 0