from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.core.redact import redact_text
from app.models import LogEntry, StepLog, User, Workflow


class LogService:
    def __init__(self, db: Session):
        self.db = db

    def _serialize_steps(self, log_id: str) -> list[dict]:
        rows = (
            self.db.query(StepLog)
            .filter(StepLog.log_entry_id == log_id)
            .order_by(StepLog.step_index)
            .all()
        )
        steps: list[dict] = []
        for step in rows:
            duration_ms = None
            if step.started_at and step.finished_at:
                duration_ms = max(0, int((step.finished_at - step.started_at).total_seconds() * 1000))
            steps.append(
                {
                    "id": step.id,
                    "stepId": step.step_id,
                    "index": step.step_index,
                    "type": step.step_type,
                    "method": step.http_method,
                    "status": step.status.value,
                    "errorMessage": redact_text(step.error_message, 1000) if step.error_message else None,
                    "startedAt": step.started_at.isoformat() if step.started_at else None,
                    "finishedAt": step.finished_at.isoformat() if step.finished_at else None,
                    "durationMs": duration_ms,
                    "hasOutput": step.output is not None,
                }
            )
        return steps

    def list_logs(
        self,
        *,
        user: User,
        workflow_id: str | None,
        limit: int,
        offset: int,
    ) -> dict:
        query = self.db.query(LogEntry, Workflow.name.label("workflow_name")).join(
            Workflow, Workflow.id == LogEntry.workflow_id
        )

        if user.role != "ADMIN":
            query = query.filter(LogEntry.tenant_id == user.tenant_id)

        if workflow_id:
            query = query.filter(LogEntry.workflow_id == workflow_id)

        total = query.with_entities(func.count(LogEntry.id)).scalar() or 0
        rows = (
            query.order_by(desc(LogEntry.created_at)).offset(offset).limit(limit).all()
        )

        items = [
            {
                "id": log.id,
                "workflowId": log.workflow_id,
                "workflowName": workflow_name,
                "inputText": log.input_text,
                "outputText": log.output_text,
                "status": log.status.value,
                "errorMessage": redact_text(log.error_message, 1000),
                "attempts": log.attempts,
                "createdAt": log.created_at,
            }
            for log, workflow_name in rows
        ]
        return {"items": items, "total": total}

    def get_log(self, *, user: User, log_id: str) -> dict:
        row = (
            self.db.query(LogEntry, Workflow.name.label("workflow_name"))
            .join(Workflow, Workflow.id == LogEntry.workflow_id)
            .filter(LogEntry.id == log_id)
            .first()
        )
        if not row:
            raise ValueError("Log not found")

        log, workflow_name = row
        if user.role != "ADMIN" and log.tenant_id != user.tenant_id:
            raise ValueError("Log not found")

        return {
            "id": log.id,
            "workflowId": log.workflow_id,
            "workflowName": workflow_name,
            "inputText": log.input_text,
            "outputText": log.output_text,
            "status": log.status.value,
            "errorMessage": redact_text(log.error_message, 1000),
            "attempts": log.attempts,
            "createdAt": log.created_at,
            "steps": self._serialize_steps(log.id),
        }
