# Recording walkthrough

Run each block in order when recording individual cases. For one command per full set, use [`scripts/run_benchmarks.sh`](../README.md#4-run-the-benchmark-optional) to run the set and export the report.

## 1. Stage the model

On your Mac:

```bash
python3 tests/preflight.py
docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

Use [the staging guide](staging.md) to set `IMAGE_DIGEST` and the live B300 rate in `.env` and run the preload commands. Capture the model revision and verification success. If using a separate staging pod, move the same volume to one B300 using the [pod settings](baseline.md#pod-settings).

## 2. Start the baseline server

**Server terminal** — leave this running:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
export RESULTS="$RESULTS/walkthrough"
nvidia-smi
mkdir -p "$RESULTS"
log=$(mktemp "$RESULTS/serve-console.XXXXXX")
VLLM_ENGINE_READY_TIMEOUT_S=1800 nohup bash scripts/serve.sh 65536 \
  >"$log" 2>&1 </dev/null &
tail -F "$log"
```

Show the B300 and the startup log. Wait for the API to be ready.

**Client terminal** — use this terminal for the benchmark blocks:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
export RESULTS="$RESULTS/walkthrough"
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-65536.* | head -n 1)"
bash scripts/smoke.sh
```

## 3. Record each baseline case

Start the baseline after the short completion and the 32,768-token smoke check pass.

Each command runs the four-request gate, warms up the selected case, then measures two passes of 32 requests with 256 output tokens each. Show the run IDs as they appear. If a case fails, use its printed JSON path to inspect the result.

### 8,192 input tokens, concurrency 1

```bash
bash scripts/bench.sh baseline --input-tokens 8192 --concurrency 1
```

### 8,192 input tokens, concurrency 4

```bash
bash scripts/bench.sh baseline --input-tokens 8192 --concurrency 4
```

### 32,768 input tokens, concurrency 1

```bash
bash scripts/bench.sh baseline --input-tokens 32768 --concurrency 1
```

### 32,768 input tokens, concurrency 4

```bash
bash scripts/bench.sh baseline --input-tokens 32768 --concurrency 4
```

### Show the results

```bash
cat "$RESULTS/baseline/summary.csv"
cat "$RESULTS/baseline/cost.csv"
```

Use the rows with `phase=baseline` for the performance table.

### Optional: run SPEED-Bench

Keep your current vLLM server at `65536` or `auto`. The wrapper prepares the default coding sample on first use and refreshes the report.

```bash
bash scripts/run_benchmarks.sh speed
```

If the wrapper asks you to run Pod setup, install the missing tools and retry from your benchmark terminal. [SPEED-Bench setup and retry](optional-benchmarks.md#if-the-speed-bench-tools-are-missing)

## 4. Record the FP8 context probes

**Server terminal:** [stop the baseline server](serve.md#restart-or-change-the-context-cap), then start vLLM with auto sizing:

```bash
log=$(mktemp "$RESULTS/serve-console.XXXXXX")
VLLM_ENGINE_READY_TIMEOUT_S=1800 nohup bash scripts/serve.sh auto \
  >"$log" 2>&1 </dev/null &
tail -F "$log"
```

In the client terminal, wait for `/health` to return HTTP 200. Read the effective token cap from `max_model_len` in the models response or from the new startup log. Enter that value at the prompt.

```bash
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-auto.* | head -n 1)"
curl -fsS -o /dev/null -w 'vLLM health: HTTP %{http_code}\n' "http://127.0.0.1:$PORT/health"
grep -Ei 'max.model.len|context length|KV cache' "$STARTUP_LOG"
curl -fsS "http://127.0.0.1:$PORT/v1/models"
read -r -p 'Effective server cap in tokens: ' EFFECTIVE_CAP
```

Each command defaults to one completion at concurrency 1. Add `--context-requests 5` for five sequential requests at the selected size. The cap must leave room for 256 output tokens and 1,024 extra tokens. Near 1M adapts to the effective cap and skips if fewer than 983,040 input tokens fit.

### 128K input

```bash
bash scripts/bench.sh context --cap "$EFFECTIVE_CAP" --context-size 128k
```

### 256K input

```bash
bash scripts/bench.sh context --cap "$EFFECTIVE_CAP" --context-size 256k
```

### Near 1M input

```bash
bash scripts/bench.sh context --cap "$EFFECTIVE_CAP" --context-size near-1m
```

### Show the largest successful input

```bash
python3 - "$RESULTS/context" <<'PY'
import json
from pathlib import Path
import sys

summaries = [json.loads(path.read_text()) for path in Path(sys.argv[1]).glob("context-summary-*.json")]
successful = [row["largest_successful_input"] for row in summaries if row["largest_successful_input"]]
print("Largest successful input:", max(successful, default="none"))
PY
```

Use a fresh results subdirectory in both terminals for each recording session so this comparison only covers the current session.

## 5. Export and copy the results

In the Pod client terminal, export the same `$RESULTS` directory you used for the runs. This creates `results.json` and `results.html` alongside the raw results and logs.

```bash
python3 scripts/export_report.py "$RESULTS"
```

Send the whole results directory. Keep this terminal open for the transfer. [Runpod file transfer](https://github.com/runpod/runpodctl#file-transfer)

```bash
(cd "$(dirname "$RESULTS")" && runpodctl send "$(basename "$RESULTS")")
```

On your Mac, receive it into a fresh backup directory. Replace the placeholder with the code printed by the Pod.

```bash
command -v runpodctl >/dev/null || brew install runpod/runpodctl/runpodctl
backup=$(mktemp -d "$HOME/Downloads/b300-results.XXXXXX")
cd "$backup"
runpodctl receive '<code printed by the Pod>'
find "$backup" -name results.html -print
```

Open the HTML report and verify that the raw JSON, cost CSVs, and startup logs came across. Copy the staging log separately if it was saved outside `$RESULTS`.

If you’re testing [Pi](../README.md#6-connect-a-coding-agent-optional), do that before releasing the GPU. Record the billed B300 compute, staging, storage, and credits separately from the per-run estimates. [Results and costs](results.md)
