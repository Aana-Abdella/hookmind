# Testing Instructions

The backend tests use pytest and the FastAPI test client. From the repository root:

```bash
cd apps/backend
python -m pytest -q
```

The test configuration uses SQLite and replaces external queue dispatch in relevant tests. It does not verify a live PostgreSQL/Redis/OpenAI deployment.

Frontend checks:

```bash
cd apps/frontend
npm run type-check
npm run lint
npm run build
```

Run these commands in an environment with the project dependencies installed. Report actual results; do not represent these instructions as completed checks.
