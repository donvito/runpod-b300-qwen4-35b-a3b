# Recording walkthrough

Run each block in order. The four baseline blocks and three context blocks can also be recorded individually.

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
bash scripts/serve.sh 65536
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

Use the rows with `phase=baseline` for the performance table. If recording [SPEED-Bench](optional-benchmarks.md#speed-bench), run it now while the baseline server is still running.

## 4. Record the FP8 context probes

**Server terminal:** press Ctrl-C, then start vLLM with auto sizing:

```bash
bash scripts/serve.sh auto
```

**Client terminal:** once vLLM is ready, read the effective token cap from the new startup log or `max_model_len` in the models response. Enter that value at the prompt:

```bash
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-auto.* | head -n 1)"
grep -Ei 'max.model.len|context length|KV cache' "$STARTUP_LOG"
curl -fsS "http://127.0.0.1:$PORT/v1/models"
read -r -p 'Effective server cap in tokens: ' EFFECTIVE_CAP
```

Each command sends one completion at concurrency 1 if the cap leaves room for 256 output tokens and 1,024 extra tokens. Near 1M adapts to the effective cap and skips if fewer than 983,040 input tokens fit.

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

## 5. Close the walkthrough

Copy `$RESULTS` and the staging log to private storage before releasing the GPU. Show the billed B300 compute, staging, storage, and credits separately from the per-run estimates. [Results and backup](results.md)
