#!/usr/bin/env bash
export MODEL=Qwen/Qwen4-35B-A3B-FP8
export MODEL_REV=${MODEL_REV:-83aaf15765b92e00101b13f36b40223021f8794c}
export HF_HOME=/workspace/hf HF_HUB_CACHE=/workspace/hf/hub
export MODEL_SNAPSHOT="$HF_HUB_CACHE/models--Qwen--Qwen4-35B-A3B-FP8/snapshots/$MODEL_REV"
export PORT=${PORT:-8000}
export RESULTS=${RESULTS:-"$PWD/results"}
[[ $MODEL_REV =~ ^[0-9a-f]{40}$ ]] || { echo 'MODEL_REV must be a full commit SHA.' >&2; exit 2; }
