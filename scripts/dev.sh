#!/usr/bin/env bash
# One-command dev start: FastAPI backend (:8000) + Vite frontend (:5173).
# Ctrl-C stops both.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="${ROOT}/.venv/bin/python"
[ -x "$PY" ] || PY="python3"

echo "▶ Starting API on http://127.0.0.1:8000 (docs at /docs)"
"$PY" -m uvicorn api.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'echo; echo "stopping API ($API_PID)"; kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

echo "▶ Starting frontend on http://localhost:5173"
cd "$ROOT/frontend"
[ -d node_modules ] || npm install
npm run dev
