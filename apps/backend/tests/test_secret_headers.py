from app.models import Workflow
from app.services.header_crypto import decrypt_header_value


def register_and_login(client, email: str) -> str:
    client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Strong@1234",
            "firstName": "Secret",
            "lastName": "User",
        },
    )
    login = client.post("/api/auth/login", json={"email": email, "password": "Strong@1234"})
    return login.json()["data"]["accessToken"]


def _definition(secret: str) -> dict:
    return {
        "trigger": {"type": "webhook", "config": {}},
        "steps": [
            {
                "id": "http-1",
                "type": "http",
                "config": {
                    "method": "POST",
                    "url": "https://example.com/hook",
                    "headers": {
                        "Content-Type": "application/json",
                        "Authorization": secret,
                    },
                    "body": "{}",
                },
            }
        ],
    }


def _create(client, token: str, secret: str) -> dict:
    response = client.post(
        "/api/workflows",
        json={"name": "Secret headers", "definition": _definition(secret)},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_secret_header_encrypted_at_rest_and_masked_in_response(client, db_session):
    token = register_and_login(client, "secrets@example.com")
    plain = "Bearer plain-text-secret"
    workflow = _create(client, token, plain)

    headers = workflow["definition"]["steps"][0]["config"]["headers"]
    assert headers["Authorization"] == "***"
    assert headers["Content-Type"] == "application/json"
    assert workflow["webhookSecretConfigured"] is True
    assert workflow["webhookSecret"]

    row = db_session.query(Workflow).filter(Workflow.id == workflow["id"]).first()
    stored = row.definition["steps"][0]["config"]["headers"]["Authorization"]
    assert stored.startswith("fernet:")
    assert decrypt_header_value(stored) == plain


def test_secret_header_is_masked_on_read_and_not_returned(client, db_session):
    token = register_and_login(client, "secrets-read@example.com")
    workflow = _create(client, token, "Bearer read-secret")

    fetched = client.get(
        f"/api/workflows/{workflow['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert fetched.status_code == 200
    data = fetched.json()["data"]
    assert data["definition"]["steps"][0]["config"]["headers"]["Authorization"] == "***"
    assert "webhookSecret" not in data
    assert data["webhookSecretConfigured"] is True


def test_secret_header_reencrypted_on_update(client, db_session):
    token = register_and_login(client, "secrets-update@example.com")
    workflow = _create(client, token, "Bearer old-secret")

    updated_definition = _definition("Bearer new-secret")
    updated = client.patch(
        f"/api/workflows/{workflow['id']}",
        json={"definition": updated_definition},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["definition"]["steps"][0]["config"]["headers"]["Authorization"] == "***"

    row = db_session.query(Workflow).filter(Workflow.id == workflow["id"]).first()
    stored = row.definition["steps"][0]["config"]["headers"]["Authorization"]
    assert decrypt_header_value(stored) == "Bearer new-secret"


def test_webhook_secret_rotation_returns_value_once(client, db_session):
    token = register_and_login(client, "secrets-rotate@example.com")
    workflow = _create(client, token, "Bearer rotate-secret")

    rotated = client.post(
        f"/api/workflows/{workflow['id']}/webhook-secret/rotate",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert rotated.status_code == 200, rotated.text
    new_secret = rotated.json()["data"]["webhookSecret"]
    assert new_secret and new_secret != workflow["webhookSecret"]

    fetched = client.get(
        f"/api/workflows/{workflow['id']}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert "webhookSecret" not in fetched.json()["data"]