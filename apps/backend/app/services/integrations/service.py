from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.core.config import get_settings
from app.models import IntegrationConnection, User
from app.services.header_crypto import encrypt_header_value
from app.services.integrations.catalog import get_provider, provider_to_dict
from app.services.integrations.errors import IntegrationError
from app.services.integrations.oauth import (
    build_authorization_url,
    create_state,
    exchange_code,
    read_state,
    redirect_uri_for,
)


def serialize_provider(provider_id: str) -> dict[str, Any]:
    return provider_to_dict(get_provider(provider_id))


def serialize_connection(connection: IntegrationConnection) -> dict[str, Any]:
    return {
        "id": connection.id,
        "providerId": connection.provider_id,
        "accountLabel": connection.account_label,
        "isMock": connection.is_mock,
        "scopes": [scope for scope in connection.scopes.split() if scope],
        "createdAt": connection.created_at,
        "lastUsedAt": connection.last_used_at,
        "expiresAt": connection.expires_at,
    }


class IntegrationService:
    def __init__(self, db) -> None:
        self.db = db

    def list_connections(self, user: User) -> list[IntegrationConnection]:
        return (
            self.db.query(IntegrationConnection)
            .filter(
                IntegrationConnection.tenant_id == user.tenant_id,
                IntegrationConnection.user_id == user.id,
                IntegrationConnection.is_active.is_(True),
            )
            .order_by(IntegrationConnection.created_at.desc())
            .all()
        )

    def _upsert(
        self,
        user: User,
        provider,
        *,
        access_token: str,
        refresh_token: str | None = None,
        scopes: tuple[str, ...] = (),
        is_mock: bool = False,
        account_label: str = "",
        expires_at: datetime | None = None,
    ) -> IntegrationConnection:
        connection = (
            self.db.query(IntegrationConnection)
            .filter(
                IntegrationConnection.tenant_id == user.tenant_id,
                IntegrationConnection.user_id == user.id,
                IntegrationConnection.provider_id == provider.id,
            )
            .one_or_none()
        )
        if connection is None:
            connection = IntegrationConnection(
                tenant_id=user.tenant_id,
                user_id=user.id,
                provider_id=provider.id,
            )
            self.db.add(connection)
        connection.access_token = encrypt_header_value(access_token)
        if refresh_token is not None:
            connection.refresh_token = encrypt_header_value(refresh_token)
        connection.scopes = " ".join(scopes)
        connection.is_mock = bool(is_mock)
        connection.account_label = account_label or f"{provider.name} account"
        connection.expires_at = expires_at
        connection.last_used_at = datetime.now(tz=timezone.utc)
        self.db.commit()
        self.db.refresh(connection)
        return connection

    def connect_api_key(
        self, user: User, provider, *, api_key: str | None = None, demo: bool = False
    ) -> IntegrationConnection:
        if not api_key and not demo:
            raise IntegrationError("An API key is required for this integration")
        if demo:
            token = f"mock-{provider.id}-{uuid4().hex}"
            return self._upsert(
                user,
                provider,
                access_token=token,
                is_mock=True,
                account_label="Demo account",
            )
        token = api_key.strip()
        if token.startswith("mock-") or get_settings().env == "test":
            is_mock = True
            account_label = "Demo account"
        else:
            is_mock = False
            account_label = f"{provider.name} account"
        return self._upsert(
            user, provider, access_token=token, is_mock=is_mock, account_label=account_label
        )

    def connect_demo(self, user: User, provider) -> IntegrationConnection:
        return self._upsert(
            user,
            provider,
            access_token=f"mock-{provider.id}-{uuid4().hex}",
            scopes=tuple(provider.scopes),
            is_mock=True,
            account_label="Demo account",
        )

    def start_oauth(self, user: User, provider) -> tuple[str, str]:
        state = create_state(tenant_id=user.tenant_id, user_id=user.id, provider_id=provider.id)
        url = build_authorization_url(provider, state)
        from app.services.integrations.oauth import _credentials

        mode = "oauth" if _credentials(provider) else "mock"
        return url, mode

    def complete_callback(
        self, state: str, code: str, provider_id: str, tenant_id: str | None = None, user_id: str | None = None
    ) -> IntegrationConnection:
        state_data = read_state(state)
        provider = get_provider(provider_id)
        if state_data.get("provider_id") != provider.id:
            raise IntegrationError("OAuth state does not match the requested provider")

        tenant_id = tenant_id or state_data.get("tenant_id")
        user_id = user_id or state_data.get("user_id")
        user = self.db.query(User).filter(User.id == user_id).one_or_none()
        if not user or not user.is_active:
            raise IntegrationError("OAuth state is not tied to an active user")
        if tenant_id and user.tenant_id != tenant_id:
            raise IntegrationError("OAuth state is not tied to this tenant")

        token_payload = exchange_code(provider, code, redirect_uri_for(provider))
        is_mock = bool(token_payload.get("mock")) or code.startswith("mock-")
        access_token = str(token_payload["access_token"])
        refresh_token = str(token_payload.get("refresh_token") or "")
        expires_in = token_payload.get("expires_in")
        expires_at = (
            datetime.now(tz=timezone.utc) + timedelta(seconds=int(expires_in))
            if expires_in is not None
            else None
        )
        account_label = "Demo account" if is_mock else f"{provider.name} account"
        return self._upsert(
            user,
            provider,
            access_token=access_token,
            refresh_token=refresh_token or None,
            scopes=tuple(provider.scopes),
            is_mock=is_mock,
            account_label=account_label,
            expires_at=expires_at,
        )

    def disconnect(self, user: User, connection_id: str) -> None:
        connection = (
            self.db.query(IntegrationConnection)
            .filter(
                IntegrationConnection.id == connection_id,
                IntegrationConnection.tenant_id == user.tenant_id,
                IntegrationConnection.user_id == user.id,
            )
            .one_or_none()
        )
        if connection is None:
            raise IntegrationError("Integration connection not found")
        self.db.delete(connection)
        self.db.commit()