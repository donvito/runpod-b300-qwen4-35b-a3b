# Working with this repository

This repo serves and benchmarks `Qwen/Qwen4-35B-A3B-FP8` on **one NVIDIA B300** in Runpod Secure Cloud. The same setup supports ordinary inference and the benchmark. Follow the [README quick start](README.md#quick-start) in order. Steps 1–3 cover pod-local inference. Run the benchmark, expose HTTPS, or connect a coding agent only when requested.

## Plan the deployment

- Check availability and live pricing for the B300 and any staging resources. Confirm the target pod, volume, and budget before creating paid resources. Use the user’s approved budget.
- In Runpod Console, use **Storage → New Network Volume** to create a **250 GB Standard** volume in the B300’s data center. In **Pods → Deploy**, select that volume during pod creation and mount it at `/workspace`. Stage on a CPU pod when available, or use the B300 directly. [Runpod network volumes](https://docs.runpod.io/storage/network-volumes#network-volumes-for-pods)
- Before deploying the B300, use a machine with Docker CLI, Buildx, and Docker Hub access to resolve the `linux/amd64` digest of `vllm/vllm-openai:qwen4` with `docker buildx imagetools inspect vllm/vllm-openai:qwen4`. Use `vllm/vllm-openai@sha256:<digest>` for the B300 pod image.
- For a custom NVIDIA GPU template, paste `{"entrypoint":["/bin/bash","-lc"],"cmd":["exec sleep infinity"]}` into **Container Start Command**. Use the Web Terminal for serving and benchmarking.
- On a fresh or restarted Pod, follow [Pod setup](README.md#set-up-or-restore-the-pod) to install the tools and reuse the checkout on `/workspace`.

## Configure and stage

If needed, [clone the repo](README.md#1-clone-the-repo-and-prepare-runpod) first. On your Mac or an existing B300 pod with Bash and Python 3.9+, run `python3 tests/preflight.py`. Create `.env` from `.env.example` if it is missing. Set `IMAGE_DIGEST` to the deployed digest and confirm `MODEL_REV` is the reviewed full commit SHA. Set `GPU_RATE_USD_PER_HOUR` to the live rate when benchmarking.

Use the [staging guide](docs/staging.md) to copy the checkout and `.env` onto the volume and install the Hugging Face CLI. For direct B300 staging, put the reviewed checkout and `.env` at the same path on the B300 volume and run the staging commands there. In the staging terminal:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
findmnt --mountpoint /workspace
set -a
. ./.env
set +a
bash scripts/preload.sh
```

Check for successful verification before moving the volume or starting vLLM. Preload stores the snapshot in `/workspace/hf`. If the revision changes, rerun preload against the same cache before serving.

## Serve and verify

In the B300 server terminal:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
nvidia-smi -L
findmnt --mountpoint /workspace
set -a
. ./.env
set +a
```

Use the [README launch block](README.md#2-start-vllm) to run vLLM with `nohup` and a 30-minute readiness timeout. Use `auto` for inference by default. Set `CONTEXT_CAP=65536` before starting the synthetic baseline. SPEED-Bench can use either cap.

Wait for the server to be ready. In a second pod terminal, load the same `.env` and check `/health`, `/v1/models`, and a sample completion. Use the [serve guide](docs/serve.md#3-send-a-prompt) for the exact request. Report success only after a completion returns from the expected model.

## Benchmark on request

Use the baseline server without `--agent`. The convenience script runs the smoke checks, benchmarks, and report export. Set `STARTUP_LOG` to the log printed by the launcher if it differs from the latest matching startup log in the results directory.

```bash
bash scripts/run_benchmarks.sh baseline
```

Keep benchmark flags, model revision, and image digest consistent across comparisons. For one-case commands, SPEED-Bench, or an `auto` context run, use the [walkthrough](docs/walkthrough.md) and [optional benchmark guide](docs/optional-benchmarks.md). Record live results separately from Mac fixtures. Back up the [results and costs](docs/results.md) before releasing resources.

## Connect external clients and coding agents on request

Keep vLLM on `127.0.0.1`. When external inference is requested, expose only gateway port `8080` through Runpod HTTPS and use `scripts/expose.sh` with a private bearer key. Verify a request without the key returns `401` and an authenticated completion succeeds. [External inference setup](docs/serve.md#expose-inference-over-https)

For a coding-agent demo, keep the gateway running, stop vLLM with `bash scripts/stop.sh`, and repeat the launch block with `--agent` after `"$CONTEXT_CAP"` to enable Qwen4 tool calling. Use [Pi or DeepSeek Harness Desktop](README.md#6-connect-a-coding-agent-optional) with the same HTTPS base URL, model ID, and private key. Restart vLLM without `--agent` before benchmarking.

## Make changes safely

- Preserve user edits. Keep `.env`, keys, model weights, raw outputs, and billing records out of Git.
- After changing scripts, run `python3 tests/preflight.py` and `git diff --check`. Local fixtures verify the client and reporting flow. Verify GPU startup, live inference, and public routing on the target pod before claiming those work.
