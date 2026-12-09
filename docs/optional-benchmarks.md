# Optional benchmarks

Use the same Pod and `.env` as the [baseline](../README.md#4-run-the-benchmark-optional). The commands below refresh the report after each set.

## SPEED-Bench

Run on the B300 with the current vLLM server at either `auto` or `65536`:

```bash
bash scripts/run_benchmarks.sh speed
```

The wrapper uses the tools installed by `scripts/setup_pod.sh` to download the pinned dataset and save a 12-prompt coding sample to `data/speed-coding.jsonl` on first use. Later runs reuse that file. [Dataset terms](https://huggingface.co/datasets/nvidia/SPEED-Bench)

### If the SPEED-Bench tools are missing

If the wrapper prints `Run bash scripts/setup_pod.sh to install the SPEED-Bench tools.`, run setup in a second Pod terminal and retry. You can leave vLLM running. This example uses the same report directory as the `agent-auto` context run.

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
export RESULTS="$PWD/results/agent-auto"

bash scripts/setup_pod.sh &&
  bash scripts/run_benchmarks.sh speed
```

Setup installs the Hugging Face CLI and PyArrow into the repo’s `.venv`. The benchmark prepares the sample and refreshes `$RESULTS/results.html`.

### Use a different sample

To build a different sample, activate `.venv` and choose a new JSONL filename.

```bash
python -m pip install pyarrow
SPEED_REV=fa4e669bee2a4393c56aa8ed05a7c667897f9590
SPEED_PARQUET=$(hf download nvidia/SPEED-Bench qualitative/test-00000-of-00001.parquet --repo-type dataset --revision "$SPEED_REV" --quiet)
python scripts/prepare_speed.py "$SPEED_PARQUET" --list-categories
python scripts/prepare_speed.py "$SPEED_PARQUET" data/speed-writing.jsonl --category writing --num-prompts 12
```

A category is the type of prompt. This revision has enough usable prompts in `coding`, `writing`, `qa` (question answering), `rag`, and `multilingual`. Use `--list-categories` to see usable counts. Set `--num-prompts` to 4–16 (default 8). Omit `--category` to allow any category, and use a new JSONL filename for each sample.

Use `bash scripts/run_benchmarks.sh speed --speed-file data/speed-writing.jsonl` to benchmark that sample. The wrapper runs at concurrency 1 and 4. Keep the same context cap when comparing repeats. Report `results/speed/` separately as a reference check. The second concurrency case can reuse cached prefixes.

## FP8 context ceiling

If vLLM is already running with `auto`, go straight to the probes below. If you ran the baseline at `65536`, save it and [stop the current vLLM server](serve.md#restart-or-change-the-context-cap). Use `CONTEXT_CAP=auto` in the serving guide’s `nohup` launch, or start it in the foreground:

```bash
VLLM_ENGINE_READY_TIMEOUT_S=1800 bash scripts/serve.sh auto
```

Once vLLM is ready, run five requests per context size and export the report.

```bash
bash scripts/run_benchmarks.sh context
```

The script reads the effective cap from `/v1/models`. If the API omits it, pass `--cap` with the verified token cap from the startup log. One request runs at a time at 128K, 256K, and near 1M. Targets must leave room for 256 output tokens and 1,024 extra tokens. Find the largest successful input in `results/context/context-summary-*.json`.

This schedules up to 15 requests. Each request gets its own seed, run ID, metrics, and cost row. Compare latency across the repeated requests for each size. The per-request p50 and p95 columns show that individual request’s latency.

For a quick fit check, run one request per size.

```bash
bash scripts/run_benchmarks.sh context --context-requests 1
```
