#!/usr/bin/env bash
# One command to run the whole app locally, without Docker:
#
#   ./scripts/dev.sh        # or: make dev
#
# Starts the FastAPI backend (http://127.0.0.1:8000) and the Vite frontend
# (http://localhost:5173) together. Ctrl+C stops both.
#
# For the Docker equivalent, run: docker compose up --build
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BACKEND_DIR="$ROOT_DIR/backend"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_URL="http://127.0.0.1:8000"

log() { printf '\033[1;36m[dev]\033[0m %s\n' "$*"; }

command -v uv >/dev/null 2>&1 || {
  echo "uv is required to run the backend: https://docs.astral.sh/uv/" >&2
  exit 1
}
command -v npm >/dev/null 2>&1 || {
  echo "npm (Node.js) is required to run the frontend" >&2
  exit 1
}

# --- dependencies ----------------------------------------------------------
if [ ! -d "$BACKEND_DIR/.venv" ]; then
  log "Installing backend dependencies (uv sync)…"
  (cd "$BACKEND_DIR" && uv sync)
fi

if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  log "Installing frontend dependencies (npm install)…"
  (cd "$FRONTEND_DIR" && npm install)
fi

# --- local env -------------------------------------------------------------
# A fresh clone has no backend/.env; create one with a random dev secret so
# the one command works out of the box (never committed: .env is gitignored).
if [ ! -f "$BACKEND_DIR/.env" ]; then
  log "Creating backend/.env from .env.example with a random JWT_SECRET"
  secret="$(cd "$BACKEND_DIR" && uv run python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  sed "s|^JWT_SECRET=.*|JWT_SECRET=$secret|" "$ROOT_DIR/.env.example" > "$BACKEND_DIR/.env"
fi

# --- run -------------------------------------------------------------------
backend_pid=""
frontend_pid=""

cleanup() {
  trap - EXIT INT TERM
  if [ -n "$frontend_pid" ]; then kill "$frontend_pid" 2>/dev/null || true; fi
  if [ -n "$backend_pid" ]; then kill "$backend_pid" 2>/dev/null || true; fi
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

log "Starting backend on $BACKEND_URL …"
(cd "$BACKEND_DIR" && exec ./scripts/start.sh) &
backend_pid=$!

# Start the UI only once the API answers, so the first request never races.
if command -v curl >/dev/null 2>&1; then
  for _ in $(seq 1 60); do
    curl -fsS "$BACKEND_URL/health" >/dev/null 2>&1 && break
    if ! kill -0 "$backend_pid" 2>/dev/null; then
      echo "Backend exited during startup" >&2
      exit 1
    fi
    sleep 0.5
  done
else
  sleep 2
  if ! kill -0 "$backend_pid" 2>/dev/null; then
    echo "Backend exited during startup" >&2
    exit 1
  fi
fi

log "Starting frontend on http://localhost:5173 …"
(cd "$FRONTEND_DIR" && exec npm run dev) &
frontend_pid=$!

log "Ready. Press Ctrl+C to stop both servers."
wait -n "$backend_pid" "$frontend_pid"
