from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.response import success_response
from app.db.session import SessionLocal, get_db
from app.models import User
from app.services.integrations.catalog import catalog_to_dict, get_provider
from app.services.integrations.errors import IntegrationError
from app.services.integrations.oauth import build_authorization_url, create_state
from app.services.integrations.service import IntegrationService, serialize_connection

router = APIRouter(prefix="/integrations", tags=["integrations"])


class ConnectRequest(BaseModel):
    api_key: str | None = None
    demo: bool = False


@router.get("/catalog")
def catalog(current_user: User = Depends(get_current_user)) -> dict[str, object]:
    _ = current_user
    return success_response({"providers": catalog_to_dict()})


@router.get("")
def list_connections(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    service = IntegrationService(db)
    connections = service.list_connections(current_user)
    return success_response([serialize_connection(connection) for connection in connections])


@router.post("/{provider_id}/connect")
def connect(
    provider_id: str,
    payload: ConnectRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        provider = get_provider(provider_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown integration provider") from exc

    service = IntegrationService(db)
    try:
        if provider.auth_type == "apikey":
            if not payload.api_key and not payload.demo:
                raise IntegrationError("An API key is required for this integration")
            connection = service.connect_api_key(current_user, provider, api_key=payload.api_key, demo=payload.demo)
            return success_response(
                {"connection": serialize_connection(connection), "mode": "api_key"},
                "Integration connected",
            )

        if payload.demo:
            connection = service.connect_demo(current_user, provider)
            return success_response(
                {"connection": serialize_connection(connection), "mode": "mock"},
                "Demo integration connected",
            )

        authorization_url, mode = service.start_oauth(current_user, provider)
        return success_response(
            {"authorizationUrl": authorization_url, "mode": mode},
            "OAuth connection started",
        )
    except IntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{provider_id}/callback")
def oauth_callback(
    provider_id: str,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
):
    frontend_url = get_settings().frontend_public_url
    base = f"{frontend_url}/dashboard/integrations"

    def redirect_finish(**params: object) -> RedirectResponse:
        return RedirectResponse(f"{base}?{urlencode(params)}", status_code=status.HTTP_302_FOUND)

    if error:
        return redirect_finish(status="error", message=str(error))
    if not code or not state:
        return redirect_finish(status="error", message="Missing OAuth code or state")

    try:
        provider = get_provider(provider_id)
    except LookupError:
        return redirect_finish(status="error", message="Unknown integration provider")

    db = SessionLocal()
    try:
        connection = IntegrationService(db).complete_callback(state, code, provider.id)
    except Exception as exc:
        return redirect_finish(status="error", message=str(exc))
    finally:
        db.close()

    return redirect_finish(
        status="success",
        provider=provider.id,
        connection=connection.id,
    )


@router.get("/{provider_id}/mock")
def mock_authorize(provider_id: str, state: str | None = Query(default=None)) -> HTMLResponse:
    try:
        provider = get_provider(provider_id)
    except LookupError:
        return HTMLResponse("Unknown integration provider", status_code=status.HTTP_404_NOT_FOUND)

    callback = (
        f"{get_settings().backend_public_url}/api/integrations/{provider.id}/callback"
        + "?"
        + urlencode({"code": f"mock-{provider.id}", "state": state or ""})
    )
    return HTMLResponse(
        f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Connect {provider.name}</title></head>
<body style="font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0;display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh;margin:0;">
<div style="border:1px solid #334155;border-radius:12px;padding:32px;background:#1e293b;max-width:420px;width:92%;text-align:center;">
<h2 style="margin:0 0 12px;font-size:20px;">Connect {provider.name}</h2>
<p style="font-size:14px;color:#94a3b8;margin-bottom:24px;">This is a demo OAuth connection. No real provider credentials are configured.</p>
<a href="{callback}" style="display:inline-block;background:#3b82f6;color:#fff;padding:10px 16px;border-radius:8px;text-decoration:none;font-weight:600;">Connect demo account</a>
</div></body></html>"""
    )


@router.delete("/connections/{connection_id}")
def disconnect(
    connection_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    service = IntegrationService(db)
    try:
        service.disconnect(current_user, connection_id)
    except IntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return success_response(message="Integration disconnected")