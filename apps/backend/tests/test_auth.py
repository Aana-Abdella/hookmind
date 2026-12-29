
def register_payload(email: str) -> dict:
    return {
        "email": email,
        "password": "Strong@1234",
        "firstName": "Test",
        "lastName": "User",
    }


def test_register_login_refresh_and_me(client):
    register_response = client.post("/api/auth/register", json=register_payload("user1@example.com"))
    assert register_response.status_code == 200
    register_json = register_response.json()
    assert register_json["success"] is True
    assert register_json["data"]["accessToken"]

    login_response = client.post(
        "/api/auth/login",
        json={"email": "user1@example.com", "password": "Strong@1234"},
    )
    assert login_response.status_code == 200
    login_json = login_response.json()
    access_token = login_json["data"]["accessToken"]

    me_response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["data"]["user"]["email"] == "user1@example.com"

    refresh_response = client.post("/api/auth/refresh")
    assert refresh_response.status_code == 200
    assert refresh_response.json()["data"]["accessToken"]


def test_password_strength_validation(client):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "weak@example.com",
            "password": "weakpass",
            "firstName": "Weak",
            "lastName": "Pass",
        },
    )
    assert response.status_code == 422


# --- Bootstrap idempotency and security tests ---

def test_bootstrap_is_idempotent(db_session):
    """Calling issue_admin_bootstrap twice must not raise or duplicate rows."""
    from app.models import Tenant, User
    from app.services.auth_service import AuthService

    svc = AuthService(db_session)

    # First call — creates tenant + user.
    svc.issue_admin_bootstrap()
    admin_count = db_session.query(User).filter(User.email == svc.settings.admin_seed_email).count()
    tenant_count = db_session.query(Tenant).filter(Tenant.slug == "platform-admin").count()
    assert admin_count == 1
    assert tenant_count == 1

    # Second call — must be a no-op, no unique-constraint error.
    svc.issue_admin_bootstrap()
    assert db_session.query(User).filter(User.email == svc.settings.admin_seed_email).count() == 1
    assert db_session.query(Tenant).filter(Tenant.slug == "platform-admin").count() == 1


def test_bootstrap_survives_orphaned_tenant(db_session):
    """If the platform-admin tenant exists but the user row does not,
    startup must reuse the existing tenant and create only the missing user."""
    from app.models import Tenant, UsageSummary, User
    from app.services.auth_service import AuthService

    svc = AuthService(db_session)

    # Simulate the failure scenario: tenant exists, user does not.
    orphan = Tenant(name="Platform Admin", slug="platform-admin")
    db_session.add(orphan)
    db_session.flush()
    db_session.add(UsageSummary(tenant_id=orphan.id))
    db_session.commit()

    # Must complete without raising.
    svc.issue_admin_bootstrap()

    admin = db_session.query(User).filter(User.email == svc.settings.admin_seed_email).first()
    assert admin is not None
    assert admin.tenant_id == orphan.id  # reused the existing tenant

    tenant_count = db_session.query(Tenant).filter(Tenant.slug == "platform-admin").count()
    assert tenant_count == 1  # no duplicate tenant was created


def test_register_cannot_produce_admin_role(client):
    """The public register endpoint must never grant ADMIN role."""
    resp = client.post("/api/auth/register", json=register_payload("attacker@example.com"))
    assert resp.status_code == 200
    token = resp.json()["data"]["accessToken"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["data"]["user"]["role"] == "USER"
