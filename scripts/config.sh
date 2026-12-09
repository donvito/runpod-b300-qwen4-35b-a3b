#!/usr/bin/env bash
export MODEL=Qwen/Qwen4-35B-A3B-FP8
export MODEL_REV=${MODEL_REV:-aeea6b313e3ce2b4df043194bcb0aa3a5a25ec9c}
export HF_HOME=/workspace/hf HF_HUB_CACHE=/workspace/hf/hub
export MODEL_SNAPSHOT="$HF_HUB_CACHE/models--Qwen--Qwen4-35B-A3B-FP8/snapshots/$MODEL_REV"
export PORT=${PORT:-8000}
export RESULTS=${RESULTS:-"$PWD/results"}
[[ $MODEL_REV =~ ^[0-9a-f]{40}$ ]] || { echo 'MODEL_REV must be a full commit SHA.' >&2; exit 2; }
