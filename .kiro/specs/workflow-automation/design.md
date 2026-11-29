# Design: Webhook Workflow Automation

## Existing architecture

The Next.js dashboard calls the FastAPI API. FastAPI validates workflow and webhook payloads with Pydantic, stores workflows and execution records through SQLAlchemy, and dispatches execution IDs to Celery through Redis. The worker loads the workflow definition, processes typed steps in order, records output/status, and updates usage. PostgreSQL is the persistence layer. OpenAI is optional; the AI service provides a fallback summarizer.

## Data and execution flow

1. An authenticated owner creates a workflow with a bounded definition.
2. A webhook request resolves an active workflow by its secret key and validates text length.
3. The API creates a pending execution and enqueues its ID.
4. The worker transitions it to processing, executes supported steps in order, then persists success/output or failure/error.
5. Authenticated tenant-scoped endpoints return execution history and details.

## Technical decisions and safeguards

- Keep execution asynchronous so webhook response time does not depend on AI latency.
- Keep step types explicit and reject unsupported work; never execute user-provided code or shell commands.
- Enforce authorization before accessing execution-associated workflow data or changing execution state.
- Make retry behavior bounded and observable. Prevent retrying completed runs and define cancellation races explicitly.
- Before implementing HTTP connectors, add strict URL/redirect/IP controls, timeouts, response-size limits, and secret handling to prevent SSRF and credential leakage.
- Resolve queue dispatch/database transaction failure semantics (transactional outbox or compensation) before claiming guaranteed delivery.

## Known limitations

HTTP steps are schema-recognized but not implemented. The compose file currently references pre-restructure paths. External AI requires server-side configuration; fallback mode is not equivalent to a hosted model. Execution polling is not a durable event stream.
