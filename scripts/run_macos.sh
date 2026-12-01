#!/usr/bin/env bash
set -euo pipefail

NO_BROWSER=0
SMOKE_TEST=0
for arg in "$@"; do
  case "$arg" in
    --no-browser) NO_BROWSER=1 ;;
    --smoke-test) SMOKE_TEST=1 ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: bash scripts/run_macos.sh [--no-browser] [--smoke-test]" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_PYTHON="$REPO_ROOT/.venv/bin/python"
FRONTEND_DIR="$REPO_ROOT/frontend"

for p in "/opt/homebrew/opt/node@22/bin" "/usr/local/opt/node@22/bin"; do
  if [ -d "$p" ]; then
    export PATH="$p:$PATH"
  fi
done

if [ ! -x "$VENV_PYTHON" ]; then
  echo "ERROR: Virtual environment not found at .venv. Run: bash scripts/setup_macos.sh" >&2
  exit 1
fi
if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "ERROR: Frontend dependencies not found at frontend/node_modules. Run: bash scripts/setup_macos.sh" >&2
  exit 1
fi
STAGE1_MODEL="$REPO_ROOT/ml/experiments/v2/final_evaluation/candidate_models/v2_stage1_full_15_portable/xgb_classifier.json"
STAGE2_MODEL="$REPO_ROOT/ml/experiments/v2/final_evaluation/candidate_models/v2_stage2_B_tuned.joblib"
if [ ! -f "$STAGE1_MODEL" ] || [ ! -f "$STAGE2_MODEL" ]; then
  echo "ERROR: Required ML model artifacts are missing. Verify ml/experiments/v2/final_evaluation/candidate_models/ or run: bash scripts/setup_macos.sh" >&2
  exit 1
fi
if ! "$VENV_PYTHON" -c "import websockets" >/dev/null 2>&1; then
  echo "ERROR: WebSocket library ('websockets') is missing in .venv. Re-run: bash scripts/setup_macos.sh" >&2
  exit 1
fi

port_in_use() {
  local port="$1"
  "$VENV_PYTHON" -c "import socket, sys; s=socket.socket(); s.settimeout(0.25); r=s.connect_ex(('127.0.0.1', $port)); s.close(); sys.exit(0 if r==0 else 1)"
}

if port_in_use 8000; then
  echo "ERROR: Port 8000 is already in use on 127.0.0.1. Stop the existing process and retry." >&2
  exit 1
fi
if port_in_use 5173; then
  echo "ERROR: Port 5173 is already in use on 127.0.0.1. Stop the existing process and retry." >&2
  exit 1
fi

BACKEND_LOG="${TMPDIR:-/tmp}/ngfw_backend.log"
FRONTEND_LOG="${TMPDIR:-/tmp}/ngfw_frontend.log"
BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
    wait "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
  echo "Stopped Aurora Command backend and frontend."
}
trap cleanup EXIT INT TERM

echo "Starting Aurora Command Backend on http://127.0.0.1:8000 ..."
(cd "$REPO_ROOT" && "$VENV_PYTHON" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 >"$BACKEND_LOG" 2>&1) &
BACKEND_PID=$!

echo "Starting Aurora Command Frontend on http://127.0.0.1:5173 ..."
(cd "$FRONTEND_DIR" && npm run dev -- --host 127.0.0.1 --port 5173 >"$FRONTEND_LOG" 2>&1) &
FRONTEND_PID=$!

BACKEND_READY=0
for _ in $(seq 1 90); do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "ERROR: Backend exited early. Log tail:" >&2
    tail -n 30 "$BACKEND_LOG" >&2 || true
    exit 1
  fi
  if "$VENV_PYTHON" -c "import urllib.request, json, sys; d=json.loads(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).read()); sys.exit(0 if d.get('status')=='ok' and d.get('ml_engine_ready') else 1)" 2>/dev/null; then
    BACKEND_READY=1
    break
  fi
  sleep 0.5
done
if [ "$BACKEND_READY" -ne 1 ]; then
  echo "ERROR: Backend ML engine did not become ready in time." >&2
  tail -n 30 "$BACKEND_LOG" >&2 || true
  exit 1
fi

FRONTEND_READY=0
for _ in $(seq 1 40); do
  if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
    echo "ERROR: Frontend exited early. Log tail:" >&2
    tail -n 30 "$FRONTEND_LOG" >&2 || true
    exit 1
  fi
  if "$VENV_PYTHON" -c "import urllib.request, sys; r=urllib.request.urlopen('http://127.0.0.1:5173/', timeout=2); sys.exit(0 if r.status==200 else 1)" 2>/dev/null; then
    FRONTEND_READY=1
    break
  fi
  sleep 0.5
done
if [ "$FRONTEND_READY" -ne 1 ]; then
  echo "ERROR: Frontend did not become ready in time." >&2
  tail -n 30 "$FRONTEND_LOG" >&2 || true
  exit 1
fi

echo ""
echo "=========================================================="
echo "  AI-Driven NGFW - Aurora Command is READY"
echo "  Dashboard URL: http://127.0.0.1:5173/"
echo "  Backend API:   http://127.0.0.1:8000/docs"
echo "  Press Ctrl+C to stop both services cleanly."
echo "=========================================================="

if [ "$NO_BROWSER" -eq 0 ] && [ "$SMOKE_TEST" -eq 0 ] && [ "${NGFW_NO_BROWSER:-0}" != "1" ]; then
  if command -v open >/dev/null 2>&1; then
    open "http://127.0.0.1:5173/" >/dev/null 2>&1 || true
  fi
fi

if [ "$SMOKE_TEST" -eq 1 ]; then
  echo "Smoke test verified both services ready. Shutting down..."
  exit 0
fi

wait "$BACKEND_PID" "$FRONTEND_PID"
