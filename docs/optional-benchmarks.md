# Optional benchmarks

Use the same pod and exported `.env` as the [baseline](../README.md#4-run-the-benchmark-optional).

## SPEED-Bench

Prepare a sample on the staging pod with `.venv` active. [Dataset terms](https://huggingface.co/datasets/nvidia/SPEED-Bench)

```bash
python -m pip install pyarrow
SPEED_REV=fa4e669bee2a4393c56aa8ed05a7c667897f9590
SPEED_PARQUET=$(hf download nvidia/SPEED-Bench qualitative/test-00000-of-00001.parquet --repo-type dataset --revision "$SPEED_REV" --quiet)
python scripts/prepare_speed.py "$SPEED_PARQUET" --list-categories
python scripts/prepare_speed.py "$SPEED_PARQUET" data/speed-coding.jsonl --category coding --num-prompts 12
```

A category is the type of prompt. This revision has enough usable prompts in `coding`, `writing`, `qa` (question answering), `rag`, and `multilingual`. Use `--list-categories` to see usable counts. Set `--num-prompts` to 4–16 (default 8). Omit `--category` to allow any category, and use a new JSONL filename for each sample.

Run on the B300 with the baseline server still running:

```bash
bash scripts/bench.sh speed \
  --speed-file data/speed-coding.jsonl \
  --speed-revision fa4e669bee2a4393c56aa8ed05a7c667897f9590 \
  --speed-license nvidia-evaluation-dataset-license
```

This runs the same sample at concurrency 1 and 4. Report `results/speed/` separately as a reference check. The second run can reuse cached prefixes.

## FP8 context ceiling

Save the baseline, stop vLLM with Ctrl-C, and restart it in the server terminal:

```bash
bash scripts/serve.sh auto
```

In the client terminal, get the effective cap from the new startup log:

```bash
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-auto.* | head -n 1)"
grep -Ei 'max.model.len|context length|KV cache' "$STARTUP_LOG"
read -r -p 'Effective token cap: ' EFFECTIVE_CAP
bash scripts/bench.sh context --cap "$EFFECTIVE_CAP"
```

One request runs at a time at 128K, 256K, and near 1M. Targets must leave room for 256 output tokens and 1,024 extra tokens. Find the largest successful input in `results/context/context-summary-*.json`.
