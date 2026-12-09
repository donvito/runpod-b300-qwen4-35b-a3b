# Optional benchmarks

Use the same Pod and `.env` as the [baseline](../README.md#4-run-the-benchmark-optional). The commands below refresh the report after each set.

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
bash scripts/run_benchmarks.sh speed
```

This uses `data/speed-coding.jsonl` at concurrency 1 and 4. Pass `--speed-file` for a different sample from the pinned revision. Report `results/speed/` separately as a reference check. The second run can reuse cached prefixes.

## FP8 context ceiling

Save the baseline and [stop the current vLLM server](serve.md#restart-or-change-the-context-cap). Use the `nohup` launch in the serving guide with `auto` in place of `65536`, or start it in the foreground:

```bash
VLLM_ENGINE_READY_TIMEOUT_S=1800 bash scripts/serve.sh auto
```

Once vLLM is ready, run all three context probes and export the report.

```bash
bash scripts/run_benchmarks.sh context
```

The script reads the effective cap from `/v1/models`. If the API omits it, pass `--cap` with the verified token cap from the startup log. One request runs at a time at 128K, 256K, and near 1M. Targets must leave room for 256 output tokens and 1,024 extra tokens. Find the largest successful input in `results/context/context-summary-*.json`.
