from __future__ import annotations

import base64
import json
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.models import IntegrationConnection
from app.services.header_crypto import decrypt_header_value, encrypt_header_value
from app.services.integrations.catalog import (
    IntegrationProvider,
    get_action,
    get_provider,
)
from app.services.integrations.errors import IntegrationError, IntegrationConnectionError
from app.services.integrations.oauth import refresh_credentials

_MAX_BODY_CHARS = 200_000


def _clip(value: str) -> str:
    return value if len(value) <= _MAX_BODY_CHARS else value[:_MAX_BODY_CHARS]


def _text(params: dict[str, Any], *names: str, default: str = "") -> str:
    for name in names:
        value = params.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return default


def _json_body(value: Any) -> str:
    return _clip(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def _post_json(
    provider: IntegrationProvider,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    deadline: float,
) -> dict[str, Any]:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise IntegrationError("Execution deadline exceeded before provider request")
    try:
        with httpx.Client(timeout=min(30.0, remaining), trust_env=False) as client:
            response = client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise IntegrationError(f"{provider.name} request failed: {exc}") from exc
    if response.status_code >= 400:
        detail = response.text[:500].replace("\n", " ")
        raise IntegrationError(f"{provider.name} request failed with HTTP {response.status_code}: {detail}")
    try:
        data = response.json()
    except ValueError:
        return {"raw": _clip(response.text)}
    if isinstance(data, dict) and data.get("error"):
        raise IntegrationError(f"{provider.name} returned an error: {data['error']}")
    return data


def _mock_result(
    provider: IntegrationProvider,
    action: Any,
    params: dict[str, Any],
) -> dict[str, str]:
    preview = ""
    for name in ("text", "message", "prompt", "body", "caption"):
        value = params.get(name)
        if value not in (None, ""):
            preview = str(value)[:160]
            break
    text = f"Mock {provider.name} {action.label.lower()} completed."
    if preview:
        text += f" Content preview: {preview}"
    data = {
        "provider": provider.id,
        "action": action.key,
        "mock": True,
        "receivedFields": sorted(params.keys()),
    }
    return {"status": "SUCCESS", "text": text, "body": _json_body(data)}


def _run_openai(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    prompt = _text(params, "prompt")
    if not prompt:
        raise IntegrationError("Prompt is required")
    payload = {
        "model": _text(params, "model", default="gpt-4o-mini"),
        "messages": [{"role": "user", "content": prompt}],
    }
    data = _post_json(
        provider,
        "https://api.openai.com/v1/chat/completions",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        payload,
        deadline,
    )
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise IntegrationError("Unexpected OpenAI response shape") from exc
    return {"status": "SUCCESS", "text": str(text), "body": _json_body(data)}


def _run_gmail(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    to = _text(params, "to")
    subject = _text(params, "subject")
    body = _text(params, "body")
    if not to:
        raise IntegrationError("Recipient is required")
    message = EmailMessage()
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    data = _post_json(
        provider,
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        {"raw": raw},
        deadline,
    )
    return {"status": "SUCCESS", "text": f"Email sent to {to}", "body": _json_body(data)}


def _run_facebook(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    page_id = _text(params, "page_id", "pageId")
    message = _text(params, "message")
    if not page_id:
        raise IntegrationError("Page ID is required")
    data = _post_json(
        provider,
        f"https://graph.facebook.com/v21.0/{page_id}/feed",
        {"Authorization": f"Bearer {token}"},
        {"message": message},
        deadline,
    )
    return {"status": "SUCCESS", "text": f"Posted to Facebook page {page_id}", "body": _json_body(data)}


def _run_instagram(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    account_id = _text(params, "account_id", "accountId")
    image_url = _text(params, "image_url", "imageUrl")
    caption = _text(params, "caption")
    if not account_id or not image_url:
        raise IntegrationError("Account ID and image URL are required")
    headers = {"Authorization": f"Bearer {token}"}
    container = _post_json(
        provider,
        f"https://graph.facebook.com/v21.0/{account_id}/media",
        headers,
        {"image_url": image_url, "caption": caption},
        deadline,
    )
    media_id = container.get("id")
    if not media_id:
        raise IntegrationError("Instagram did not return a media ID")
    published = _post_json(
        provider,
        f"https://graph.facebook.com/v21.0/{account_id}/media/{media_id}/publish",
        headers,
        {},
        deadline,
    )
    return {"status": "SUCCESS", "text": "Instagram post published", "body": _json_body(published)}


def _run_tiktok(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    video_url = _text(params, "video_url", "videoUrl")
    caption = _text(params, "caption")
    account_id = _text(params, "account_id", "accountId")
    if not video_url or not account_id:
        raise IntegrationError("Video URL and account ID are required")
    data = _post_json(
        provider,
        f"https://open.tiktokapi.com/v2/video/list/?access_token={token}",
        {"Content-Type": "application/json"},
        {"video_url": video_url, "caption": caption, "account_id": account_id},
        deadline,
    )
    return {"status": "SUCCESS", "text": f"Video queued for TikTok account {account_id}", "body": _json_body(data)}


def _run_whatsapp(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    to = _text(params, "phone_number", "to")
    message = _text(params, "message")
    phone_number_id = _text(params, "phone_number_id", "phoneNumberId")
    if not to or not phone_number_id:
        raise IntegrationError("Recipient phone number and Phone number ID are required")
    data = _post_json(
        provider,
        f"https://graph.facebook.com/v21.0/{phone_number_id}/messages",
        {"Authorization": f"Bearer {token}"},
        {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": message},
        },
        deadline,
    )
    return {"status": "SUCCESS", "text": f"WhatsApp message sent to {to}", "body": _json_body(data)}


def _run_linkedin(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    author = _text(params, "author")
    text = _text(params, "text", "message")
    if not author or not text:
        raise IntegrationError("Author URN and post text are required")
    data = _post_json(
        provider,
        "https://api.linkedin.com/rest/posts",
        {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "LinkedIn-Version": "202401",
            "X-Restli-Protocol-Version": "2.0.0",
        },
        {"author": author, "text": text},
        deadline,
    )
    return {"status": "SUCCESS", "text": "LinkedIn post created", "body": _json_body(data)}


def _run_x(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    text = _text(params, "text", "message")
    if not text:
        raise IntegrationError("Post text is required")
    data = _post_json(
        provider,
        "https://api.x.com/2/tweets",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        {"text": text},
        deadline,
    )
    return {"status": "SUCCESS", "text": "X post created", "body": _json_body(data)}


def _run_slack(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    channel = _text(params, "channel")
    text = _text(params, "text", "message")
    if not channel or not text:
        raise IntegrationError("Channel and message are required")
    data = _post_json(
        provider,
        "https://slack.com/api/chat.postMessage",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        {"channel": channel, "text": text},
        deadline,
    )
    if data.get("ok") is False:
        raise IntegrationError(f"Slack error: {data.get('error', 'unknown error')}")
    return {"status": "SUCCESS", "text": f"Message posted to {channel}", "body": _json_body(data)}


def _run_discord(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    channel_id = _text(params, "channel_id", "channelId")
    message = _text(params, "message", "content")
    if not channel_id or not message:
        raise IntegrationError("Channel ID and message are required")
    data = _post_json(
        provider,
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        {"content": message},
        deadline,
    )
    return {"status": "SUCCESS", "text": f"Message sent to Discord channel {channel_id}", "body": _json_body(data)}


def _run_real(
    provider: IntegrationProvider,
    token: str,
    action: Any,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    if provider.id == "openai":
        return _run_openai(provider, token, action, params, deadline)
    if provider.id == "gmail":
        return _run_gmail(provider, token, action, params, deadline)
    if provider.id == "facebook":
        return _run_facebook(provider, token, action, params, deadline)
    if provider.id == "instagram":
        return _run_instagram(provider, token, action, params, deadline)
    if provider.id == "tiktok":
        return _run_tiktok(provider, token, action, params, deadline)
    if provider.id == "whatsapp":
        return _run_whatsapp(provider, token, action, params, deadline)
    if provider.id == "linkedin":
        return _run_linkedin(provider, token, action, params, deadline)
    if provider.id == "x":
        return _run_x(provider, token, action, params, deadline)
    if provider.id == "slack":
        return _run_slack(provider, token, action, params, deadline)
    if provider.id == "discord":
        return _run_discord(provider, token, action, params, deadline)
    raise IntegrationError(f"No executor configured for provider {provider.id!r}")


def _expires_at(expires_in: Any) -> datetime | None:
    try:
        seconds = int(expires_in)
    except (TypeError, ValueError):
        return None
    return datetime.now(tz=timezone.utc) + timedelta(seconds=seconds)


def _fresh_token(
    db: Session,
    connection: IntegrationConnection,
    provider: IntegrationProvider,
) -> str:
    token = decrypt_header_value(connection.access_token)
    if connection.is_mock or token.startswith("mock-"):
        return token

    expires_at = connection.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at is None or datetime.now(tz=timezone.utc) < expires_at - timedelta(seconds=30):
        return token

    refresh_token = connection.refresh_token
    if not refresh_token:
        raise IntegrationConnectionError("Integration access token has expired; reconnect the account")
    refreshed = refresh_credentials(provider, decrypt_header_value(refresh_token))
    connection.access_token = encrypt_header_value(str(refreshed["access_token"]))
    if refreshed.get("refresh_token"):
        connection.refresh_token = encrypt_header_value(str(refreshed["refresh_token"]))
    connection.expires_at = _expires_at(refreshed.get("expires_in"))
    db.commit()
    return str(refreshed["access_token"])


def execute_integration_step(
    *,
    db: Session,
    connection_id: str,
    tenant_id: str,
    user_id: str,
    provider_id: str,
    action_key: str,
    params: dict[str, Any],
    deadline: float,
) -> dict[str, str]:
    connection = (
        db.query(IntegrationConnection)
        .filter(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.tenant_id == tenant_id,
            IntegrationConnection.user_id == user_id,
            IntegrationConnection.is_active.is_(True),
        )
        .first()
    )
    if connection is None:
        raise IntegrationConnectionError("Integration connection not found or no longer available")

    provider = get_provider(provider_id)
    if provider.id != connection.provider_id:
        raise IntegrationError("Integration connection does not match the selected provider")
    action = get_action(provider, action_key, kind="action")

    token = _fresh_token(db, connection, provider)
    if connection.is_mock or token.startswith("mock-"):
        result = _mock_result(provider, action, params)
    else:
        result = _run_real(provider, token, action, params, deadline)

    connection.last_used_at = datetime.now(tz=timezone.utc)
    db.commit()
    return {
        "status": "SUCCESS",
        "text": result.get("text", "Integration completed"),
        "body": result.get("body", "{}"),
    }