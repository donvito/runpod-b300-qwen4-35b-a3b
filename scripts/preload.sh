#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/config.sh"
if ! findmnt --mountpoint /workspace >/dev/null; then
  echo 'Attach the Runpod network volume at /workspace before preloading.' >&2
  exit 2
fi
mkdir -p "$RESULTS"
log=$(mktemp "$RESULTS/preload.XXXXXX")
{
  date -u +%FT%TZ
  hf version
  printf 'model=%s\nrevision=%s\n' "$MODEL" "$MODEL_REV"
  time hf download "$MODEL" --revision "$MODEL_REV" --cache-dir "$HF_HUB_CACHE"
  time hf cache verify "$MODEL" --revision "$MODEL_REV" --cache-dir "$HF_HUB_CACHE" \
    --fail-on-missing-files
  test -s "$MODEL_SNAPSHOT/model.safetensors.index.json"
  touch "$HF_HUB_CACHE/models--Qwen--Qwen4-35B-A3B-FP8/verified-$MODEL_REV"
  date -u +%FT%TZ
} 2>&1 | tee "$log"
