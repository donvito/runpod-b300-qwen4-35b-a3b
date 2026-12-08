#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${PUBLIC_API_KEY:-} =~ ^[a-fA-F0-9]{64}$ ]]; then
  echo 'Set PUBLIC_API_KEY to a 64-character hex secret. Generate one with openssl rand -hex 32.' >&2
  exit 2
fi
if ! command -v caddy >/dev/null; then
  echo 'Install Caddy before starting the public gateway. See docs/serve.md.' >&2
  exit 2
fi
export PUBLIC_API_KEY

exec caddy run --config "$(dirname "$0")/Caddyfile" --adapter caddyfile
