---
inclusion: always
---

# Product and Architecture

FlowForge (project submission name: AI-Powered Workflow Automation) is a webhook-triggered workflow automation demo. The supported flow accepts text, persists an execution, queues it with Celery, runs ordered AI summarize steps, and records the result for dashboard/API inspection.

## Technology and structure

- `apps/frontend`: Next.js 14, React 18, TypeScript, Tailwind CSS, Zustand, Axios.
- `apps/backend`: FastAPI API, Pydantic schemas, SQLAlchemy persistence, PostgreSQL, Celery worker, Redis queue, optional OpenAI summarization with fallback.
- `infra/docker`: Docker Compose configuration (currently requires path alignment with the app directories before use).
- `infra/api-legacy`: legacy Express/Prisma service; do not assume it backs the frontend or primary deployment.
- `docs`: product, architecture, API, schema, and deployment notes; verify against code before relying on them.

## Development standards

- Keep changes small and follow existing Python and TypeScript patterns.
- Validate request data through Pydantic schemas and preserve tenant scoping on every read and mutation.
- Keep workflow steps explicit, ordered, bounded, and typed. Reject unsupported step kinds and operations; never evaluate arbitrary code or shell commands.
- Keep credentials server-side and read them from environment configuration. Never commit secrets or include them in logs or responses.
- Persist meaningful execution states and errors; do not report simulated execution as successful.
- Add/adjust focused backend tests for workflow validation, execution behavior, and tenant isolation. Run frontend type-check/build when UI changes.
- Update user-facing documentation when commands, supported actions, or configuration change.
