# AI-Powered Workflow Automation

**Automate. Optimize. Achieve More.**

AI-Powered Workflow Automation (also called FlowForge in parts of the UI and history) is a webhook-triggered workflow automation project. The current supported demonstration accepts text, queues a workflow, runs ordered AI summarization steps, and records execution status and output.

## Current capabilities

- User authentication and tenant-scoped workflow management.
- Webhook-triggered workflow execution with bounded input validation.
- Background processing using Celery and Redis; execution records are stored in PostgreSQL.
- Ordered AI summarization using the optional server-side OpenAI integration or a local fallback.
- Dashboard pages for workflows, executions, integrations, analytics, and account management.

HTTP actions are represented in the workflow schema but are not implemented by the worker. Scheduling, production billing, email delivery, and a live deployment are not currently claimed. See [IMPLEMENTATION_AUDIT.md](IMPLEMENTATION_AUDIT.md) for the code-level audit and known risks.

## Technology

- Frontend: Next.js 14, React 18, TypeScript, Tailwind CSS, Zustand, Axios.
- Primary backend: FastAPI, SQLAlchemy, PostgreSQL, Celery, Redis.
- Legacy service: `infra/api-legacy` (Express/Prisma); it is not the primary API described above.

## Local development

Prerequisites: Node.js 18+, Python 3.11+, PostgreSQL, and Redis. OpenAI is optional.

1. Configure backend environment variables. At minimum, provide `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, and `JWT_REFRESH_SECRET`; optionally provide `OPENAI_API_KEY`.
2. Install backend dependencies and start the API from `apps/backend`:

   ```bash
   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --host 127.0.0.1 --port 4000
   ```

3. In another backend terminal, start the worker:

   ```bash
   celery -A app.worker.celery_app.celery_app worker --loglevel=info
   ```

4. Configure `NEXT_PUBLIC_API_URL` for the frontend API, install dependencies, and start the dashboard from `apps/frontend`:

   ```bash
   npm ci
   npm run dev
   ```

5. Visit `http://localhost:3000`. The API health endpoint is `http://localhost:4000/health`.

The checked-in Docker Compose file currently references pre-restructure paths and should not be treated as a working launch method until corrected. Consult [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) before attempting deployment; some existing deployment notes may also need updating.

## Test and quality commands

Backend tests:

```bash
cd apps/backend
python -m pytest -q
```

Frontend checks:

```bash
cd apps/frontend
npm run type-check
npm run lint
npm run build
```

These commands require dependencies to be installed. Backend test configuration uses SQLite and mocks queue dispatch where appropriate; it does not validate a live external-service deployment.

## Architecture

```text
Next.js dashboard → FastAPI → PostgreSQL
                         └── Redis queue → Celery worker → AI summarizer
```

The API validates the webhook request, stores a pending execution, then dispatches its identifier. The worker processes workflow steps and persists the result or failure. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/API_REFERENCE.md](docs/API_REFERENCE.md), noting the architecture document still contains legacy diagrams.

## Configuration and security

Keep credentials in ignored environment files or a deployment secret manager; never commit them. The OpenAI key is backend-only. Generate strong, unique JWT secrets for each deployment, restrict CORS to the frontend origin, and replace development credentials before exposing services. Treat webhook keys as secrets.

## Hackathon materials

Project preparation artifacts are in `.kiro/`; Devpost draft materials are in [docs/devpost](docs/devpost/). The repository history predates the 2026 hackathon period, so review the disclosure and official eligibility rules before submission. Kiro artifacts have not been run inside Kiro during preparation.

## License

See [LICENSE](LICENSE).
