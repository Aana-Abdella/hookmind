
import json
import time

from app.services.webhook_auth import compute_webhook_signature


def register_and_login(client, email: str):
    client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Strong@1234",
            "firstName": "Webhook",
            "lastName": "User",
        },
    )
    login = client.post("/api/auth/login", json={"email": email, "password": "Strong@1234"})
    return login.json()["data"]["accessToken"]


def _signed_headers(secret: str, body: bytes, event_id: str) -> dict[str, str]:
    timestamp = str(int(time.time()))
    return {
        "Content-Type": "application/json",
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": f"v1={compute_webhook_signature(secret, timestamp, body)}",
        "X-Flowforge-Event-Id": event_id,
    }


def test_webhook_validation_and_enqueue(client, monkeypatch):
    token = register_and_login(client, "hook@example.com")

    workflow_resp = client.post(
        "/api/workflows",
        json={"name": "Webhook Flow"},
        headers={"Authorization": f"Bearer {token}"},
    )
    workflow = workflow_resp.json()["data"]
    workflow_key = workflow["webhookKey"]
    secret = workflow["webhookSecret"]

    from app.worker.tasks import process_log_task

    monkeypatch.setattr(process_log_task, "delay", lambda log_id: None)

    invalid_body = b"{}"
    invalid = client.post(
        f"/api/webhook/{workflow_key}",
        content=invalid_body,
        headers=_signed_headers(secret, invalid_body, "evt-invalid"),
    )
    assert invalid.status_code == 422

    valid_body = json.dumps(
        {"text": "This is a very long paragraph that should be summarized by the worker."}
    ).encode()
    valid = client.post(
        f"/api/webhook/{workflow_key}",
        content=valid_body,
        headers=_signed_headers(secret, valid_body, "evt-valid"),
    )
    assert valid.status_code == 200
    assert valid.json()["data"]["status"] == "PENDING"
    assert valid.json()["data"]["duplicate"] is False


def test_protected_route_requires_token(client):
    response = client.get("/api/workflows")
    assert response.status_code == 401
