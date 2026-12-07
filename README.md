# Qwen4-35B-A3B FP8 on one Runpod B300

This project measures how input length and concurrency affect one B300 serving `Qwen/Qwen4-35B-A3B-FP8`. Live measurements and billing totals are pending. The [test fixture](tests/fixture.vllm.json) contains synthetic test data.

The server uses the NVIDIA Qwen4 vLLM image and follows the blog's Rust frontend, NVFP4 KV cache, FP8 indexer, MTP with three draft tokens and index sharing, prefix caching, and disabled FlashInfer autotuning. The baseline sets a 65,536-token cap, uses the image's generic generation defaults with explicit benchmark sampling, and leaves tool calling and reasoning parsing disabled. [vLLM B300 recipe](https://vllm.ai/blog/2026-12-04-qwen4-35b-a3b)

## 1. Prepare from a clean checkout

From the checkout on your Mac, with Python 3.9+ and Bash available:

```bash
python3 tests/preflight.py
cp .env.example .env
docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

The last command uses Docker Buildx to read the registry manifest without pulling the image. Copy the `linux/amd64` manifest digest into `IMAGE_DIGEST` in `.env`. If the tag resolves directly to a single linux/amd64 image, use its top-level digest. Use `vllm/vllm-openai@sha256:…` as the pod image and confirm the digest in its configuration or pull log. The server records that deployment digest from `.env` with the GPU, vLLM version, and full command.

The example pins the [FP8 snapshot and tokenizer](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8/tree/83aaf15765b92e00101b13f36b40223021f8794c) to `83aaf15765b92e00101b13f36b40223021f8794c`. Review the pinned model code before using `--trust-remote-code`. Keep the revision and digest with the results. Changing either starts a new benchmark configuration.

Check B300 availability and the live USD/hour rate in Runpod Secure Cloud. In the same data center, use the runbook's 250 GB standard network volume mounted at `/workspace` on a CPU staging pod and later on the B300. Set `GPU_RATE_USD_PER_HOUR` in `.env` to the numeric B300 rate. Keep the pod ID, region, live rate evidence and timestamps in a private run log. Verify CPU and B300 availability, host RAM for the N-gram table, and the storage deadline before starting. [Runpod network volumes](https://docs.runpod.io/storage/network-volumes)

Copy the checkout to `/workspace/runpod-b300-qwen4-35b-a3b` on the staging pod. For direct SSH, substitute the values from Runpod's Connect panel:

```bash
export STAGING_SSH='root@STAGING_HOST'
export STAGING_PORT='STAGING_SSH_PORT'
tar -czf - README.md .gitignore .env.example scripts tests \
  | ssh -p "$STAGING_PORT" "$STAGING_SSH" 'mkdir -p /workspace/runpod-b300-qwen4-35b-a3b && tar -xzf - -C /workspace/runpod-b300-qwen4-35b-a3b'
scp -P "$STAGING_PORT" .env "$STAGING_SSH:/workspace/runpod-b300-qwen4-35b-a3b/.env"
```

On the staging pod:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
findmnt --mountpoint /workspace
df -h /workspace
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -U huggingface_hub
hf cache verify --help
set -a
. ./.env
set +a
bash scripts/preload.sh
```

Preload downloads and verifies the entire pinned snapshot, including the N-gram data, under `/workspace/hf/hub`. It writes a verification marker only after the integrity check passes and captures download and verification times in `results/preload.*`. If authorization is required, inject `HF_TOKEN` through Runpod secrets. Check the log and record the staging rate and runtime before releasing the staging pod.

## 2. Launch the baseline

Attach the same volume to a single-B300 pod using the digest-qualified NVIDIA image. Use an interactive container with the image entrypoint overridden so you can start and restart vLLM in a pod terminal. When configuring a pod through fields that expose Docker entrypoint and command separately, set `dockerEntrypoint` to `["/bin/bash","-lc"]` and `dockerStartCmd` to `["exec sleep infinity"]`. A start-command override alone leaves the original entrypoint in place. Use the private pod terminal or SSH access and keep API port 8000 private. [Runpod pod documentation](https://docs.runpod.io/pods/overview)

In the first pod terminal:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
findmnt --mountpoint /workspace
set -a
. ./.env
set +a
bash scripts/serve.sh 65536
```

The launcher prints the unique startup log path. Record the ready timestamp once the server starts accepting requests. The log contains the preceding UTC launch timestamp and the engine configuration. The server uses the verified snapshot in offline mode.

In a second terminal inside the same pod:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-65536.* | head -n 1)"
vllm bench serve --help
curl -fsS "http://127.0.0.1:$PORT/health"
curl -fsS "http://127.0.0.1:$PORT/v1/models"
bash scripts/smoke.sh && bash scripts/bench.sh baseline
```

Compare the help to the runner's flags before the production run, especially `--ready-check-timeout-sec` and the result-saving flags. Smoke checks health and model identity and sends one short completion. The baseline runner first requires four tiny completions to succeed at concurrency 4, then runs the cases below. Warmup uses one short batch at each cell's target input length and concurrency, with an independent seed and cost row. Reruns get new IDs and a new default seed sequence. Use `--seed N` only to replay a recorded sequence, preferably on a fresh server to avoid prefix hits.

| Target input tokens | Concurrency | Requests per pass | Default passes | Target output |
| ---: | ---: | ---: | ---: | ---: |
| 8,192 | 1 | 32 | 2 | 256 |
| 8,192 | 4 | 32 | 2 | 256 |
| 32,768 | 1 | 32 | 2 | 256 |
| 32,768 | 4 | 32 | 2 | 256 |

Synthetic prompts are generated at runtime with `vllm bench serve` and zero length jitter. Sampling uses temperature 0 and ignores EOS. Report actual token counts from the detailed results, since rendering and tokenization can affect lengths. The client runs on pod loopback for every case. If a run fails, inspect its JSON and log before rerunning. `--passes 1` runs a single pass per cell, and `--timeout SECONDS` overrides the default 1,800-second per-attempt limit.

## 3. Optional SPEED-Bench reference check

While staging and after reviewing the dataset and source terms, prepare a private sample from the pinned qualitative split. The helper selects the first eight unmasked single-turn examples in question-ID order. `pyarrow` is used only for this preparation step. [Dataset card and terms](https://huggingface.co/datasets/nvidia/SPEED-Bench)

```bash
# In the staging checkout with .venv activated
python -m pip install pyarrow
export SPEED_REV=fa4e669bee2a4393c56aa8ed05a7c667897f9590
SPEED_PARQUET=$(hf download nvidia/SPEED-Bench qualitative/test-00000-of-00001.parquet \
  --repo-type dataset --revision "$SPEED_REV" --quiet)
python scripts/prepare_speed.py "$SPEED_PARQUET" data/speed.jsonl
```

With the baseline server still running:

```bash
bash scripts/bench.sh speed \
  --speed-file data/speed.jsonl \
  --speed-revision fa4e669bee2a4393c56aa8ed05a7c667897f9590 \
  --speed-license nvidia-evaluation-dataset-license
```

The vLLM custom JSONL route runs the same small sample at c1 and c4 with chat formatting, temperature 1.0, top-p 0.95, top-k 20, and a 256-token cap with EOS enabled. The runner records the sample IDs, file hash, revision, and detailed input lengths. Repeated prompts can benefit from prefix cache on the second pass. This is a reference check with its own sample and setup. The blog's 514 tok/s at c1 is reported per request, while `output_throughput` here is aggregate. [vLLM benchmark CLI](https://docs.vllm.ai/en/stable/benchmarking/cli/)

## 4. Optional FP8 context ceiling

Save the baseline first. Stop the vLLM process in the server terminal with Ctrl-C and restart it with the same image, revision, and cache settings:

```bash
bash scripts/serve.sh auto
```

In the second pod terminal, record the restart-to-ready time and confirm the effective cap from the engine startup log. If `/v1/models` reports `max_model_len`, corroborate it there.

```bash
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-auto.* | head -n 1)"
rg -i 'max.model.len|context length|KV cache' "$STARTUP_LOG"  # or inspect the log with less
curl -fsS "http://127.0.0.1:$PORT/v1/models"
read -r -p 'Effective token cap reported by the restarted server: ' EFFECTIVE_CAP
bash scripts/bench.sh context --cap "$EFFECTIVE_CAP"
```

This sends one new raw token-ID completion at a time, targeting 131,072, 262,144, and up to 1,047,296 input tokens. It reserves 256 output tokens and 1,024 additional tokens for formatting or cap headroom. The raw endpoint adds no chat template. Near 1M is attempted only if at least 983,040 input tokens fit. Each attempt checks streamed token usage and writes its observed prompt and output counts, timings, and cost. `context-summary-*.json` records skipped cases and the largest fully successful input for that invocation. Treat the result as a single-request capacity check.

## 5. Results and billing

Each mode writes its own `cost.csv` and `summary.csv` under `results/baseline`, `results/speed`, or `results/context`. A row joins to `<run_id>.json` by `run_id`. The native detailed `<run_id>.vllm.json` and client log are retained whenever produced. Empty counts on an early failure indicate unavailable request accounting. A record still marked `started` after a hard kill should be reconciled from timestamps and pod logs.

Use rows with `phase=baseline` and `exit_code=0` for the main table. Keep both passes visible. Report completed/requested, errors, actual input range, total generated output tokens, aggregate output tokens/sec, and p50/p95 TTFT, TPOT, and end-to-end latency in milliseconds. vLLM metrics come from the measured request window. TTFT is time to first token and TPOT is time per output token after the first. The raw baseline counts generated tokens without a separate reasoning-token category. Context p50 and p95 are the same observation at each input because each attempt sends one completion.

Per-attempt estimated GPU cost is `elapsed_s × gpu_usd_hr ÷ 3600`. The timer covers the client command including its startup and result handling. It logs warmup and smoke separately and records nonzero client exits and incomplete results. For actual costs use the Runpod bill and keep the evidence in `billing/`.

| Actual billing item | Record from Console or invoice |
| --- | --- |
| B300 compute | UTC allocation window, billed time, rate, charge |
| CPU staging | UTC window, billed time, rate, charge |
| Network volume | Provisioned size, billed duration, charge |
| Container disk and other storage | Billed duration and charge |
| Total before credits | Actual charges for all categories |
| Credits applied and net paid | Applied credit and final net charge |

Use the local run log to account for GPU startup, context restart, idle time, and teardown outside the metered commands. Keep the sum of attempt estimates distinct from billed compute. Logs, caches, results, billing evidence, and local credentials belong in the ignored directories and `.env`.

## Backup before teardown

- Copy all mode directories, startup and staging logs, smoke response, and run notes to private storage outside Runpod.
- Save the image digest, model revision, launch flags, script snapshot, dataset manifest, and the live rate evidence. Add the final billing breakdown once charges settle.
- Open the backup locally and check all expected cases and run IDs against the JSON and CSV files. Release the GPU after export and retain the volume until you verify the backup. Redact secrets and account details before sharing.

## Verification status

The Mac preflight checks Bash syntax and runs the four-request gate and all eight measured passes against a fixture-writing stub. It verifies cost arithmetic and ID linkage for successful runs, a process failure, and a partial request failure, plus rejection of a missing rate. The actual container startup, offline load, endpoint calls, token counts, throughput, optional workloads, and billed costs still need the B300 run.
