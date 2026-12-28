COMPOSE_FILE := infra/docker/docker-compose.yml
BACKEND_DIR  := apps/backend
FRONTEND_DIR := apps/frontend

.PHONY: help setup dev docker-up docker-down logs clean install \
        dev-infra dev-backend dev-worker dev-frontend \
        db-migrate db-reset test-backend test-frontend \
        build-frontend health logs-api logs-worker logs-frontend \
        docker-restart clean-docker

help: ## Show this help message
	@echo "FlowForge — available commands:"
	@echo ""
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'
	@echo ""

setup: ## Copy .env.example → .env (run once after clone)
	@cp -n .env.example .env || true
	@echo "✅ .env created. Set JWT_SECRET, JWT_REFRESH_SECRET, and optionally OPENAI_API_KEY."

install: ## Install backend and frontend dependencies locally
	@echo "Installing backend dependencies..."
	@cd $(BACKEND_DIR) && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
	@echo "Installing frontend dependencies..."
	@cd $(FRONTEND_DIR) && npm ci
	@echo "✅ Dependencies installed."

docker-up: ## Build and start all services with Docker
	@docker compose -f $(COMPOSE_FILE) up -d --build
	@echo "✅ FlowForge is running."
	@echo "   Frontend: http://localhost:3000"
	@echo "   API:      http://localhost:4000"

docker-down: ## Stop all Docker services
	@docker compose -f $(COMPOSE_FILE) down

docker-restart: ## Restart all Docker services
	@docker compose -f $(COMPOSE_FILE) restart

logs: ## Stream logs for all services
	@docker compose -f $(COMPOSE_FILE) logs -f

logs-api: ## Stream API logs
	@docker compose -f $(COMPOSE_FILE) logs -f api

logs-worker: ## Stream worker logs
	@docker compose -f $(COMPOSE_FILE) logs -f worker

logs-frontend: ## Stream frontend logs
	@docker compose -f $(COMPOSE_FILE) logs -f frontend

dev-infra: ## Start only PostgreSQL and Redis (for local dev)
	@docker compose -f $(COMPOSE_FILE) up -d postgres redis
	@echo "✅ Infrastructure started (PostgreSQL :5433, Redis :6381)."

dev-backend: ## Run the FastAPI server locally (requires venv)
	@cd $(BACKEND_DIR) && . .venv/bin/activate && uvicorn app.main:app --reload --host 127.0.0.1 --port 4000

dev-worker: ## Run the Celery worker locally (requires venv)
	@cd $(BACKEND_DIR) && . .venv/bin/activate && celery -A app.worker.celery_app.celery_app worker --loglevel=info --concurrency=2

dev-frontend: ## Run the Next.js dev server locally
	@cd $(FRONTEND_DIR) && npm run dev

db-migrate: ## Create / sync database tables via SQLAlchemy (no Alembic yet)
	@cd $(BACKEND_DIR) && . .venv/bin/activate && \
		python -c "from app.db.base import Base; from app.db.session import engine; import app.models; Base.metadata.create_all(bind=engine)"

db-reset: ## ⚠️  Drop and recreate all tables
	@cd $(BACKEND_DIR) && . .venv/bin/activate && \
		python -c "from app.db.base import Base; from app.db.session import engine; Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)"

test-backend: ## Run backend tests
	@cd $(BACKEND_DIR) && python -m pytest -v

test-frontend: ## Run frontend type-check, lint, and build
	@cd $(FRONTEND_DIR) && npm run type-check && npm run lint && npm run build

build-frontend: ## Build the Next.js production bundle
	@cd $(FRONTEND_DIR) && npm run build

health: ## Check service health endpoints
	@echo "Checking API..."
	@curl -sf http://localhost:4000/health && echo " ✅ API ok" || echo " ❌ API not responding"
	@echo "Checking frontend..."
	@curl -sf http://localhost:3000/api/health > /dev/null && echo "✅ Frontend ok" || echo "❌ Frontend not responding"

clean: ## Remove build artefacts and caches
	@rm -rf $(BACKEND_DIR)/.venv $(BACKEND_DIR)/__pycache__ $(BACKEND_DIR)/.pytest_cache $(BACKEND_DIR)/test.db
	@rm -rf $(FRONTEND_DIR)/node_modules $(FRONTEND_DIR)/.next
	@echo "✅ Cleaned."

clean-docker: ## ⚠️  Remove Docker volumes (destroys database data)
	@docker compose -f $(COMPOSE_FILE) down -v
	@echo "✅ Docker volumes removed."
