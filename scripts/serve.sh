#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/config.sh"
cap=${1:-auto}
mode=${2:-}
if [[ $# -gt 2 || ( $cap != 65536 && $cap != auto ) || ( -n $mode && $mode != --agent ) ]]; then
  echo 'Usage: bash scripts/serve.sh [auto|65536] [--agent] (default: auto)' >&2
  exit 2
fi
[[ ${IMAGE_DIGEST:-} =~ ^sha256:[0-9a-f]{64}$ ]] || { echo 'Set IMAGE_DIGEST to the digest used to create the pod.' >&2; exit 2; }
test -f "$HF_HUB_CACHE/models--Qwen--Qwen4-35B-A3B-FP8/verified-$MODEL_REV"
test -s "$MODEL_SNAPSHOT/config.json"
gpu=$(nvidia-smi --query-gpu=name --format=csv,noheader)
[[ $gpu == *B300* && $gpu != *$'\n'* ]] || { echo 'Expose exactly one NVIDIA B300.' >&2; exit 2; }
export HF_HUB_OFFLINE=1 VLLM_USE_RUST_FRONTEND=1
mkdir -p "$RESULTS"
log=$(mktemp "$RESULTS/startup-${cap}.XXXXXX")
cmd=(vllm serve "$MODEL" --revision "$MODEL_REV" --code-revision "$MODEL_REV"
  --tokenizer "$MODEL_SNAPSHOT" --served-model-name "$MODEL"
  --host 127.0.0.1 --port "$PORT" --tensor-parallel-size 1
  --trust-remote-code --enable-prefix-caching --max-model-len "$cap"
  --disable-flashinfer-autotune --kv-cache-dtype nvfp4 --attention-config.indexer_kv_dtype fp8
  --generation-config vllm
  --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true}')
if [[ $mode == --agent ]]; then
  cmd+=(--enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4)
fi
printf 'Startup log: %s\n' "$log"
{
  printf 'image=vllm/vllm-openai@%s\nrevision=%s\n' "$IMAGE_DIGEST" "$MODEL_REV"
  nvidia-smi
  free -h
  vllm --version
  printf 'command:'; printf ' %q' "${cmd[@]}"; printf '\n'
  date -u +%FT%TZ
  "${cmd[@]}"
} > >(tee -a "$log") 2>&1
