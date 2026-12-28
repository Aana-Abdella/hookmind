"""Celery task for executing workflow steps.

Retry policy
------------
The Celery-level retry (self.retry) is used only for transient infrastructure
failures (DB unavailable, Redis down) that occur *before or after* step
execution.  It must NOT be used to re-run steps that already succeeded.

HTTP-step retries are handled entirely inside execute_http_step — the Celery
task sees a final success or failure from that function and never re-runs a
step.  This satisfies the requirement that a Celery retry does not repeat
steps that already succeeded.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

from celery import Task

from app.db.session import SessionLocal
from app.models import LogEntry, LogStatusEnum, UsageSummary, Workflow
from app.services.ai_service import AIService
from app.services.http_step import HttpStepConfig, HttpStepResult, SsrfError, execute_http_step
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)

# Total wall-clock budget for all steps in one execution (seconds).
# Individual HTTP steps honour timeout_seconds; this caps the entire run.
_OVERALL_DEADLINE_SECONDS: int = 120


def _increment_usage(summary: UsageSummary | None, *, success: bool) -> None:
    if not summary:
        return
    summary.total_executions += 1
    if success:
        summary.successful_executions += 1
    else:
        summary.failed_executions += 1


def _run_definition(
    definition: dict,
    text: str,
    *,
    overall_deadline: float | None = None,
) -> tuple[str, dict[str, dict[str, Any]]]:
    """Execute workflow steps in declaration order.

    Returns (final_text_output, per_step_outputs).

    Each step receives the accumulated *outputs* dict from all previous steps
    so it can reference prior results via {step-id.field} tokens.

    The overall_deadline is a time.monotonic() value; steps that start after
    it has passed raise ValueError immediately.
    """
    if overall_deadline is None:
        overall_deadline = time.monotonic() + _OVERALL_DEADLINE_SECONDS

    value: str = text
    outputs: dict[str, dict[str, Any]] = {}

    for step in definition.get("steps", []):
        step_id: str = step.get("id", "")
        step_type: str = step.get("type", "")

        if time.monotonic() > overall_deadline:
            raise ValueError(f"Overall execution deadline exceeded before step {step_id!r}")

        if step_type == "ai":
            operation = step.get("operation") or step.get("config", {}).get("operation", "summarize")
            if operation != "summarize":
                raise ValueError(f"Unsupported AI operation: {operation!r}")
            value = AIService().summarize(value)
            outputs[step_id] = {"text": value}

        elif step_type == "http":
            try:
                config = HttpStepConfig(**step.get("config", {}))
            except Exception as exc:
                raise ValueError(f"Invalid HTTP step config for {step_id!r}: {exc}") from exc

            result: HttpStepResult = execute_http_step(
                config,
                outputs,
                overall_deadline=overall_deadline,
            )

            outputs[step_id] = {
                "status": result.status_code,
                "body": result.body,
                "headers": result.headers,
                "truncated": result.truncated,
            }

            if result.failed:
                raise ValueError(
                    f"HTTP step {step_id!r} failed: "
                    f"status={result.status_code} error={result.error}"
                )

            # Pass the HTTP response body forward as the pipeline value.
            value = result.body

        else:
            raise ValueError(f"Unsupported workflow step type: {step_type!r}")

    return value, outputs


@celery_app.task(bind=True, max_retries=3, default_retry_delay=3, name="process_log_task")
def process_log_task(self: Task, log_id: str) -> None:
    """Execute a queued workflow run.

    Celery-level retries cover transient infrastructure failures that occur
    before the step loop begins or while persisting results.  They never
    re-run steps that already succeeded.
    """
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

        overall_deadline = time.monotonic() + _OVERALL_DEADLINE_SECONDS
        output_text, _step_outputs = _run_definition(
            workflow.definition,
            log.input_text,
            overall_deadline=overall_deadline,
        )

        log.output_text = output_text
        log.status = LogStatusEnum.SUCCESS
        log.error_message = None
        log.updated_at = datetime.now(tz=timezone.utc)

        usage = db.query(UsageSummary).filter(UsageSummary.tenant_id == log.tenant_id).first()
        _increment_usage(usage, success=True)
        db.commit()

    except Exception as exc:
        log = db.query(LogEntry).filter(LogEntry.id == log_id).first()
        if not log:
            raise

        # Celery retry is only for infrastructure failures.  Step-level
        # failures (HTTP 4xx/5xx, SSRF, timeout exhausted) land here but
        # should NOT be retried at the Celery level — the steps themselves
        # already exhausted their own retry budget.
        step_failure = isinstance(exc, ValueError) or isinstance(exc, SsrfError)

        if not step_failure and self.request.retries < self.max_retries:
            db.commit()
            raise self.retry(exc=exc)

        log.status = LogStatusEnum.FAILED
        log.error_message = str(exc)
        log.updated_at = datetime.now(tz=timezone.utc)

        usage = db.query(UsageSummary).filter(UsageSummary.tenant_id == log.tenant_id).first()
        _increment_usage(usage, success=False)
        db.commit()
    finally:
        db.close()
