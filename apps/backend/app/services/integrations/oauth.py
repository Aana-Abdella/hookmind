from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.services.integrations.catalog import IntegrationProvider, get_provider
from app.services.integrations.errors import IntegrationError

_STATE_TTL_SECONDS = 600


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_state(*, tenant_id: str, user_id: str, provider_id: str) -> str:
    payload = {
        "tenant_id": tenant_id,
        "user_id": user_id,
        "provider_id": provider_id,
        "nonce": secrets.token_urlsafe(16),
        "exp": int(time.time()) + _STATE_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    body = _b64url(raw)
    signature = _b64url(
        hmac.new(get_settings().jwt_secret.encode(), body.encode(), hashlib.sha256).digest()
    )
    return f"{body}.{signature}"


def read_state(state: str) -> dict[str, Any]:
    try:
        body, signature = state.split(".", 1)
        expected = _b64url(
            hmac.new(get_settings().jwt_secret.encode(), body.encode(), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        payload = json.loads(_b64url_decode(body))
        if int(payload.get("exp", 0)) < time.time():
            raise ValueError("expired")
        return payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise IntegrationError("Invalid or expired OAuth state") from exc


def _credentials(provider: IntegrationProvider) -> dict[str, str] | None:
    credentials = get_settings().oauth_credentials.get(provider.id)
    if not credentials or not credentials.get("client_id"):
        return None
    return credentials


def redirect_uri_for(provider: IntegrationProvider) -> str:
    credentials = _credentials(provider)
    if credentials and credentials.get("redirect_uri"):
        return credentials["redirect_uri"]
    return f"{get_settings().backend_public_url}/api/integrations/{provider.id}/callback"


def mock_authorization_url(provider: IntegrationProvider, state: str) -> str:
    query = urlencode({"state": state})
    return f"{get_settings().backend_public_url}/api/integrations/{provider.id}/mock?{query}"


def build_authorization_url(provider: IntegrationProvider, state: str) -> str:
    credentials = _credentials(provider)
    if not credentials or not provider.authorize_url:
        return mock_authorization_url(provider, state)

    params: dict[str, str] = {
        "client_id": credentials["client_id"],
        "redirect_uri": credentials.get("redirect_uri") or redirect_uri_for(provider),
        "response_type": "code",
        "scope": " ".join(provider.scopes),
        "state": state,
    }
    if provider.id in {"gmail", "google"}:
        params["access_type"] = "offline"
        params["prompt"] = "consent"
    return f"{provider.authorize_url}?{urlencode(params)}"


def _token_request(provider: IntegrationProvider, data: dict[str, str]) -> dict[str, Any]:
    credentials = _credentials(provider)
    if not credentials or not provider.token_url:
        return {
            "access_token": f"mock-access-{provider.id}-{secrets.token_urlsafe(12)}",
            "refresh_token": f"mock-refresh-{provider.id}-{secrets.token_urlsafe(12)}",
            "expires_in": 3600,
            "scope": " ".join(provider.scopes),
            "mock": True,
        }

    try:
        response = httpx.post(
            provider.token_url,
            data=data,
            headers={"Accept": "application/json"},
            timeout=15,
            trust_env=False,
        )
    except httpx.HTTPError as exc:
        raise IntegrationError(f"OAuth token request failed: {exc}") from exc

    if response.status_code >= 400:
        raise IntegrationError(f"OAuth token exchange failed: HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise IntegrationError("OAuth token response was not JSON") from exc
    if not payload.get("access_token"):
        raise IntegrationError("OAuth token response did not include an access token")
    return payload


def exchange_code(provider: IntegrationProvider, code: str, redirect_uri: str) -> dict[str, Any]:
    credentials = _credentials(provider)
    if not credentials or not provider.token_url:
        return {
            "access_token": f"mock-access-{provider.id}-{secrets.token_urlsafe(12)}",
            "refresh_token": f"mock-refresh-{provider.id}-{secrets.token_urlsafe(12)}",
            "expires_in": 3600,
            "scope": " ".join(provider.scopes),
            "mock": True,
        }
    if code.startswith("mock-"):
        return {
            "access_token": f"mock-access-{provider.id}-{secrets.token_urlsafe(12)}",
            "refresh_token": f"mock-refresh-{provider.id}-{secrets.token_urlsafe(12)}",
            "expires_in": 3600,
            "scope": " ".join(provider.scopes),
            "mock": True,
        }

    return _token_request(
        provider,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": credentials["client_id"],
            "client_secret": credentials.get("client_secret", ""),
        },
    )


def refresh_credentials(provider: IntegrationProvider, refresh_token: str) -> dict[str, Any]:
    credentials = _credentials(provider)
    if not credentials or not provider.token_url:
        raise IntegrationError("OAuth credentials are not configured for this provider")
    return _token_request(
        provider,
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": credentials["client_id"],
            "client_secret": credentials.get("client_secret", ""),
        },
    )