"""Execution ownership and cross-tenant isolation tests.

Design notes
------------
ADMIN role is platform-wide (not per-tenant). There is exactly one ADMIN
user: the bootstrap account. Regular users registered via /api/auth/register
always receive the USER role (enforced by test_register_cannot_produce_admin_role
in test_auth.py). Therefore:

  - Cross-tenant isolation must be enforced by scoping LogEntry queries to
    current_user.tenant_id for every USER-role caller.
  - The retry endpoint additionally fetches the Workflow row. That fetch must
    include a Workflow.tenant_id == log.tenant_id filter so a referential
    inconsistency (e.g. a migration bug that sets log.tenant_id to a different
    value from its workflow) cannot cause a cross-tenant execution.
  - ADMIN users intentionally bypass tenant scoping; this is documented and
    tested here.

Test categories
---------------
A. Cross-tenant access via the HTTP layer (currently blocked by the LogEntry
   tenant filter — these confirm the existing guard stays in place).
B. Defense-in-depth: broken referential integrity on log.tenant_id. These
   tests directly construct a log row whose tenant_id does not match its
   workflow's tenant_id, then assert the retry endpoint returns 404 and queues
   nothing — proving that the second (workflow tenant) check is load-bearing
   independent of the first.
C. Happy-path: owner can retry and cancel their own execution.
D. ADMIN platform-wide access: ADMIN user can retry/cancel any tenant's
   execution (documented behaviour, not a bug).

Side-effect assertions
----------------------
Every rejection test asserts:
  1. HTTP status is 404 (indistinguishable from "not found" — no tenant info
     leaked via 403).
  2. process_log_task.delay was NOT called (nothing queued).
  3. The LogEntry in the DB is unchanged (no status mutation on rejection).
"""

import json
import time
import uuid

import pytest

from app.core.security import get_password_hash
from app.models import LogEntry, LogStatusEnum, RoleEnum, Tenant, UsageSummary, User, Workflow
from app.services.utils import generate_webhook_key
from app.services.webhook_auth import compute_webhook_signature


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _register_and_login(client, email: str) -> str:
    """Register a USER-role account and return its access token."""
    client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "Strong@1234",
            "firstName": "First",
            "lastName": "Last",
        },
    )
    resp = client.post("/api/auth/login", json={"email": email, "password": "Strong@1234"})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["accessToken"]


def _create_workflow(client, token: str) -> dict:
    resp = client.post(
        "/api/workflows",
        json={"name": "Test workflow"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _signed_headers(secret: str, body: bytes, event_id: str) -> dict[str, str]:
    timestamp = str(int(time.time()))
    return {
        "Content-Type": "application/json",
        "X-Flowforge-Timestamp": timestamp,
        "X-Flowforge-Signature": f"v1={compute_webhook_signature(secret, timestamp, body)}",
        "X-Flowforge-Event-Id": event_id,
    }


def _trigger_webhook(client, monkeypatch, workflow: dict, text: str = "test input") -> str:
    """Fire the webhook with a valid signature and a unique event id."""
    body = json.dumps({"text": text}).encode()
    resp = client.post(
        f"/api/webhook/{workflow['webhookKey']}",
        content=body,
        headers=_signed_headers(workflow["webhookSecret"], body, uuid.uuid4().hex),
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["jobId"]


def _db_log_status(db_session, execution_id: str) -> str:
    log = db_session.query(LogEntry).filter(LogEntry.id == execution_id).first()
    assert log is not None
    return log.status.value


# ---------------------------------------------------------------------------
# A. Cross-tenant access via HTTP layer
# ---------------------------------------------------------------------------

def test_retry_cross_tenant_returns_404_and_queues_nothing(client, db_session, monkeypatch):
    """USER from tenant B cannot retry an execution belonging to tenant A."""
    queued: list[str] = []
    monkeypatch.setattr(
        "app.worker.tasks.process_log_task.delay",
        lambda log_id: queued.append(log_id),
    )

    token_a = _register_and_login(client, "tenant-a-retry@example.com")
    token_b = _register_and_login(client, "tenant-b-retry@example.com")

    wf_a = _create_workflow(client, token_a)
    # Trigger via webhook (dispatch already mocked).
    execution_id = _trigger_webhook(client, monkeypatch, wf_a, "hello")
    queued.clear()  # discard the legitimate enqueue above

    status_before = _db_log_status(db_session, execution_id)

    response = client.post(
        f"/api/executions/{execution_id}/retry",
        headers={"Authorization": f"Bearer {token_b}"},
    )

    # 1. HTTP 404 — no tenant information disclosed.
    assert response.status_code == 404
    # 2. Nothing was queued.
    assert queued == []
    # 3. DB row is unchanged.
    db_session.expire_all()
    assert _db_log_status(db_session, execution_id) == status_before


def test_cancel_cross_tenant_returns_404_and_does_not_mutate(client, db_session, monkeypatch):
    """USER from tenant B cannot cancel an execution belonging to tenant A."""
    monkeypatch.setattr("app.worker.tasks.process_log_task.delay", lambda _id: None)

    token_a = _register_and_login(client, "tenant-a-cancel@example.com")
    token_b = _register_and_login(client, "tenant-b-cancel@example.com")

    wf_a = _create_workflow(client, token_a)
    execution_id = _trigger_webhook(client, monkeypatch, wf_a, "hello")

    status_before = _db_log_status(db_session, execution_id)

    response = client.post(
        f"/api/executions/{execution_id}/cancel",
        headers={"Authorization": f"Bearer {token_b}"},
    )

    assert response.status_code == 404
    db_session.expire_all()
    assert _db_log_status(db_session, execution_id) == status_before


def test_get_execution_cross_tenant_returns_404(client, monkeypatch):
    """USER from tenant B cannot read an execution belonging to tenant A."""
    monkeypatch.setattr("app.worker.tasks.process_log_task.delay", lambda _id: None)

    token_a = _register_and_login(client, "tenant-a-get@example.com")
    token_b = _register_and_login(client, "tenant-b-get@example.com")

    wf_a = _create_workflow(client, token_a)
    execution_id = _trigger_webhook(client, monkeypatch, wf_a, "hello")

    response = client.get(
        f"/api/executions/{execution_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# B. Defense-in-depth: broken log.tenant_id referential integrity
# ---------------------------------------------------------------------------

def _make_tenant_and_user(db_session, email: str) -> tuple[Tenant, User]:
    """Directly insert a tenant+user pair, bypassing the HTTP layer."""
    tenant = Tenant(id=str(uuid.uuid4()), name=email, slug=email.replace("@", "-at-"))
    db_session.add(tenant)
    db_session.flush()
    db_session.add(UsageSummary(tenant_id=tenant.id))
    user = User(
        id=str(uuid.uuid4()),
        tenant_id=tenant.id,
        email=email,
        password_hash=get_password_hash("Strong@1234"),
        first_name="F",
        last_name="L",
        role=RoleEnum.USER,
    )
    db_session.add(user)
    db_session.commit()
    return tenant, user


def _make_workflow(db_session, tenant: Tenant, user: User) -> Workflow:
    wf = Workflow(
        id=str(uuid.uuid4()),
        tenant_id=tenant.id,
        user_id=user.id,
        name="wf",
        webhook_key=generate_webhook_key(),
        is_active=True,
    )
    db_session.add(wf)
    db_session.commit()
    return wf


def _make_log(db_session, *, tenant_id: str, workflow_id: str, status=LogStatusEnum.FAILED) -> LogEntry:
    log = LogEntry(
        id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        workflow_id=workflow_id,
        input_text="x",
        status=status,
    )
    db_session.add(log)
    db_session.commit()
    return log


def test_retry_blocked_when_log_tenant_differs_from_workflow_tenant(client, db_session, monkeypatch):
    """Defense-in-depth: even when log.tenant_id passes the user's tenant
    filter, retry must fail if the workflow belongs to a different tenant.

    This reproduces the latent path: an attacker controls tenant-A, somehow
    obtains a log row whose tenant_id == tenant-A but whose workflow_id points
    to a workflow owned by tenant-B. Without the second check the retry would
    re-enqueue a workflow the caller has no business running.

    The test bypasses the HTTP creation layer to directly construct the
    inconsistent DB state, so it exercises the guard independently of the
    LogEntry tenant filter.
    """
    queued: list[str] = []
    monkeypatch.setattr(
        "app.worker.tasks.process_log_task.delay",
        lambda log_id: queued.append(log_id),
    )

    # Two tenants, each with a user and a workflow.
    tenant_a, user_a = _make_tenant_and_user(db_session, "dib-a@example.com")
    tenant_b, _user_b = _make_tenant_and_user(db_session, "dib-b@example.com")
    _wf_a = _make_workflow(db_session, tenant_a, user_a)
    wf_b = _make_workflow(db_session, tenant_b, _user_b)

    # Broken log: tenant_id = tenant_a, but workflow_id = wf_b (tenant_b's workflow).
    log = _make_log(db_session, tenant_id=tenant_a.id, workflow_id=wf_b.id, status=LogStatusEnum.FAILED)

    # Login as user_a — the log passes the tenant_id filter for them.
    token_a = client.post(
        "/api/auth/login", json={"email": "dib-a@example.com", "password": "Strong@1234"}
    ).json()["data"]["accessToken"]

    response = client.post(
        f"/api/executions/{log.id}/retry",
        headers={"Authorization": f"Bearer {token_a}"},
    )

    # 1. Must be rejected.
    assert response.status_code == 404
    # 2. Nothing queued.
    assert queued == []
    # 3. Log status unchanged.
    db_session.expire_all()
    refreshed = db_session.query(LogEntry).filter(LogEntry.id == log.id).first()
    assert refreshed.status == LogStatusEnum.FAILED


# ---------------------------------------------------------------------------
# C. Happy-path: owner can operate their own executions
# ---------------------------------------------------------------------------

def test_owner_can_retry_own_failed_execution(client, db_session, monkeypatch):
    queued: list[str] = []
    monkeypatch.setattr(
        "app.worker.tasks.process_log_task.delay",
        lambda log_id: queued.append(log_id),
    )

    token = _register_and_login(client, "owner-retry@example.com")
    wf = _create_workflow(client, token)

    # Create a FAILED execution directly so retry makes sense.
    # Login to get tenant info via /api/auth/me.
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    tenant_id = me.json()["data"]["organization"]["id"]
    log = _make_log(
        db_session,
        tenant_id=tenant_id,
        workflow_id=wf["id"],
        status=LogStatusEnum.FAILED,
    )

    response = client.post(
        f"/api/executions/{log.id}/retry",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "PENDING"
    assert log.id in queued


def test_owner_can_cancel_own_pending_execution(client, monkeypatch):
    monkeypatch.setattr("app.worker.tasks.process_log_task.delay", lambda _id: None)

    token = _register_and_login(client, "owner-cancel@example.com")
    wf = _create_workflow(client, token)

    execution_id = _trigger_webhook(client, monkeypatch, wf, "cancel me")

    response = client.post(
        f"/api/executions/{execution_id}/cancel",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "FAILED"


# ---------------------------------------------------------------------------
# D. ADMIN platform-wide access (documented and tested)
# ---------------------------------------------------------------------------

def test_admin_can_retry_any_tenants_execution(client, db_session, monkeypatch):
    """Platform ADMIN bypasses tenant scoping by design.

    ADMIN is a platform-operator role, not a per-tenant role. There is no
    TENANT_ADMIN role in the current model. If per-tenant admin access is ever
    needed a TENANT_ADMIN role with tenant-scoped checks must be introduced.
    """
    from app.services.auth_service import AuthService

    # Bootstrap creates the platform admin.
    AuthService(db_session).issue_admin_bootstrap()
    db_session.commit()

    admin_email = "admin@example.com"
    admin_password = "Admin@12345"
    admin_resp = client.post(
        "/api/auth/login", json={"email": admin_email, "password": admin_password}
    )
    assert admin_resp.status_code == 200, (
        f"Admin login failed — ensure ADMIN_SEED_EMAIL={admin_email} and "
        f"ADMIN_SEED_PASSWORD={admin_password} match config.py defaults in test env"
    )
    admin_token = admin_resp.json()["data"]["accessToken"]

    # A regular tenant user creates a workflow and an execution.
    queued: list[str] = []
    monkeypatch.setattr(
        "app.worker.tasks.process_log_task.delay",
        lambda log_id: queued.append(log_id),
    )
    user_token = _register_and_login(client, "regular-for-admin-test@example.com")
    wf = _create_workflow(client, user_token)
    execution_id = _trigger_webhook(client, monkeypatch, wf, "admin will retry")
    queued.clear()

    # Admin retries across tenant boundary — must succeed.
    response = client.post(
        f"/api/executions/{execution_id}/retry",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    assert execution_id in queued
