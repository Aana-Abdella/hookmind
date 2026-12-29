#!/bin/bash
# start-docker.sh — build and start all services with Docker Compose
set -e

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
COMPOSE_FILE="$REPO_ROOT/infra/docker/docker-compose.yml"

echo "Starting FlowForge with Docker..."

if [ ! -f "$REPO_ROOT/.env" ]; then
  cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
  echo "Created .env from .env.example."
  echo "IMPORTANT: Edit .env and set JWT_SECRET and JWT_REFRESH_SECRET before exposing to the network."
fi

docker compose -f "$COMPOSE_FILE" up -d --build

echo ""
echo "FlowForge is running."
echo "Frontend: http://localhost:3000"
echo "API:      http://localhost:4000"
echo "Health:   http://localhost:4000/health"
echo ""
echo "Stop with:  docker compose -f infra/docker/docker-compose.yml down"
echo "Logs with:  docker compose -f infra/docker/docker-compose.yml logs -f"
