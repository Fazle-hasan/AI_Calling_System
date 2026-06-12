#!/usr/bin/env bash
# ==============================================================
#  AI Calling Agent - Stop Services (macOS / Linux)
#  Usage: ./scripts/unix/stop.sh
# ==============================================================
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUN_DIR="$PROJECT_ROOT/.run"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"

stop_by_pid_file() {
  local name="$1"
  local pid_file="$2"

  if [[ ! -f "$pid_file" ]]; then
    echo "[$name] no pid file"
    return
  fi

  local pid
  pid="$(cat "$pid_file")"

  if ! kill -0 "$pid" 2>/dev/null; then
    echo "[$name] pid $pid not running, cleaning up"
    rm -f "$pid_file"
    return
  fi

  echo "[$name] stopping pid $pid (and children)"
  # Kill the whole process group so child processes (next dev, uvicorn workers) die too.
  pkill -TERM -P "$pid" 2>/dev/null || true
  kill -TERM "$pid" 2>/dev/null || true

  for _ in {1..10}; do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.5
  done

  if kill -0 "$pid" 2>/dev/null; then
    echo "[$name] still alive, sending SIGKILL"
    pkill -KILL -P "$pid" 2>/dev/null || true
    kill -KILL "$pid" 2>/dev/null || true
  fi

  rm -f "$pid_file"
}

free_port() {
  local name="$1"
  local port="$2"

  local pids
  pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
  if [[ -n "$pids" ]]; then
    echo "[$name] killing leftover listeners on port $port: $pids"
    # shellcheck disable=SC2086
    kill -TERM $pids 2>/dev/null || true
    sleep 1
    pids="$(lsof -ti tcp:"$port" 2>/dev/null || true)"
    if [[ -n "$pids" ]]; then
      # shellcheck disable=SC2086
      kill -KILL $pids 2>/dev/null || true
    fi
  fi
}

stop_by_pid_file "backend"  "$RUN_DIR/backend.pid"
stop_by_pid_file "frontend" "$RUN_DIR/frontend.pid"

free_port "backend"  "$BACKEND_PORT"
free_port "frontend" "$FRONTEND_PORT"

echo "Services stopped."
