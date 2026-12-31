import json
import time

from app.api.webhook import settings
from app.models import LogEntry, Workflow
from app.services.webhook_auth import compute_webhook_signature


def register_and_login(client, email: str) -> str:
    client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Strong@1234",
            "firstName": "Webhook",
            "lastName": "Security",
        },
    )
    login = client.post("/api/auth/login", json={"email": email, "password": "Strong@1234"})
    return login.json()["data"]["accessToken"]


def _workflow(client, token: str, name: str = "Secure Flow") -> dict:
    response = client.post(
        "/api/workflows",
        json={"name": name},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _post(
    client,
    workflow: dict,
    payload: dict,
    *,
    secret: str,
    event_id: str | None = "evt-1",
    timestamp: str | None = None,
    signature: str | None = None,
    body: bytes | None = None,
):
    raw = body if body is not None else json.dumps(payload).encode()
    timestamp = timestamp or str(int(time.time()))
    if signature is None:
        signature = f"v1={compute_webhook_signature(secret, timestamp, raw)}"
    headers = {
        "Content-Type": "application/json",
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": signature,
    }
    if event_id is not None:
        headers["X-Flowforge-Event-Id"] = event_id
    return client.post(f"/api/webhook/{workflow['webhookKey']}", content=raw, headers=headers)


def _log_count(db_session, workflow_id: str) -> int:
    return (
        db_session.query(LogEntry)
        .filter(LogEntry.workflow_id == workflow_id)
        .count()
    )


def test_valid_signed_webhook_enqueues_once(client, db_session, monkeypatch):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr(process_log_task, "delay", lambda log_id: None)
    token = register_and_login(client, "secure-valid@example.com")
    workflow = _workflow(client, token)

    response = _post(
        client,
        workflow,
        {"text": "hello from a signed request"},
        secret=workflow["webhookSecret"],
        event_id="evt-valid-1",
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["duplicate"] is False
    assert data["status"] == "PENDING"
    assert _log_count(db_session, workflow["id"]) == 1


def test_forged_signature_is_rejected(client, db_session):
    token = register_and_login(client, "secure-forged@example.com")
    workflow = _workflow(client, token)

    response = _post(
        client,
        workflow,
        {"text": "forged"},
        secret="not-the-secret",
        event_id="evt-forged",
        signature="v1=" + "0" * 64,
    )
    assert response.status_code == 401
    assert _log_count(db_session, workflow["id"]) == 0


def test_missing_signature_headers_is_rejected(client, db_session):
    token = register_and_login(client, "secure-missing-sig@example.com")
    workflow = _workflow(client, token)
    body = json.dumps({"text": "no signature"}).encode()
    response = client.post(
        f"/api/webhook/{workflow['webhookKey']}",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Flowforge-Event-Id": "evt-no-sig",
        },
    )
    assert response.status_code == 401
    assert _log_count(db_session, workflow["id"]) == 0


def test_stale_and_future_timestamps_are_rejected(client, db_session):
    token = register_and_login(client, "secure-clock@example.com")
    workflow = _workflow(client, token)

    stale = _post(
        client,
        workflow,
        {"text": "stale"},
        secret=workflow["webhookSecret"],
        event_id="evt-stale",
        timestamp=str(int(time.time()) - 301),
    )
    assert stale.status_code == 401

    future = _post(
        client,
        workflow,
        {"text": "future"},
        secret=workflow["webhookSecret"],
        event_id="evt-future",
        timestamp=str(int(time.time()) + 301),
    )
    assert future.status_code == 401
    assert _log_count(db_session, workflow["id"]) == 0


def test_tampered_body_with_valid_signature_is_rejected(client, db_session, monkeypatch):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr(process_log_task, "delay", lambda log_id: None)
    token = register_and_login(client, "secure-tamper@example.com")
    workflow = _workflow(client, token)

    timestamp = str(int(time.time()))
    original_body = json.dumps({"text": "original"}).encode()
    original_signature = f"v1={compute_webhook_signature(workflow['webhookSecret'], timestamp, original_body)}"
    first = _post(
        client,
        workflow,
        {"text": "original"},
        secret=workflow["webhookSecret"],
        event_id="evt-tamper",
        timestamp=timestamp,
        signature=original_signature,
        body=original_body,
    )
    assert first.status_code == 200

    tampered_body = json.dumps({"text": "tampered"}).encode()
    tampered = _post(
        client,
        workflow,
        {"text": "tampered"},
        secret=workflow["webhookSecret"],
        event_id="evt-tamper-2",
        timestamp=timestamp,
        signature=original_signature,
        body=tampered_body,
    )
    assert tampered.status_code == 401
    assert _log_count(db_session, workflow["id"]) == 1


def test_missing_event_id_is_rejected(client, db_session):
    token = register_and_login(client, "secure-no-event@example.com")
    workflow = _workflow(client, token)

    response = _post(
        client,
        workflow,
        {"text": "no event id"},
        secret=workflow["webhookSecret"],
        event_id=None,
    )
    assert response.status_code == 400
    assert _log_count(db_session, workflow["id"]) == 0


def test_same_event_id_runs_only_once(client, db_session, monkeypatch):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr(process_log_task, "delay", lambda log_id: None)
    token = register_and_login(client, "secure-dedupe@example.com")
    workflow = _workflow(client, token)
    payload = {"text": "dedupe me"}

    first = _post(
        client,
        workflow,
        payload,
        secret=workflow["webhookSecret"],
        event_id="evt-dedupe",
    )
    second = _post(
        client,
        workflow,
        payload,
        secret=workflow["webhookSecret"],
        event_id="evt-dedupe",
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["data"]["duplicate"] is True
    assert second.json()["data"]["jobId"] == first.json()["data"]["jobId"]
    assert _log_count(db_session, workflow["id"]) == 1


def test_same_body_with_new_event_id_is_a_distinct_event(client, db_session, monkeypatch):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr(process_log_task, "delay", lambda log_id: None)
    token = register_and_login(client, "secure-distinct@example.com")
    workflow = _workflow(client, token)
    payload = {"text": "same body"}

    first = _post(
        client,
        workflow,
        payload,
        secret=workflow["webhookSecret"],
        event_id="evt-distinct-1",
    )
    second = _post(
        client,
        workflow,
        payload,
        secret=workflow["webhookSecret"],
        event_id="evt-distinct-2",
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["data"]["duplicate"] is False
    assert _log_count(db_session, workflow["id"]) == 2


def test_invalid_event_id_is_rejected(client, db_session):
    token = register_and_login(client, "secure-bad-event@example.com")
    workflow = _workflow(client, token)

    response = _post(
        client,
        workflow,
        {"text": "bad event id"},
        secret=workflow["webhookSecret"],
        event_id="bad\nevent",
    )
    assert response.status_code == 400
    assert _log_count(db_session, workflow["id"]) == 0


def test_workflow_without_signing_secret_is_rejected(client, db_session):
    token = register_and_login(client, "secure-nosecret@example.com")
    workflow = _workflow(client, token)
    db_session.query(Workflow).filter(Workflow.id == workflow["id"]).update({"webhook_secret": None})
    db_session.commit()

    response = _post(
        client,
        workflow,
        {"text": "no secret"},
        secret=workflow["webhookSecret"],
        event_id="evt-no-secret",
    )
    assert response.status_code == 401
    assert _log_count(db_session, workflow["id"]) == 0


def test_malformed_json_with_valid_signature_is_rejected(client, db_session):
    token = register_and_login(client, "secure-bad-json@example.com")
    workflow = _workflow(client, token)

    response = _post(
        client,
        workflow,
        {},
        secret=workflow["webhookSecret"],
        event_id="evt-bad-json",
        body=b"{not json",
    )
    assert response.status_code == 422
    assert _log_count(db_session, workflow["id"]) == 0


def test_oversized_body_is_rejected(client, db_session, monkeypatch):
    token = register_and_login(client, "secure-large@example.com")
    workflow = _workflow(client, token)
    monkeypatch.setattr(settings, "webhook_max_body_bytes", 1024)

    response = _post(
        client,
        workflow,
        {"text": "x" * 2048},
        secret=workflow["webhookSecret"],
        event_id="evt-large",
    )
    assert response.status_code == 413
    assert _log_count(db_session, workflow["id"]) == 0


def test_rate_limit_returns_429(client, db_session):
    token = register_and_login(client, "secure-ratelimit@example.com")
    workflow = _workflow(client, token)

    statuses = []
    for index in range(61):
        response = _post(
            client,
            workflow,
            {"text": f"spam {index}"},
            secret="wrong-secret",
            event_id=f"evt-spam-{index}",
            signature="v1=" + "0" * 64,
        )
        statuses.append(response.status_code)

    assert all(status == 401 for status in statuses[:60])
    assert statuses[60] == 429
    assert _log_count(db_session, workflow["id"]) == 0


def test_alias_endpoint_also_requires_signature(client, db_session, monkeypatch):
    from app.worker.tasks import process_log_task

    monkeypatch.setattr(process_log_task, "delay", lambda log_id: None)
    token = register_and_login(client, "secure-alias@example.com")
    workflow = _workflow(client, token, "Alias Flow")

    raw = json.dumps({"text": "alias"}).encode()
    timestamp = str(int(time.time()))
    headers = {
        "Content-Type": "application/json",
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": f"v1={compute_webhook_signature(workflow['webhookSecret'], timestamp, raw)}",
        "X-Flowforge-Event-Id": "evt-alias",
    }
    response = client.post(
        f"/api/workflows/webhook/{workflow['webhookKey']}",
        content=raw,
        headers=headers,
    )
    assert response.status_code == 200
    assert _log_count(db_session, workflow["id"]) == 1