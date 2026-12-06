.PHONY: help install seed dev dev-backend dev-frontend test test-backend test-frontend typecheck build compose-up compose-down

help:
	@echo "make install       install backend (uv) and frontend (npm) dependencies"
	@echo "make seed          reset + migrate + seed the local SQLite database"
	@echo "make dev           run backend + frontend together with one command"
	@echo "make dev-backend   run FastAPI on http://127.0.0.1:8000"
	@echo "make dev-frontend  run Vite on http://localhost:5173"
	@echo "make test          run backend + frontend tests"
	@echo "make typecheck     strict TypeScript check"
	@echo "make build         production frontend build"
	@echo "make compose-up    one-command demo via docker compose (http://localhost:8080)"

install:
	cd backend && uv sync
	cd frontend && npm install

seed:
	cd backend && uv run python scripts/reset_db.py

dev:
	./scripts/dev.sh

dev-backend:
	cd backend && ./scripts/start.sh --reload

dev-frontend:
	cd frontend && npm run dev

test: test-backend test-frontend

test-backend:
	cd backend && uv run pytest -q

test-frontend:
	cd frontend && npm test

typecheck:
	cd frontend && npm run typecheck

build:
	cd frontend && npm run build

compose-up:
	docker compose up --build

compose-down:
	docker compose down
