from fastapi import APIRouter, Depends, Request
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.response import success_response
from app.db.session import get_db
from app.services.webhook_auth import read_body_with_limit
from app.services.webhook_service import WebhookService

router = APIRouter(tags=["webhook"])
settings = get_settings()


def _webhook_workflow_key(request: Request) -> str:
    workflow_key = request.path_params.get("workflow_key", "unknown")
    return f"webhook:{workflow_key}:{get_remote_address(request)}"


def _handle_webhook(
    request: Request,
    workflow_key: str,
    db: Session,
    raw_body: bytes,
):
    result = WebhookService(db).receive(
        workflow_key=workflow_key,
        raw_body=raw_body,
        headers={key.lower(): value for key, value in request.headers.items()},
    )
    return success_response(result, "Webhook accepted")


@router.post("/webhook/{workflow_key}")
@limiter.limit(settings.webhook_workflow_rate_limit, key_func=_webhook_workflow_key)
@limiter.limit(settings.webhook_rate_limit)
async def webhook_entry(
    request: Request,
    workflow_key: str,
    db: Session = Depends(get_db),
):
    raw_body = await read_body_with_limit(request, settings.webhook_max_body_bytes)
    return _handle_webhook(request, workflow_key, db, raw_body)


@router.post("/workflows/webhook/{workflow_key}")
@limiter.limit(settings.webhook_workflow_rate_limit, key_func=_webhook_workflow_key)
@limiter.limit(settings.webhook_rate_limit)
async def webhook_alias(
    request: Request,
    workflow_key: str,
    db: Session = Depends(get_db),
):
    raw_body = await read_body_with_limit(request, settings.webhook_max_body_bytes)
    return _handle_webhook(request, workflow_key, db, raw_body)