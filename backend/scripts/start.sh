#!/usr/bin/env bash
# One command to run the backend: migrate, seed (idempotent), then serve.
#
# This is the same startup path locally and inside the Docker image
# (the backend Dockerfile uses it as its command), so there is only one
# place that knows how the API boots.
#
#   ./scripts/start.sh                  # http://127.0.0.1:8000
#   HOST=0.0.0.0 PORT=8000 ./scripts/start.sh
#   ./scripts/start.sh --reload         # extra args are passed to uvicorn
set -euo pipefail

BACKEND_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$BACKEND_DIR"

# Keep the schema current, then seed demo data if the database is empty.
# Both steps are no-ops on an already-initialised database.
uv run alembic upgrade head
uv run python scripts/seed.py

exec uv run uvicorn app.main:app \
  --host "${HOST:-127.0.0.1}" \
  --port "${PORT:-8000}" \
  "$@"
