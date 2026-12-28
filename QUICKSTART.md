# FlowForge Quick Start

Get the full stack running from a fresh clone in about five minutes.

## Prerequisites

- Docker and Docker Compose (v2)
- An OpenAI API key is **optional** — the app falls back to a local summarizer if you skip it.

---

## Step 1 — Configure environment

```bash
cp .env.example .env
```

Open `.env` and set at minimum:

```env
JWT_SECRET=<at least 32 random characters>
JWT_REFRESH_SECRET=<a different 32+ character string>
ADMIN_SEED_EMAIL=admin@example.com
ADMIN_SEED_PASSWORD=<a strong unique password for the platform admin account>
```

Generate strong values quickly:

```bash
echo "JWT_SECRET=$(openssl rand -base64 48)" >> .env
echo "JWT_REFRESH_SECRET=$(openssl rand -base64 48)" >> .env
```

The server refuses to start if `JWT_SECRET`, `JWT_REFRESH_SECRET`, or `ADMIN_SEED_PASSWORD` are blank or set to well-known defaults. Set all three before first launch.

If you have an OpenAI key, add it too:

```env
OPENAI_API_KEY=sk-...
```

---

## Step 2 — Start all services

```bash
docker compose -f infra/docker/docker-compose.yml up --build -d
```

The first build takes 2–4 minutes. Afterwards, check that everything is healthy:

```bash
docker compose -f infra/docker/docker-compose.yml ps
```

All five services (`postgres`, `redis`, `api`, `worker`, `frontend`) should show **running**. The `api` service has a health check; wait for it to pass before the `frontend` starts.

---

## Step 3 — Verify

```bash
curl http://localhost:4000/health
# → {"success":true,"data":{"status":"ok",...}}

curl http://localhost:3000
# → HTML from the Next.js dashboard
```

---

## Step 4 — Run your first workflow

### Register an account

```bash
curl -s -X POST http://localhost:4000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "you@example.com",
    "password": "Strong@1234",
    "firstName": "Your",
    "lastName": "Name"
  }' | jq .
```

Save the `accessToken` from the response.

### Create a workflow

```bash
ACCESS_TOKEN="<paste your token here>"

curl -s -X POST http://localhost:4000/api/workflows \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -d '{"name": "AI Summarizer"}' | jq .
```

The response includes a `webhookKey`. Save it.

### Trigger the workflow

```bash
WEBHOOK_KEY="<paste your webhookKey here>"

curl -s -X POST "http://localhost:4000/api/webhook/$WEBHOOK_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Artificial intelligence is transforming software development. Modern AI systems understand context, generate code, and assist with complex problem-solving. Integration of AI into developer workflows is accelerating, with tools that handle everything from code completion to automated testing."
  }' | jq .
```

The response shows `"status": "PENDING"` and a `jobId`. The Celery worker processes it in the background.

### Check the result

```bash
JOB_ID="<paste jobId here>"

curl -s "http://localhost:4000/api/executions/$JOB_ID" \
  -H "Authorization: Bearer $ACCESS_TOKEN" | jq '.data.outputText'
```

You should see a bulleted summary.

---

## Common commands

```bash
# Stream all logs
docker compose -f infra/docker/docker-compose.yml logs -f

# Stream one service
docker compose -f infra/docker/docker-compose.yml logs -f worker

# Stop everything
docker compose -f infra/docker/docker-compose.yml down

# Stop and delete database volumes (destructive)
docker compose -f infra/docker/docker-compose.yml down -v
```

Or use the Makefile shortcuts:

```bash
make docker-up      # build + start
make docker-down    # stop
make logs           # stream all logs
make logs-worker    # stream worker logs
make health         # ping health endpoints
```

---

## Local development (without Docker for the app)

Start only the infrastructure:

```bash
make dev-infra
# PostgreSQL on localhost:5433, Redis on localhost:6381
```

Backend:

```bash
cd apps/backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Minimal env for local dev (or copy apps/backend/.env.example → apps/backend/.env)
export DATABASE_URL="postgresql+psycopg://flowforge:flowforge_password@localhost:5433/flowforge"
export REDIS_URL="redis://localhost:6381"
export JWT_SECRET="dev-only-secret"
export JWT_REFRESH_SECRET="dev-only-refresh-secret"

uvicorn app.main:app --reload --host 127.0.0.1 --port 4000  # terminal 1
celery -A app.worker.celery_app.celery_app worker --loglevel=info  # terminal 2
```

Frontend:

```bash
cd apps/frontend
npm ci
npm run dev  # terminal 3  →  http://localhost:3000
```

---

## Tests

```bash
# Backend (from apps/backend, with venv active)
python -m pytest -v

# Frontend checks
cd apps/frontend && npm run type-check && npm run lint
```

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `api` exits immediately | Missing or weak `JWT_SECRET` / `JWT_REFRESH_SECRET` | Set strong random values in `.env` (see Step 1) |
| `api` exits immediately | Blank or default `ADMIN_SEED_PASSWORD` | Set a strong unique value in `.env` (see Step 1) |
| `frontend` stays unhealthy | `api` health check hasn't passed yet | Wait 30 s, then check `docker compose ps` |
| Worker processes nothing | Redis connection refused | Check `docker compose logs redis` |
| OpenAI errors in worker logs | Invalid or missing key | Add `OPENAI_API_KEY` to `.env`, or leave blank for local fallback |
| Nginx won't start / port conflict | Port 80 already in use | Set `NGINX_HTTP_PORT=8080` (or any free port) in `.env` |

---

## Access points

| Service | URL |
|---|---|
| Dashboard | http://localhost:3000 |
| API | http://localhost:4000 |
| Health | http://localhost:4000/health |
| API health (ready check) | http://localhost:4000/api/health/ready |
| Nginx proxy | http://localhost:8080 (set `NGINX_HTTP_PORT=80` in `.env` to use port 80) |
