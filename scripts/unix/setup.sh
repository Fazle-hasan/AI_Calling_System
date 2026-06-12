#!/usr/bin/env bash
# ==============================================================
#  AI Calling Agent - One-time local setup (macOS / Linux)
#  Usage:
#    ./scripts/unix/setup.sh
#    ./scripts/unix/setup.sh --skip-env
#    ./scripts/unix/setup.sh --skip-verify
# ==============================================================
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
FRONTEND_DIR="$PROJECT_ROOT/frontend"
BACKEND_VENV_NAME="${BACKEND_VENV:-.venv}"
VENV_DIR="$BACKEND_DIR/$BACKEND_VENV_NAME"
VENV_PYTHON="$VENV_DIR/bin/python"
VENV_PIP="$VENV_DIR/bin/pip"

SKIP_ENV=false
SKIP_VERIFY=false

for arg in "$@"; do
  case "$arg" in
    --skip-env) SKIP_ENV=true ;;
    --skip-verify) SKIP_VERIFY=true ;;
    -h|--help)
      echo "Usage: ./scripts/unix/setup.sh [--skip-env] [--skip-verify]"
      echo "  --skip-env     Do not copy .env.example → .env"
      echo "  --skip-verify  Skip backend import check"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (try --help)"
      exit 1
      ;;
  esac
done

require_cmd() {
  local name="$1"
  if ! command -v "$name" >/dev/null 2>&1; then
    echo "[setup] ERROR: '$name' not found. Install it and re-run."
    exit 1
  fi
}

echo "[setup] project root: $PROJECT_ROOT"
echo

require_cmd python3
require_cmd node
require_cmd npm

PY_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_MAJOR="${PY_VERSION%%.*}"
PY_MINOR="${PY_VERSION#*.}"
if [[ "$PY_MAJOR" -lt 3 ]] || { [[ "$PY_MAJOR" -eq 3 ]] && [[ "$PY_MINOR" -lt 11 ]]; }; then
  echo "[setup] ERROR: Python 3.11+ required (found $PY_VERSION)"
  exit 1
fi
echo "[setup] python $PY_VERSION OK"

NODE_VERSION="$(node -p 'process.versions.node')"
echo "[setup] node $NODE_VERSION OK"
echo

if [[ "$SKIP_ENV" == false ]]; then
  if [[ -f "$PROJECT_ROOT/.env" ]]; then
    echo "[setup] .env already exists — leaving unchanged"
  else
    if [[ ! -f "$PROJECT_ROOT/.env.example" ]]; then
      echo "[setup] ERROR: .env.example not found"
      exit 1
    fi
    cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
    echo "[setup] copied .env.example → .env (edit with your keys)"
  fi
else
  echo "[setup] skipping .env copy (--skip-env)"
fi
echo

echo "[setup] backend: creating venv at backend/$BACKEND_VENV_NAME"
if [[ ! -d "$VENV_DIR" ]]; then
  (cd "$BACKEND_DIR" && python3 -m venv "$BACKEND_VENV_NAME")
  echo "[setup] venv created"
else
  echo "[setup] venv already exists — reusing"
fi

echo "[setup] backend: pip install -r requirements.txt"
"$VENV_PIP" install -r "$BACKEND_DIR/requirements.txt"
echo

echo "[setup] frontend: npm install"
(cd "$FRONTEND_DIR" && npm install)
echo

if [[ "$SKIP_VERIFY" == false ]]; then
  echo "[setup] verifying backend imports"
  (
    cd "$BACKEND_DIR"
    "$VENV_PYTHON" -c "from src.main import app; print('[setup] backend OK —', len(app.routes), 'routes')"
  )
  echo
fi

echo "========================================"
echo " Setup complete."
echo "========================================"
echo
echo "Next steps:"
echo "  1. Edit .env with your API keys (see .env.example tiers)"
echo "  2. Tier 2+: run Supabase migrations in SQL editor"
echo "     - supabase/migrations/001_init.sql"
echo "     - supabase/migrations/002_plivo_to_vapi.sql"
echo "  3. Start services: ./scripts/unix/start.sh"
echo
echo "Full guide: SETUP.md and scripts/SETUP.md"
