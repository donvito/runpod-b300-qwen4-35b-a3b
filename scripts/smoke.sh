#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/config.sh"
exec python3 "$(dirname "$0")/runner.py" smoke "$@"
