"""Celery task for executing workflow steps.

Step persistence and crash safety
-----------------------------------
Each step writes a StepLog row before it starts (status=RUNNING) and updates
it when it completes.  On any redelivery or Celery retry the task reads the
existing StepLog rows and skips steps that already reached a terminal state
(SUCCESS, FAILED, NEEDS_REVIEW).

Non-idempotent steps (POST/PATCH) that were sent but whose completion was not
recorded (e.g. the worker crashed between sending and writing SUCCESS) are
marked NEEDS_REVIEW — they are skipped on retry and the whole execution ends
in FAILED with an error message directing the operator to review.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from celery import Task
from pydantic import ValidationError

from app.core.redact import redact_text
from app.db.session import SessionLocal
from app.models import LogEntry, LogStatusEnum, StepLog, StepStatusEnum, UsageSummary, Workflow
from app.schemas.workflow import IntegrationStepConfig, WorkflowDefinition
from app.services.integrations.executor import execute_integration_step
from app.services.ai_service import AIService
from app.services.http_step import (
    HttpPreparationError,
    HttpStepConfig,
    HttpStepResult,
    SsrfError,
    _execute_http_step_prepared,
    _prepare_http_request,
)
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)

_OVERALL_DEADLINE_SECONDS: int = 120

# Methods where sending the request but not recording the result means we
# cannot safely resend — the action may have already taken effect.
_NON_IDEMPOTENT_METHODS: frozenset[str] = frozenset({"POST", "PATCH"})


def _increment_usage(summary: UsageSummary | None, *, success: bool) -> None:
    if not summary:
        return
    summary.total_executions += 1
    if success:
        summary.successful_executions += 1
    else:
        summary.failed_executions += 1


def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _validation_error_summary(exc: ValidationError) -> str:
    parts: list[str] = []
    for error in exc.errors()[:5]:
        location = ".".join(str(part) for part in error.get("loc", ()))
        parts.append(f"{location or 'definition'}: {error.get('msg', 'invalid value')}")
    return "; ".join(parts)


def _safe_step_target(step: dict[str, Any]) -> str | None:
    """Log only scheme://host, never path, query, or header values."""
    if step.get("type") != "http":
        if step.get("type") == "integration":
            return f"integration:{step.get('config', {}).get('provider', '?')}"
        return None
    url = str(step.get("config", {}).get("url", ""))
    parsed = urlparse(url)
    if parsed.scheme and parsed.hostname:
        return f"{parsed.scheme}://{parsed.hostname}"
    return None


def _run_definition(
    definition: dict,
    text: str,
    *,
    overall_deadline: float | None = None,
    db=None,
    log_entry_id: str | None = None,
    tenant_id: str | None = None,
    user_id: str | None = None,
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Execute workflow steps in declaration order.

    Parameters
    ----------
    definition:
        Workflow definition dict.
    text:
        Initial pipeline value (webhook input text).
    overall_deadline:
        time.monotonic() value; steps that start after this raise ValueError.
    db:
        SQLAlchemy session. When provided, step progress is persisted to
        StepLog rows so crash-restarts can skip completed steps.
    log_entry_id:
        The LogEntry.id this run belongs to (required when db is provided).

    Returns (final_text, per_step_outputs).
    """
    if overall_deadline is None:
        overall_deadline = time.monotonic() + _OVERALL_DEADLINE_SECONDS

    value: str = text
    outputs: dict[str, dict[str, Any]] = {}

    steps = definition.get("steps", [])

    # Load existing StepLog rows indexed by step_id for resume.
    existing: dict[str, StepLog] = {}
    if db is not None and log_entry_id is not None:
        rows = db.query(StepLog).filter(StepLog.log_entry_id == log_entry_id).all()
        for row in rows:
            existing[row.step_id] = row
            # Repopulate outputs from already-completed steps so later steps
            # can reference them via substitution.
            if row.status == StepStatusEnum.SUCCESS and row.output:
                outputs[row.step_id] = row.output

    for step_index, step in enumerate(steps):
        step_id: str = step.get("id", f"step-{step_index}")
        step_type: str = step.get("type", "")

        # --- Check for NEEDS_REVIEW (non-idempotent step, outcome unknown) ---
        existing_row = existing.get(step_id)
        if existing_row is not None and existing_row.status == StepStatusEnum.NEEDS_REVIEW:
            raise ValueError(
                f"Step {step_id!r} is in NEEDS_REVIEW state: a non-idempotent request "
                "was sent but completion was not recorded. Review the target system "
                "before retrying this execution."
            )

        # --- RUNNING for a non-idempotent step means crash-after-send ---
        if (
            existing_row is not None
            and existing_row.status == StepStatusEnum.RUNNING
            and step_type == "http"
            and step.get("config", {}).get("method", "GET").upper() in _NON_IDEMPOTENT_METHODS
        ):
            existing_row.status = StepStatusEnum.NEEDS_REVIEW
            if db is not None:
                db.commit()
            raise ValueError(
                f"Step {step_id!r} is in NEEDS_REVIEW state: a non-idempotent request "
                "was sent but completion was not recorded. Review the target system "
                "before retrying this execution."
            )

        # --- Skip already-completed steps ---
        if existing_row is not None and existing_row.status in (
            StepStatusEnum.SUCCESS, StepStatusEnum.FAILED
        ):
            if existing_row.status == StepStatusEnum.FAILED:
                raise ValueError(
                    f"Step {step_id!r} previously failed: {existing_row.error_message}"
                )
            # SUCCESS — restore value from output for pipeline continuity.
            if existing_row.output:
                step_out = existing_row.output
                value = step_out.get("text") or step_out.get("body") or value
            continue

        if time.monotonic() > overall_deadline:
            raise ValueError(f"Overall execution deadline exceeded before step {step_id!r}")

        # --- Create or update the StepLog to RUNNING ---
        if db is not None and log_entry_id is not None:
            if existing_row is None:
                step_log = StepLog(
                    log_entry_id=log_entry_id,
                    step_id=step_id,
                    step_index=step_index,
                    step_type=step_type,
                    http_method=step.get("config", {}).get("method") if step_type == "http" else None,
                    status=StepStatusEnum.RUNNING,
                )
                db.add(step_log)
            else:
                step_log = existing_row
                step_log.status = StepStatusEnum.RUNNING
            db.commit()
        else:
            step_log = None  # type: ignore[assignment]

        step_output: dict[str, Any] = {}
        step_error: str | None = None
        step_failed = False
        request_sent = False

        step_started = time.monotonic()
        http_method_for_log = (
            str(step.get("config", {}).get("method", "")).upper()
            if step_type == "http"
            else None
        )
        logger.info(
            "workflow_step_start log_id=%s step_id=%s index=%d type=%s method=%s target=%s",
            log_entry_id,
            step_id,
            step_index,
            step_type,
            http_method_for_log or None,
            _safe_step_target(step),
        )

        try:
            if step_type == "ai":
                operation = step.get("operation") or step.get("config", {}).get("operation", "summarize")
                if operation != "summarize":
                    raise ValueError(f"Unsupported AI operation: {operation!r}")
                value = AIService().summarize(value)
                step_output = {"text": value}

            elif step_type == "http":
                http_method = step.get("config", {}).get("method", "GET").upper()

                # Mark non-idempotent steps as RUNNING (sent) *before* sending
                # so a crash during the request leaves RUNNING, not PENDING.
                # After the response is received we update to SUCCESS or FAILED.
                # If the process dies between send and update we see RUNNING
                # for a non-idempotent method on restart — mark NEEDS_REVIEW.
                if db is not None and step_log is not None and http_method in _NON_IDEMPOTENT_METHODS:
                    # Already RUNNING from above — that's the "sent" marker.
                    db.commit()

                try:
                    config = HttpStepConfig(**step.get("config", {}))
                except Exception as exc:
                    raise ValueError(f"Invalid HTTP step config for {step_id!r}: {exc}") from exc

                # Prepare/validate without touching the network. If this fails,
                # no request was sent and the step must stay FAILED (not
                # NEEDS_REVIEW), otherwise a retry could be blocked forever.
                try:
                    prepared_config, resolved_ip, original_host, _original_scheme = _prepare_http_request(config, outputs)
                except HttpPreparationError as exc:
                    raise ValueError(f"HTTP step {step_id!r} not sent: {exc}") from exc

                if time.monotonic() >= overall_deadline:
                    raise ValueError(f"Overall execution deadline exceeded before HTTP step {step_id!r}")

                # From here the request may reach the remote side. Any failure
                # after this point leaves the outcome unknown for POST/PATCH.
                request_sent = True
                result: HttpStepResult = _execute_http_step_prepared(
                    prepared_config,
                    resolved_ip,
                    original_host,
                    _original_scheme,
                    overall_deadline,
                )

                step_output = {
                    "status": result.status_code,
                    "body": result.body,
                    "headers": result.headers,
                    "truncated": result.truncated,
                }

                if result.failed:
                    step_failed = True
                    step_error = (
                        f"HTTP step {step_id!r} failed: "
                        f"status={result.status_code} error={result.error}"
                    )
                else:
                    value = result.body

            elif step_type == "integration":
                if db is None or tenant_id is None or user_id is None:
                    raise ValueError("Integration step requires workflow ownership context")
                cfg = IntegrationStepConfig(**step.get("config", {}))
                step_output = execute_integration_step(
                    db=db,
                    connection_id=cfg.connection_id,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    provider_id=cfg.provider,
                    action_key=cfg.action,
                    params=cfg.params,
                    deadline=overall_deadline,
                )
                step_output.setdefault("status", "SUCCESS")
                value = step_output.get("text") or step_output.get("body") or value

            else:
                raise ValueError(f"Unsupported workflow step type: {step_type!r}")

        except Exception as exc:
            step_failed = True
            step_error = str(exc)

        outputs[step_id] = step_output

        # --- Persist step result ---
        if db is not None and step_log is not None:
            step_log.finished_at = _now()
            step_log.output = step_output if not step_failed else None
            step_log.error_message = redact_text(step_error, 1000) if step_failed else None

            if step_failed:
                # For non-idempotent methods that were dispatched, the remote
                # outcome may be unknown even when the HTTP call returned an
                # error. Mark NEEDS_REVIEW so a retry cannot silently resend.
                # Preparation/config failures before dispatch stay FAILED.
                if (
                    step_type == "http"
                    and step.get("config", {}).get("method", "GET").upper() in _NON_IDEMPOTENT_METHODS
                    and request_sent
                ):
                    step_log.status = StepStatusEnum.NEEDS_REVIEW
                else:
                    step_log.status = StepStatusEnum.FAILED
            else:
                step_log.status = StepStatusEnum.SUCCESS
            db.commit()

        duration_ms = int((time.monotonic() - step_started) * 1000)
        logger.info(
            "workflow_step_finish log_id=%s step_id=%s index=%d type=%s status=%s "
            "duration_ms=%d error=%s",
            log_entry_id,
            step_id,
            step_index,
            step_type,
            step_log.status.value if step_log is not None else StepStatusEnum.FAILED.value,
            duration_ms,
            redact_text(step_error, 500),
        )

        if step_failed:
            raise ValueError(step_error)

    return value, outputs


@celery_app.task(bind=True, max_retries=3, default_retry_delay=3, name="process_log_task")
def process_log_task(self: Task, log_id: str) -> None:
    """Execute a queued workflow run, persisting per-step progress."""
    db = SessionLocal()
    try:
        log = db.query(LogEntry).filter(LogEntry.id == log_id).first()
        if not log:
            return

        log.status = LogStatusEnum.PROCESSING
        log.attempts += 1
        db.commit()

        workflow = db.query(Workflow).filter(Workflow.id == log.workflow_id).first()
        if not workflow:
            raise ValueError("Workflow not found")

        try:
            WorkflowDefinition.model_validate(workflow.definition)
        except ValidationError as exc:
            log.status = LogStatusEnum.FAILED
            log.error_message = "Invalid workflow definition: " + _validation_error_summary(exc)
            log.updated_at = _now()
            usage = db.query(UsageSummary).filter(UsageSummary.tenant_id == log.tenant_id).first()
            _increment_usage(usage, success=False)
            db.commit()
            return

        overall_deadline = time.monotonic() + _OVERALL_DEADLINE_SECONDS
        output_text, _step_outputs = _run_definition(
            workflow.definition,
            log.input_text,
            overall_deadline=overall_deadline,
            db=db,
            log_entry_id=log.id,
            tenant_id=workflow.tenant_id,
            user_id=workflow.user_id,
        )

        log.output_text = output_text
        log.status = LogStatusEnum.SUCCESS
        log.error_message = None
        log.updated_at = _now()

        usage = db.query(UsageSummary).filter(UsageSummary.tenant_id == log.tenant_id).first()
        _increment_usage(usage, success=True)
        db.commit()

    except Exception as exc:
        log = db.query(LogEntry).filter(LogEntry.id == log_id).first()
        if not log:
            raise

        step_failure = isinstance(exc, ValueError) or isinstance(exc, SsrfError)

        if not step_failure and self.request.retries < self.max_retries:
            db.commit()
            raise self.retry(exc=exc)

        log.status = LogStatusEnum.FAILED
        log.error_message = redact_text(str(exc), 1000)
        log.updated_at = _now()

        usage = db.query(UsageSummary).filter(UsageSummary.tenant_id == log.tenant_id).first()
        _increment_usage(usage, success=False)
        db.commit()
    finally:
        db.close()
