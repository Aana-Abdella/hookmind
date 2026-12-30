"""Inbound webhook receive path: verify, deduplicate, enqueue."""
from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import LogEntry, LogStatusEnum, WebhookEvent, Workflow
from app.schemas.workflow import WebhookPayload
from app.services.webhook_auth import (
    WebhookAuthError,
    decrypt_webhook_secret,
    verify_webhook_signature,
)

settings = get_settings()

logger = logging.getLogger(__name__)


class WebhookService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def receive(
        self,
        *,
        workflow_key: str,
        raw_body: bytes,
        headers: dict[str, str],
    ) -> dict[str, Any]:
        workflow = (
            self.db.query(Workflow)
            .filter(Workflow.webhook_key == workflow_key, Workflow.is_active.is_(True))
            .first()
        )
        if not workflow:
            logger.warning("webhook_rejected reason=workflow_not_found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook not found")

        secret = decrypt_webhook_secret(workflow.webhook_secret)
        if not secret:
            logger.warning("webhook_rejected workflow_id=%s reason=signing_secret_missing", workflow.id)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Webhook signing secret is not configured; rotate it before use",
            )

        try:
            verify_webhook_signature(
                secret=secret,
                timestamp=headers.get("x-flowforge-timestamp"),
                signature=headers.get("x-flowforge-signature"),
                raw_body=raw_body,
                tolerance_seconds=settings.webhook_timestamp_tolerance_seconds,
            )
        except WebhookAuthError as exc:
            logger.warning(
                "webhook_rejected workflow_id=%s reason=%s",
                workflow.id,
                exc,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
            ) from exc

        header_event_id = (headers.get("x-flowforge-event-id") or "").strip()
        try:
            payload = WebhookPayload.model_validate_json(raw_body)
        except Exception:
            logger.warning(
                "webhook_rejected workflow_id=%s event_id=%s reason=invalid_payload",
                workflow.id,
                header_event_id or None,
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid webhook payload",
            ) from None

        event_id = header_event_id
        if not event_id:
            if settings.require_webhook_event_id:
                logger.warning(
                    "webhook_rejected workflow_id=%s reason=missing_event_id",
                    workflow.id,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="X-Flowforge-Event-Id header is required",
                )
            event_id = f"body:{hashlib.sha256(raw_body).hexdigest()}"

        if len(event_id) > 200 or any(ch in event_id for ch in "\r\n\x00"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid event id")

        payload_hash = hashlib.sha256(raw_body).hexdigest()

        with SessionLocal() as lookup_db:
            existing = self._find_event(lookup_db, workflow, event_id)
        if existing is not None:
            self.db.rollback()
            logger.info(
                "webhook_duplicate workflow_id=%s event_id=%s job_id=%s",
                workflow.id,
                event_id,
                existing.log_entry_id,
            )
            return self._duplicate_response(existing, lookup_db)

        log = LogEntry(
            tenant_id=workflow.tenant_id,
            workflow_id=workflow.id,
            input_text=payload.text,
            status=LogStatusEnum.PENDING,
        )
        self.db.add(log)
        self.db.flush()
        event = WebhookEvent(
            tenant_id=workflow.tenant_id,
            workflow_id=workflow.id,
            event_id=event_id,
            payload_hash=payload_hash,
            log_entry_id=log.id,
        )
        self.db.add(log)
        self.db.add(event)
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            with SessionLocal() as lookup_db:
                existing = self._find_event(lookup_db, workflow, event_id)
            if existing is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Concurrent duplicate webhook; retry the request",
                ) from exc
            return self._duplicate_response(existing, lookup_db)

        from app.worker.tasks import process_log_task

        process_log_task.delay(log.id)
        logger.info(
            "webhook_enqueued workflow_id=%s event_id=%s job_id=%s",
            workflow.id,
            event_id,
            log.id,
        )
        return {
            "jobId": log.id,
            "status": log.status.value,
            "duplicate": False,
        }

    def _find_event(
        self,
        db: Session,
        workflow: Workflow,
        event_id: str,
        *,
        retries: int = 0,
    ) -> WebhookEvent | None:
        event = (
            db.query(WebhookEvent)
            .filter(
                WebhookEvent.tenant_id == workflow.tenant_id,
                WebhookEvent.workflow_id == workflow.id,
                WebhookEvent.event_id == event_id,
            )
            .first()
        )
        if event is not None and event.log_entry_id is not None:
            return event
        if retries > 0:
            time.sleep(0.05)
            return self._find_event(db, workflow, event_id, retries=retries - 1)
        return None

    def _duplicate_response(self, event: WebhookEvent, db: Session) -> dict[str, Any]:
        log = db.get(LogEntry, event.log_entry_id) if event.log_entry_id is not None else None
        return {
            "jobId": event.log_entry_id or "",
            "status": log.status.value if log is not None else "PENDING",
            "duplicate": True,
        }