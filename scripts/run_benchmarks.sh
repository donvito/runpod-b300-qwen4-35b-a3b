#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: bash scripts/run_benchmarks.sh [baseline|speed|context] [bench options]

  baseline  Run smoke checks and the full baseline matrix (default).
  speed     Run at concurrency 1 and 4 on auto or 65536.
            Downloads and prepares data/speed-coding.jsonl if missing.
            Use --speed-file to supply a different sample.
  context   Run 128K, 256K, and near-1M probes on a server started with auto.
            Runs 5 sequential requests per size. Override with --context-requests N.
            Reads max_model_len from /v1/models. Use --cap if it is absent.

Exports results.json and results.html after each set, including recorded failures.
Uses the running server. Set RESULTS for a separate report or STARTUP_LOG to
identify a specific launch. See scripts/bench.sh --help for benchmark options.
EOF
}

mode=${1:-baseline}
case "$mode" in
  -h|--help) usage; exit 0 ;;
  baseline|speed|context) ;;
  *) usage >&2; exit 2 ;;
esac
if [[ $# -gt 0 ]]; then
  shift
fi

scripts_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
for option in "$@"; do
  case "$option" in
    -h|--help) exec bash "$scripts_dir/bench.sh" "$mode" --help ;;
  esac
done

results_override=${RESULTS:-}
if [[ -f "$scripts_dir/../.env" ]]; then
  set -a
  source "$scripts_dir/../.env"
  set +a
fi
source "$scripts_dir/config.sh"
server_results=$RESULTS
export RESULTS=${results_override:-$RESULTS}

profiles=(65536)
defaults=()
case "$mode" in
  speed)
    profiles=(65536 auto)
    speed_file="$scripts_dir/../data/speed-coding.jsonl"
    speed_revision=fa4e669bee2a4393c56aa8ed05a7c667897f9590
    defaults=(--speed-file "$speed_file" --speed-revision "$speed_revision"
      --speed-license nvidia-evaluation-dataset-license)
    use_default_sample=true
    for option in "$@"; do
      case "$option" in
        --speed-file|--speed-file=*) use_default_sample=false; break ;;
      esac
    done
    if [[ $use_default_sample == true && ! -s $speed_file ]]; then
      (
        venv_bin="$scripts_dir/../.venv/bin"
        if [[ ! -x $venv_bin/hf || ! -x $venv_bin/python ]] ||
            ! "$venv_bin/python" -c 'import pyarrow.parquet' >/dev/null 2>&1; then
          echo 'Run bash scripts/setup_pod.sh to install the SPEED-Bench tools.' >&2
          exit 2
        fi
        echo 'Preparing the default SPEED-Bench coding sample from Hugging Face.'
        parquet=$("$venv_bin/hf" download nvidia/SPEED-Bench \
          qualitative/test-00000-of-00001.parquet --repo-type dataset \
          --revision "$speed_revision" --quiet)
        data_dir=$(dirname -- "$speed_file")
        mkdir -p -- "$data_dir"
        staging_dir=$(mktemp -d "$data_dir/.speed.XXXXXX")
        trap 'rm -rf -- "$staging_dir"' EXIT
        "$venv_bin/python" "$scripts_dir/prepare_speed.py" "$parquet" \
          "$staging_dir/sample.jsonl" --category coding --num-prompts 12
        mv -f -- "$staging_dir/sample.jsonl" "$speed_file"
      )
    fi
    ;;
  context)
    profiles=(auto)
    defaults=(--context-requests 5)
    has_cap=false
    for option in "$@"; do
      case "$option" in
        --cap|--cap=*) has_cap=true ;;
      esac
    done
    if [[ $has_cap == false ]]; then
      if ! cap=$(curl -fsS --max-time 5 "http://127.0.0.1:$PORT/v1/models" |
        python3 -c '
import json
import sys

for entry in json.load(sys.stdin)["data"]:
    if entry["id"] == sys.argv[1]:
        print(entry.get("max_model_len", ""))
        break
' "$MODEL"); then
        echo 'Could not read the running server cap. Check /health or pass --cap.' >&2
        exit 2
      fi
      if [[ ! $cap =~ ^[0-9]+$ ]]; then
        echo 'The server did not report max_model_len. Pass --cap from the startup log.' >&2
        exit 2
      fi
      defaults+=(--cap "$cap")
    fi
    ;;
esac

if [[ -z ${STARTUP_LOG:-} ]]; then
  for profile in "${profiles[@]}"; do
    for log in "$server_results"/startup-"$profile".* "$RESULTS"/startup-"$profile".*; do
      if [[ -f $log && ( -z ${STARTUP_LOG:-} || $log -nt $STARTUP_LOG ) ]]; then
        export STARTUP_LOG="$log"
      fi
    done
  done
fi

status=0
if [[ $mode == baseline ]]; then
  bash "$scripts_dir/smoke.sh" || status=$?
fi
if [[ $status == 0 ]]; then
  bash "$scripts_dir/bench.sh" "$mode" ${defaults[@]+"${defaults[@]}"} "$@" || status=$?
fi

if [[ -d $RESULTS ]]; then
  export_status=0
  python3 "$scripts_dir/export_report.py" "$RESULTS" || export_status=$?
  if [[ $status == 0 ]]; then
    status=$export_status
  fi
fi
exit "$status"
