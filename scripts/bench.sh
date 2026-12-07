#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/config.sh"
export HF_HUB_OFFLINE=1
exec python3 "$(dirname "$0")/runner.py" "$@"
