#!/usr/bin/env bash
# ==============================================================
#  AI Calling Agent - Restart Services (macOS / Linux)
#  Usage: ./scripts/unix/restart.sh
# ==============================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"$SCRIPT_DIR/stop.sh"
sleep 1
"$SCRIPT_DIR/start.sh"
