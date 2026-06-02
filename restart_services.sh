#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

"$PROJECT_ROOT/stop_services.sh"
sleep 1
"$PROJECT_ROOT/start_services.sh"
