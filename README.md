# Qwen4-35B-A3B FP8 on one Runpod B300

Deploy the pinned FP8 model and benchmark 8,192- and 32,768-token prompts at concurrency 1 and 4. Each case runs 32 requests per pass, two passes, and 256 output tokens per request.

[Just run the model](docs/serve.md) for setup and a sample completion.

## Runpod template

Use a custom Pod template with these settings.

| Setting | Value |
| --- | --- |
| GPU | 1 × NVIDIA B300 |
| Image | `vllm/vllm-openai:qwen4`, pinned as `vllm/vllm-openai@sha256:<digest>` |
| Network volume | Mount the staged volume at `/workspace` |
| Docker entrypoint | `["/bin/bash","-lc"]` |
| Docker start command | `["exec sleep infinity"]` |

See [how to resolve the image digest](docs/staging.md#configure-on-your-mac) and [pod settings](docs/baseline.md#pod-settings).

## 1. Prepare the model

From a clean checkout on your Mac, with Bash and Python 3.9+:

```bash
python3 tests/preflight.py
cp .env.example .env
```

Follow [Stage the model](docs/staging.md) to fill in `.env`, copy the checkout to `/workspace`, and verify the model cache.

## 2. Start vLLM

Attach the staged volume to one B300 and use the digest-qualified NVIDIA image. See [Pod settings](docs/baseline.md#pod-settings) for the entrypoint and private terminal setup.

In the first pod terminal:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
findmnt --mountpoint /workspace
set -a
. ./.env
set +a
bash scripts/serve.sh 65536
```

The launcher follows the [vLLM B300 serving recipe](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B?hardware=b300). The Runpod setup starts inside the pod, reuses the pinned cache, and uses a 65,536-token baseline cap.

<details>
<summary>vLLM Docker command for reference</summary>

```bash
docker run --gpus all \
  --privileged --ipc=host -p 8000:8000 \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  -e VLLM_USE_RUST_FRONTEND=1 \
  vllm/vllm-openai:qwen4 Qwen/Qwen4-35B-A3B-FP8 \
  --trust-remote-code \
  --enable-prefix-caching \
  --tensor-parallel-size 1 \
  --max-model-len auto \
  --disable-flashinfer-autotune \
  --kv-cache-dtype nvfp4 \
  --attention-config.indexer_kv_dtype fp8 \
  --enable-auto-tool-choice \
  --tool-call-parser qwen4 \
  --reasoning-parser qwen4 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true}'
```

</details>

## 3. Run the benchmark

Once the server is ready, open a second terminal in the same pod:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
export STARTUP_LOG="$(ls -t "$RESULTS"/startup-65536.* | head -n 1)"
bash scripts/smoke.sh && bash scripts/bench.sh baseline
```

The runner checks four tiny requests, warms up each case, and saves per-attempt JSON, `summary.csv`, and `cost.csv` under `results/baseline/`.

Export the [JSON and HTML report](docs/results.md#export-json-and-html) after the run.

## Script reference

| Script | Use |
| --- | --- |
| [`preload.sh`](scripts/preload.sh) | Download and verify the pinned FP8 checkpoint. |
| [`serve.sh`](scripts/serve.sh) | Start vLLM on one B300 with a 65,536-token cap or `auto`. |
| [`expose.sh`](scripts/expose.sh) | Start the optional authenticated [HTTPS gateway](docs/serve.md#expose-inference-over-https). |
| [`smoke.sh`](scripts/smoke.sh) | Check the API and send a short completion. |
| [`bench.sh`](scripts/bench.sh) | Run the baseline, SPEED-Bench, or context probes. Use `--help` for options. |
| [`prepare_speed.py`](scripts/prepare_speed.py) | Build a SPEED-Bench sample by category and prompt count. |
| [`export_report.py`](scripts/export_report.py) | Export combined JSON and render an offline HTML report. |
| [`config.sh`](scripts/config.sh) | Shared model, cache, and port settings. Loaded by the shell scripts. |
| [`runner.py`](scripts/runner.py) | Runs benchmark attempts and writes JSON, metrics, and costs. Called by the shell scripts. |

## Guides

- [Recording walkthrough with one command per case](docs/walkthrough.md)
- [Baseline settings and reruns](docs/baseline.md)
- [Optional SPEED-Bench and context tests](docs/optional-benchmarks.md)
- [Results, billing, and backup](docs/results.md)

The Mac preflight passed with [synthetic test data](tests/fixture.vllm.json). B300 measurements and actual costs are pending.
