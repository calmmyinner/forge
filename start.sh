#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

if [[ ! -d "$ROOT/.venv" ]]; then
  python3 -m venv "$ROOT/.venv"
  "$ROOT/.venv/bin/pip" install -r "$ROOT/backend/requirements.txt"
fi

if [[ ! -d "$ROOT/frontend/node_modules" ]]; then
  (cd "$ROOT/frontend" && npm install)
fi

echo "Backend  → http://127.0.0.1:8000"
echo "Frontend → http://127.0.0.1:5173"
echo

trap 'kill 0' EXIT
(
  cd "$ROOT/backend"
  source "$ROOT/.venv/bin/activate"
  uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
) &
(
  cd "$ROOT/frontend"
  npm run dev -- --host 127.0.0.1 --port 5173
) &
wait
