# Optional benchmarks

Run these from the staged checkout. On the B300, use the same exported environment as the [baseline](../README.md#3-run-the-benchmark).

## SPEED-Bench reference check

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

## FP8 context ceiling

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
