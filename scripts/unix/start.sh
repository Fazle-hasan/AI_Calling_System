#!/usr/bin/env bash
# ==============================================================
#  AI Calling Agent - Start Services (macOS / Linux)
#  First time? Run ./scripts/unix/setup.sh before this script.
#  Usage:
#    ./scripts/unix/start.sh
#    BACKEND_PORT=8001 FRONTEND_PORT=3001 ./scripts/unix/start.sh
# ==============================================================
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
FRONTEND_DIR="$PROJECT_ROOT/frontend"
RUN_DIR="$PROJECT_ROOT/.run"
LOG_DIR="$PROJECT_ROOT/logs"

# Backend venv hosts the Pipecat pipeline (Twilio + Deepgram STT + Gemini LLM
# + Smallest.ai TTS). Override with BACKEND_VENV=<name> if needed.
BACKEND_VENV_NAME="${BACKEND_VENV:-.venv}"
VENV_ACTIVATE="$BACKEND_DIR/$BACKEND_VENV_NAME/bin/activate"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

TIMESTAMP="$(date +%Y%m%d-%H%M%S)"

mkdir -p "$RUN_DIR" "$LOG_DIR"

is_running() {
  local pid_file="$1"
  [[ -f "$pid_file" ]] && kill -0 "$(cat "$pid_file")" 2>/dev/null
}

start_backend() {
  local pid_file="$RUN_DIR/backend.pid"
  local log_file="$LOG_DIR/backend-$TIMESTAMP.log"
  local log_link="$LOG_DIR/backend.log"

  if is_running "$pid_file"; then
    echo "[backend] already running (pid $(cat "$pid_file"))"
    return
  fi

  if [[ ! -f "$VENV_ACTIVATE" ]]; then
    echo "[backend] venv missing at $VENV_ACTIVATE"
    echo "[backend] create it:"
    echo "  cd backend && python3 -m venv $BACKEND_VENV_NAME && source $BACKEND_VENV_NAME/bin/activate && pip install -r requirements.txt"
    exit 1
  fi

  echo "[backend] starting on port $BACKEND_PORT using $BACKEND_VENV_NAME (logs: $log_file)"
  (
    cd "$BACKEND_DIR"
    # shellcheck disable=SC1090
    source "$VENV_ACTIVATE"
    nohup uvicorn src.main:app --host 0.0.0.0 --port "$BACKEND_PORT" --reload \
      >"$log_file" 2>&1 &
    echo $! >"$pid_file"
  )
  ln -sfn "$(basename "$log_file")" "$log_link"
  echo "[backend] pid $(cat "$pid_file")"
}

start_frontend() {
  local pid_file="$RUN_DIR/frontend.pid"
  local log_file="$LOG_DIR/frontend-$TIMESTAMP.log"
  local log_link="$LOG_DIR/frontend.log"

  if is_running "$pid_file"; then
    echo "[frontend] already running (pid $(cat "$pid_file"))"
    return
  fi

  if [[ ! -d "$FRONTEND_DIR/node_modules" ]]; then
    echo "[frontend] node_modules missing — run 'npm install' in frontend/ first"
    exit 1
  fi

  echo "[frontend] starting on port $FRONTEND_PORT (logs: $log_file)"
  (
    cd "$FRONTEND_DIR"
    PORT="$FRONTEND_PORT" nohup npm run dev >"$log_file" 2>&1 &
    echo $! >"$pid_file"
  )
  ln -sfn "$(basename "$log_file")" "$log_link"
  echo "[frontend] pid $(cat "$pid_file")"
}

start_backend
start_frontend

echo
echo "Services started."
echo "  backend  → http://localhost:$BACKEND_PORT  (tail: tail -f $LOG_DIR/backend.log)"
echo "  frontend → http://localhost:$FRONTEND_PORT (tail: tail -f $LOG_DIR/frontend.log)"
echo
echo "Commands:"
echo "  Stop:    ./scripts/unix/stop.sh"
echo "  Restart: ./scripts/unix/restart.sh"
