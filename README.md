# Qwen4-35B-A3B FP8 on one Runpod B300

**Serve Qwen4-35B-A3B on a single B300 and measure how prompt length and concurrency affect throughput, latency, and GPU cost.**

The Runpod setup combines a pinned FP8 checkpoint, vLLM with NVFP4 KV cache and MTP-3, an OpenAI-compatible API, and a repeatable benchmark with JSON and HTML reports. [Qwen FP8 model](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8) · [vLLM B300 recipe](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B?hardware=b300)

Using your own agent? Ask it to read [AGENTS.md](AGENTS.md) for the Runpod setup and verification steps.

### Verification and benchmark status

The Mac preflight passed with [synthetic test data](tests/fixture.vllm.json). Live B300 measurements and actual costs are pending.

| Baseline input | Concurrency 1 | Concurrency 4 |
| ---: | :---: | :---: |
| 8,192 tokens | Pending | Pending |
| 32,768 tokens | Pending | Pending |

Each case runs two passes of 32 requests with 256 output tokens per request. The report captures throughput, latency, failures, and estimated GPU cost. [Results and costs](docs/results.md)

---

## Quick start

Follow steps 1–3 for inference inside the pod. After the first completion, choose whether to benchmark, connect from your Mac, or use a coding agent.

### Prerequisites

- **Runpod:** A Secure Cloud data center with one B300 available and enough room for a 250 GB Standard network volume.
- **Preflight:** Git to clone the repo, plus Bash and Python 3.9+ to run the checks on your Mac or an existing B300 pod.
- **Image digest lookup:** Docker CLI with the Buildx plugin and access to Docker Hub.
- **Model:** `Qwen/Qwen4-35B-A3B-FP8` at the `MODEL_REV` pinned in [`.env.example`](.env.example).

### Script order

| Step | Where | Commands |
| --- | --- | --- |
| 1. Clone and prepare | Mac or another machine with Buildx | Resolve the image digest before deploying. Run `python3 tests/preflight.py` here or in step 2. |
| 2. Set up, stage, and start | B300 server terminal | [Set up the Pod](#set-up-or-restore-the-pod), preload if needed, then start vLLM with `nohup` |
| 3. Test inference | B300 client terminal | Run the [sample curl request](#3-test-inference). |
| 4. Benchmark (optional) | B300 client terminal | `bash scripts/run_benchmarks.sh baseline` |
| 5. Connect over HTTPS (optional) | B300 gateway terminal, then Mac | `bash scripts/expose.sh`, then the external curl request |
| 6. Run an agent (optional) | B300 server terminal, then Mac | [Restart with `--agent`](#6-connect-a-coding-agent-optional), then Pi or DeepSeek Harness Desktop |

### 1. Clone the repo and prepare Runpod

On your Mac, clone the repo or open your existing checkout.

```bash
git clone https://github.com/donvito/runpod-b300-qwen4-35b-a3b.git
cd runpod-b300-qwen4-35b-a3b
```

Run the preflight from the checkout with Bash and Python 3.9+. You can defer this check until [step 2](#2-start-vllm), once the B300 pod is running.

```bash
python3 tests/preflight.py
```

**Before creating the B300 pod**, run the image lookup on your Mac or another machine with Docker CLI, Buildx, and access to Docker Hub. Runpod needs the digest in the template before it can start the pod.

```bash
docker buildx version && docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

Under **Manifests**, find the entry for `Platform: linux/amd64`. In this sample output, that’s the last entry. Use the value shown by your own lookup.

```text
Digest:    sha256:63a160daa7b2c7eac713d2097c6d84d52d4ccf9a935788acdd610a563d39d286

Manifests:
  Name:      docker.io/vllm/vllm-openai:qwen4@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67
  Platform:  linux/arm64

  Name:      docker.io/vllm/vllm-openai:qwen4@sha256:5db74326d369be645e368454e81e0fd46e5bc0b383996254838bd776ebcd88ae
  Platform:  linux/amd64
```

Copy the full `sha256:...` text after `@` on that entry’s `Name:` line. For a single amd64 image without a **Manifests** list, copy the top-level `Digest:` value.

| Where | Value |
| --- | --- |
| Runpod → **Container Image** | `vllm/vllm-openai@sha256:<digest>` |
| Repo `.env` | `IMAGE_DIGEST=sha256:<digest>` |

Replace `<digest>` with the same hex string in both places. [Digest details](docs/staging.md#read-and-apply-the-image-digest)

In Runpod Console, go to **Storage → New Network Volume** and create a **250 GB Standard** volume in a Secure Cloud data center with B300 availability.

**Optional:** [Stage the weights on a separate CPU pod](docs/staging.md) before starting B300 billing. Keep the same volume and carry it forward to step 2. [Runpod setup details](docs/runpod-setup.md)

### 2. Start vLLM

#### Runpod template

| Setting | Value |
| --- | --- |
| GPU | 1 × NVIDIA B300 |
| Image | `vllm/vllm-openai@sha256:<digest>` using the digest from step 1 |
| Container disk | 30 GB to start for temporary files and caches |
| Network volume | Select the volume from step 1. Mount it at `/workspace`. |
| Container Start Command | `{"entrypoint":["/bin/bash","-lc"],"cmd":["exec sleep infinity"]}` |

In Runpod Console, create a custom NVIDIA GPU template, then go to **Pods → Deploy** and select that template, the network volume, and one B300. Confirm the rate and deploy. Open **Connect → Web Terminal**. [Full template settings](docs/runpod-setup.md#3-create-the-b300-pod)

#### Set up or restore the Pod

Run this on a fresh Pod or after starting a stopped Pod with the same network volume. It installs Git, Caddy, the Hugging Face CLI, PyArrow, and `runpodctl` if missing. Staging, benchmarking, and external access are separate steps you can use as needed.

```bash
repo_dir=/workspace/runpod-b300-qwen4-35b-a3b
if [ -f "$repo_dir/scripts/setup_pod.sh" ]; then
  bash "$repo_dir/scripts/setup_pod.sh"
else
  bootstrap=$(mktemp) &&
    curl -fsSL https://raw.githubusercontent.com/donvito/runpod-b300-qwen4-35b-a3b/main/scripts/setup_pod.sh -o "$bootstrap" &&
    bash "$bootstrap"
fi && cd "$repo_dir"
```

Setup clones the repo if needed and creates `.env` from `.env.example` if it’s missing. An existing checkout, `.env`, and the model cache on `/workspace` are reused. To update an existing Git checkout after setup, run `git pull --ff-only`.

<details>
<summary>Only if the checkout directory exists and is missing .env.example</summary>

Move the partial directory aside before cloning. This preserves its files and the model cache in `/workspace/hf`.

```bash
findmnt --mountpoint /workspace &&
  cd /workspace &&
  mv runpod-b300-qwen4-35b-a3b "runpod-b300-qwen4-35b-a3b-staged-$(date -u +%Y%m%dT%H%M%SZ)"
```

</details>

If you deferred preflight to the B300 pod, run `python3 tests/preflight.py` here before downloading the weights.

Set `IMAGE_DIGEST` in `.env` to the digest you deployed, including `sha256:`. If you’ll benchmark, check `GPU_RATE_USD_PER_HOUR` in `.env` against the GPU rate shown in Runpod. A fresh copy from `.env.example` already has `9.29` USD/hour. Update it if your rate differs.

If you skipped CPU staging, download and verify the weights in this terminal:

```bash
(
  set -e
  . .venv/bin/activate
  set -a
  . ./.env
  set +a
  bash scripts/preload.sh
)
```

**Default launch with `nohup`**

Choose the context cap before starting vLLM. The cap includes prompt, template, and output tokens.

| Goal | `serve.sh` argument |
| --- | --- |
| Inference, SPEED-Bench, or the 128K, 256K, and near-1M probes | `auto` (default) |
| Synthetic baseline | `65536` |

Once preload verification passes, run this block. Set `CONTEXT_CAP=65536` before launching if you plan to run the synthetic baseline. vLLM stays running if the terminal disconnects. The startup timeout is 30 minutes.

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a

CONTEXT_CAP=auto
mkdir -p "$RESULTS"
log=$(mktemp "$RESULTS/serve-console.XXXXXX")
VLLM_ENGINE_READY_TIMEOUT_S=1800 nohup bash scripts/serve.sh "$CONTEXT_CAP" \
  >"$log" 2>&1 </dev/null &

tail -F "$log"
```

`tail -F` shows startup logs live. Wait for `OpenAI server is ready to accept requests`. Ctrl-C exits the log view while vLLM keeps running. With `auto`, check the effective cap in the startup log or `/v1/models`. To change the cap later, run `bash scripts/stop.sh`, then relaunch vLLM while keeping the Pod running. [Restart instructions](docs/serve.md#restart-or-change-the-context-cap)

Run `python3 scripts/startup_time.py` after an `auto` launch to save its startup time. [Compare startup times](docs/serve.md#measure-startup-time)

<details>
<summary>Optional foreground launch</summary>

Use this in place of `nohup` if you want Ctrl-C to stop the server. Use `65536` or `auto` as above.

```bash
set -a
. ./.env
set +a
CONTEXT_CAP=auto
VLLM_ENGINE_READY_TIMEOUT_S=1800 bash scripts/serve.sh "$CONTEXT_CAP"
```

</details>

### 3. Test inference

In a second pod terminal, load the configuration and send one chat completion:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
curl -fsS "http://127.0.0.1:$PORT/health" &&
curl -fsS "http://127.0.0.1:$PORT/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen4-35B-A3B-FP8","messages":[{"role":"user","content":"Write a one-line greeting."}],"max_tokens":128}'
```

Look for a reply in `choices[0].message.content`. For pod-local inference, skip to [When you finish](#when-you-finish).

### 4. Run the benchmark (optional)

With vLLM running at `65536`, run the full baseline and export the report with one command.

```bash
bash scripts/run_benchmarks.sh baseline
```

The script reads `.env`, runs smoke checks and warmups, and writes `results.html` and `results.json` alongside the raw results. Repeat runs in the same `$RESULTS` directory appear in the same report. Set `RESULTS` before launching the script for a separate report. [Export guide](docs/results.md#export-json-and-html)

| Optional set | Command | Server cap |
| --- | --- | --- |
| SPEED-Bench (prepares the default sample on first use) | `bash scripts/run_benchmarks.sh speed` | Keep the current `auto` or `65536` server |
| Long-context probes | `bash scripts/run_benchmarks.sh context` | Start with `auto` |

To run SPEED-Bench and long-context probes in one vLLM session, start with `auto` and run both sets back to back. Keep the same cap when comparing SPEED-Bench repeats. [Optional benchmark setup](docs/optional-benchmarks.md)

If SPEED-Bench asks you to run Pod setup, install the missing tools and retry while vLLM keeps running. [SPEED-Bench setup and retry](docs/optional-benchmarks.md#if-the-speed-bench-tools-are-missing)

The long-context command runs five requests per size, one at a time. For a quick fit check, add `--context-requests 1`.

### 5. Connect an OpenAI-compatible client (optional)

| Client location | Base URL | Authentication |
| --- | --- | --- |
| Inside the pod | `http://127.0.0.1:8000/v1` | Pod-local access |
| Mac or other external client | `https://<pod-id>-8080.proxy.runpod.net/v1` | Bearer key via the [optional HTTPS gateway](docs/serve.md#expose-inference-over-https) |

In Runpod, expose HTTP port `8080` for the gateway and keep vLLM’s port private. Generate a key with `openssl rand -hex 32` and follow the [gateway setup](docs/serve.md#expose-inference-over-https) to run `bash scripts/expose.sh` in a separate Pod terminal. Pod setup already installs Caddy.

Use model ID `Qwen/Qwen4-35B-A3B-FP8`. Run this on your Mac with the same gateway key:

```bash
POD_ID='your-pod-id'
export RUNPOD_BASE_URL="https://${POD_ID}-8080.proxy.runpod.net/v1"
printf 'Paste the gateway key: '
read -rs PUBLIC_API_KEY
printf '\n'
export PUBLIC_API_KEY

curl -fsS "$RUNPOD_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $PUBLIC_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen4-35B-A3B-FP8","messages":[{"role":"user","content":"Explain KV cache in one sentence."}],"max_tokens":128}'
```

### 6. Connect a coding agent (optional)

Complete step 5 and leave the gateway running. Pi and DeepSeek Harness need vLLM’s tool parser for tool calls. `auto` is the default context size, and `--agent` must be the second argument. Pass `auto --agent` together.

After [stopping the existing vLLM server](docs/serve.md#restart-or-change-the-context-cap), run this in the Pod:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a

mkdir -p "$RESULTS"
log=$(mktemp "$RESULTS/serve-console.XXXXXX")
VLLM_ENGINE_READY_TIMEOUT_S=1800 nohup bash scripts/serve.sh auto --agent \
  >"$log" 2>&1 </dev/null &

tail -F "$log"
```

Check that the new log’s `command:` line contains `--max-model-len auto` and `--tool-call-parser qwen4`. Once the server is ready, press Ctrl-C to exit the log view and test tool parsing on localhost before connecting either client.

```bash
curl -fsS "http://127.0.0.1:$PORT/v1/chat/completions" \
  -H 'Content-Type: application/json' --data-binary @- <<'JSON'
{
  "model": "Qwen/Qwen4-35B-A3B-FP8",
  "messages": [{"role": "user", "content": "Call the ping tool now."}],
  "tools": [{"type": "function", "function": {
    "name": "ping",
    "description": "Check whether tool calls work.",
    "parameters": {"type": "object", "properties": {}, "additionalProperties": false}
  }}],
  "tool_choice": "auto",
  "max_tokens": 256
}
JSON
```

Look for `ping` in `choices[0].message.tool_calls[0].function.name`. The client can use a smaller context window than vLLM’s effective cap. Use the cap reported by the server if you want the client to use the full window.

#### Terminal: Pi

On your Mac, [install Pi](https://docs.pi.dev/latest/quickstart#1-install-pi). Add the `runpod` provider below to `~/.pi/agent/models.json` and replace `your-pod-id` with the pod ID from step 5. Keep `PUBLIC_API_KEY` exported in the shell that starts Pi. [Pi model configuration](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/models.md#configure-a-compatible-endpoint)

```json
{
  "providers": {
    "runpod": {
      "baseUrl": "https://your-pod-id-8080.proxy.runpod.net/v1",
      "api": "openai-completions",
      "apiKey": "$PUBLIC_API_KEY",
      "models": [
        {
          "id": "Qwen/Qwen4-35B-A3B-FP8",
          "name": "Qwen4-35B-A3B FP8",
          "contextWindow": 65536,
          "maxTokens": 4096
        }
      ]
    }
  }
}
```

From a project directory on your Mac, let Pi use only its read tool for the demo:

```bash
pi --provider runpod --model Qwen/Qwen4-35B-A3B-FP8 \
  --print --no-session --tools read --no-extensions --no-mcp \
  "Read README.md and summarize how this project starts."
```

Pi reads files on your Mac and sends model requests to the B300.

#### Desktop: DeepSeek Harness

Use [DeepSeek Harness Desktop](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/desktop/README.md) for a graphical client. In **Settings → Models → Add model provider**, select **Custom model API** and enter these values. [DeepSeek Harness provider guide](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/providers.md#add-a-custom-model-api)

| Field | Value |
| --- | --- |
| Provider ID | `runpod` |
| Base URL | `https://<pod-id>-8080.proxy.runpod.net/v1` |
| API protocol | OpenAI Chat Completions |
| API key | Your gateway bearer key from step 5 |
| Model ID | `Qwen/Qwen4-35B-A3B-FP8` |
| Context window / Max output tokens | `65536` / `4096` |

Save the provider, select the model, and try the same README summary prompt.

Relaunch vLLM with `65536` before recording the synthetic baseline.

### When you finish

Back up any reports you want to keep. Stop or terminate the pod in Runpod Console to end GPU billing. The network volume stays available and is billed separately. [Back up results](docs/results.md#back-up-before-teardown)

When you resume, attach the same volume and [run Pod setup](#set-up-or-restore-the-pod) to restore tools on the fresh container disk.

---

## Architecture

```text
Inside the Runpod B300 pod
  Benchmark client ───────────────► vLLM on 127.0.0.1:8000
                                       ▲            │
                                       │            ▼
Mac ── Runpod HTTPS ── Caddy :8080 ─────┘      One NVIDIA B300
                       optional              Pinned cache in /workspace/hf
```

vLLM uses the Rust frontend, prefix caching, NVFP4 KV cache, an FP8 indexer, and MTP with three draft tokens and index sharing. The benchmark runs over pod loopback. External clients use the gateway when it is enabled.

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

## Repository layout

- [`AGENTS.md`](AGENTS.md) describes the deployment and verification workflow for coding agents.
- [`docs/`](docs) contains the [recording walkthrough](docs/walkthrough.md), [baseline settings](docs/baseline.md), [optional benchmarks](docs/optional-benchmarks.md), and [reporting guide](docs/results.md).
- [`tests/`](tests) contains the Mac preflight and synthetic fixtures.

### Script reference

| Script | Use |
| --- | --- |
| [`setup_pod.sh`](scripts/setup_pod.sh) | Install Pod tools and prepare or reuse the checkout on `/workspace`. |
| [`preload.sh`](scripts/preload.sh) | Download and verify the pinned FP8 checkpoint. |
| [`serve.sh`](scripts/serve.sh) | Start vLLM on one B300 with `auto` by default. Use `65536` for baseline benchmarks and `--agent` for tool calling. |
| [`stop.sh`](scripts/stop.sh) | Send SIGTERM to vLLM and wait for it to stop while the Pod stays running. |
| [`startup_time.py`](scripts/startup_time.py) | Measure launch-to-ready time from a saved vLLM startup log. |
| [`expose.sh`](scripts/expose.sh) | Start the optional authenticated [HTTPS gateway](docs/serve.md#expose-inference-over-https). |
| [`smoke.sh`](scripts/smoke.sh) | Check the API with a short completion and a 32,768-token prompt. |
| [`bench.sh`](scripts/bench.sh) | Run the baseline, SPEED-Bench, or context probes. Use `--help` for options. |
| [`run_benchmarks.sh`](scripts/run_benchmarks.sh) | Run one complete benchmark set and export JSON and HTML. |
| [`prepare_speed.py`](scripts/prepare_speed.py) | Build a SPEED-Bench sample by category and prompt count. |
| [`export_report.py`](scripts/export_report.py) | Export combined JSON and render an offline HTML report. |
| [`config.sh`](scripts/config.sh) | Shared model, cache, and port settings. Loaded by the shell scripts. |
| [`runner.py`](scripts/runner.py) | Runs benchmark attempts and writes JSON, metrics, and costs. Called by the shell scripts. |

## References

- [Qwen4-35B-A3B FP8 model card](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8)
- [vLLM B300 serving recipe](https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B?hardware=b300)
- [Runpod pod deployment](https://docs.runpod.io/pods/manage-pods#deploy-a-pod)
