#!/usr/bin/env bash
set -euo pipefail

usage() {
  echo 'Usage: bash scripts/stop.sh [PID]'
  echo 'Stop a vllm serve process owned by the current user and wait for it to exit.'
}

requested_pid=${1:-}
if [[ $# -gt 1 || ( $# -eq 1 && ! $requested_pid =~ ^[1-9][0-9]*$ ) ]]; then
  if [[ $# -eq 1 && ( $requested_pid == -h || $requested_pid == --help ) ]]; then
    usage
    exit 0
  fi
  usage >&2
  exit 2
fi

# A console script may appear directly or as python /path/to/vllm serve.
candidates=$(ps -ww -u "$(id -u)" -o pid=,args= | awk '
  function name(path) { sub(/^.*\//, "", path); return path }
  (name($2) == "vllm" && $3 == "serve") ||
  (tolower(name($2)) ~ /^python([0-9]+([.][0-9]+)?)?$/ && name($3) == "vllm" && $4 == "serve") { print $1 }
')

if [[ -n $requested_pid ]]; then
  if ! grep -Fxq -- "$requested_pid" <<< "$candidates"; then
    printf 'PID %s is not a vllm serve process owned by this user.\n' "$requested_pid" >&2
    exit 2
  fi
  pid=$requested_pid
elif [[ -z $candidates ]]; then
  echo 'No vllm serve process found.'
  exit 0
elif [[ $candidates == *$'\n'* ]]; then
  printf 'Multiple vLLM servers found. Run bash scripts/stop.sh PID with one of these PIDs:\n%s\n' "$candidates" >&2
  exit 2
else
  pid=$candidates
fi

process_start() {
  ps -p "$1" -o stat= -o lstart= | awk 'NF && $1 !~ /^Z/ { $1 = ""; print }'
}

started=$(process_start "$pid") || started=
if [[ -z $started ]]; then
  printf 'vLLM PID %s has already exited.\n' "$pid"
  exit 0
fi

kill -TERM -- "$pid"
printf 'Sent SIGTERM to vLLM PID %s. Waiting for shutdown.\n' "$pid"
deadline=$((SECONDS + 60))
while current=$(process_start "$pid") && [[ $current == "$started" ]]; do
  if (( SECONDS >= deadline )); then
    printf 'vLLM PID %s is still shutting down after 60 seconds. Check again before relaunching.\n' "$pid" >&2
    exit 1
  fi
  sleep 1
done
printf 'vLLM PID %s stopped.\n' "$pid"
