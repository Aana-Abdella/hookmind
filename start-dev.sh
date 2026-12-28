#!/bin/bash
# start-dev.sh — start infrastructure then print instructions for local dev
set -e

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"

echo "Starting FlowForge development environment..."

if [ ! -f "$REPO_ROOT/.env" ]; then
  cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
  echo "Created .env from .env.example — edit it to set JWT_SECRET and JWT_REFRESH_SECRET."
fi

docker compose -f "$REPO_ROOT/infra/docker/docker-compose.yml" up -d postgres redis

echo ""
echo "Infrastructure is running (PostgreSQL on :5433, Redis on :6381)."
echo ""
echo "Run these in separate terminals from the repository root:"
echo ""
echo "  1) Backend API:"
echo "     cd apps/backend"
echo "     python -m venv .venv && source .venv/bin/activate"
echo "     pip install -r requirements.txt"
echo "     source .env.example  # or copy to .env and set DATABASE_URL/REDIS_URL"
echo "     DATABASE_URL=postgresql+psycopg://flowforge:flowforge_password@localhost:5433/flowforge \\"
echo "     REDIS_URL=redis://localhost:6381 \\"
echo "     uvicorn app.main:app --reload --host 127.0.0.1 --port 4000"
echo ""
echo "  2) Celery Worker (same venv):"
echo "     DATABASE_URL=postgresql+psycopg://flowforge:flowforge_password@localhost:5433/flowforge \\"
echo "     REDIS_URL=redis://localhost:6381 \\"
echo "     celery -A app.worker.celery_app.celery_app worker --loglevel=info --concurrency=2"
echo ""
echo "  3) Frontend:"
echo "     cd apps/frontend && npm install && npm run dev"
echo ""
echo "Frontend: http://localhost:3000"
echo "API:      http://localhost:4000"
echo "Health:   http://localhost:4000/health"
