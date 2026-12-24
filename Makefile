.PHONY: help all start dev run run-backend run-frontend test test-backend test-frontend migrate db-up db-down

help:
	@echo "Available targets:"
	@echo "  make all            Run all tests/checks, then start backend (:8000) and frontend (:5173)"
	@echo "  make start          Alias for make all"
	@echo "  make dev            Run backend (:8000) and frontend (:5173) together"
	@echo "  make run            Alias for make dev"
	@echo "  make run-backend    Run Django ASGI server on http://127.0.0.1:8000"
	@echo "  make run-frontend   Run Vite dev server on http://localhost:5173"
	@echo "  make test           Run all backend and frontend checks, lint, tests, and build"
	@echo "  make test-backend   Run Django system checks and backend tests"
	@echo "  make test-frontend  Run tsc, eslint/knip, vitest, and vite build"
	@echo "  make migrate        Run Django database migrations"
	@echo "  make db-up          Start local Docker Postgres (pgvector) fallback"
	@echo "  make db-down        Stop local Docker Postgres container"

all: test run

start: all

dev: run

run: migrate
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && ../.venv/bin/uvicorn config.asgi:application --host 127.0.0.1 --port 8000) & \
	(cd frontend && npm run dev -- --port 5173) & \
	wait

run-backend: migrate
	cd backend && ../.venv/bin/uvicorn config.asgi:application --host 127.0.0.1 --port 8000

run-frontend:
	cd frontend && npm run dev -- --port 5173

test: test-backend test-frontend

test-backend:
	./.venv/bin/python backend/manage.py check && ./.venv/bin/python backend/manage.py test identity conversations workspace catalog --keepdb

test-frontend:
	cd frontend && npx tsc --noEmit && npm run lint && npm test && npm run build

migrate:
	./.venv/bin/python backend/manage.py migrate

db-up:
	docker compose up -d db

db-down:
	docker compose down
