# How Qwen4-35B-A3B performed on one Runpod B300

How much can [Qwen4-35B-A3B](https://vllm.ai/blog/2026-12-04-qwen4-35b-a3b) do on a single GPU? I tested the FP8 version on one NVIDIA B300 on Runpod. I started with a chat request, then tried several requests at once and checked how much text the server could handle in one go.

- **Four requests at once got more work done overall.** At its fastest, the server generated about 1,108 tokens per second across those requests. Each reply took longer to finish than when I sent requests one at a time.
- **One request handled just over a million input tokens.** That tells me how much text the server could accept in this setup. Testing whether the model can find a detail buried in that text takes a different experiment.
- **The first successful startup took about 19 minutes.** I spent more GPU time getting the server ready than running the benchmark.

[Runpod walkthrough](#reproduce-the-run-on-runpod) · [App examples](#apps-built-with-a-coding-agent) · [GitHub repo](https://github.com/donvito/runpod-b300-qwen4-35b-a3b)

## What I measured

I followed the vLLM team and Inferact’s launch article to set up the server. Their published B300 results used SPEED-Bench coding prompts. For the speed numbers below, I used generated test prompts of fixed lengths and sent them from inside the Runpod Pod. [Qwen4-35B-A3B on vLLM: Day-0 Support](https://vllm.ai/blog/2026-12-04-qwen4-35b-a3b)

I sent prompts of **8,192 and 32,768 input tokens**, one at a time or up to four at once. Tokens are the pieces of text the model reads and writes. I ran each combination twice with 32 requests per pass and 256 generated tokens per request. The server had a **65,536-token** limit for these tests. All **256 measured requests** completed without errors.

The table answers three questions. **TTFT** is how long it took for the answer to start. **TPOT** is the time per generated token once the answer started. **E2E** is how long the whole request took. The **output tokens/sec** column shows how much text the server generated across all requests in a pass. For timings, **p50** is the middle result and **p95** shows what a slower request took.

<!-- Refresh this table and the performance and cost observations when replacing the current benchmark run. -->

| Input tokens | Concurrency | Pass | Output tokens/sec | TTFT p50 / p95 (ms) | TPOT p50 / p95 (ms) | E2E p50 / p95 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 8,192 | 1 | 1 | 509.5 | 113 / 155 | 1.40 / 1.98 | 481 / 636 |
| 8,192 | 1 | 2 | 490.2 | 111 / 146 | 1.47 / 2.18 | 494 / 666 |
| 8,192 | 4 | 1 | 1,066.4 | 185 / 405 | 2.73 / 4.17 | 921 / 1,317 |
| 8,192 | 4 | 2 | 1,107.7 | 284 / 452 | 2.11 / 3.65 | 827 / 1,277 |
| 32,768 | 1 | 1 | 303.6 | 443 / 524 | 1.44 / 2.27 | 821 / 1,039 |
| 32,768 | 1 | 2 | 306.0 | 445 / 531 | 1.43 / 1.80 | 800 / 943 |
| 32,768 | 4 | 1 | 546.5 | 699 / 1,178 | 4.15 / 6.04 | 1,829 / 2,333 |
| 32,768 | 4 | 2 | 553.5 | 935 / 1,427 | 3.50 / 5.21 | 1,811 / 2,016 |

### Four requests at once got more done overall

With four requests running at once, the server generated **2.17×** as much text per second with 8K inputs and **1.80×** as much with 32K inputs. Those are averages across both passes. For the slower 32K requests (p95), a full reply took **0.94–1.04 seconds** with one request at a time and **2.02–2.33 seconds** with four. If I’m waiting for a coding agent, I care how long each turn takes. If I’m running a batch, I also care how much work finishes in a minute.

### Longer prompts took more time to start answering

Sending one request at a time, the wait for text to start appearing rose from **146–155 ms** with 8K inputs to **524–531 ms** with 32K inputs at p95. Once text started appearing, the typical pace was about the same at **1.4–1.5 ms** per generated token.

![Qwen4-35B-A3B-FP8 synthetic baseline results for 8K and 32K inputs at concurrency 1 and 4.](images/benchmark-baseline.png)

### SPEED-Bench coding prompts

I also ran the 12-prompt coding sample from SPEED-Bench once at concurrency 1 and once at concurrency 4. The server generated **404 tokens/sec** with one request and **1,034 tokens/sec** with four requests. With four requests, p95 time to first token rose from **151 ms to 260 ms**, and p95 end-to-end time rose from **813 ms to 1,144 ms**. In plain terms, the B300 produced more total text while each request waited a little longer. This is a small reference run with 12 prompts, so treat it as an example of this setup rather than a general score. The first attempt failed because the container was missing pandas. After installing it, both runs completed with no request errors.

| SPEED-Bench run | Concurrency | Prompts completed | Input length | Output tokens/sec | TTFT p50 / p95 (ms) | E2E p50 / p95 (ms) | Estimated GPU cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One request | 1 | 12 / 12 | 72–319 tokens | 404.10 | 69.61 / 150.82 | 620.45 / 812.79 | $0.065 |
| Four requests | 4 | 12 / 12 | 72–319 tokens | 1,034.03 | 103.50 / 260.18 | 874.28 / 1,143.76 | $0.054 |

The cost figures are estimated from GPU time for each run. They cover short runs with only 12 prompts, so they are not a per-request price quote.

### One request handled just over a million input tokens

In separate tests with the context limit set to `auto` and tool calling enabled, the server accepted prompts of **131,072**, **262,144**, and **1,047,296 input tokens**, returning 256 output tokens each time. I used generated test input and left 1,024 extra tokens of room. Each size was tested once, so these are examples from this run, not repeated latency measurements.

| Input tokens | Output tokens/sec | Time to first token | End-to-end time | Estimated GPU cost |
| ---: | ---: | ---: | ---: | ---: |
| 131,072 | 90.24 | 2.39 s | 2.84 s | $0.0076 |
| 262,144 | 68.16 | 3.20 s | 3.76 s | $0.0098 |
| 1,047,296 | 16.40 | 15.18 s | 15.61 s | $0.0407 |

The largest run shows the server could accept a very long input. It doesn’t check whether the model can accurately find details in a real document. I’d test that separately with a document and questions about specific details.

![Qwen4-35B-A3B-FP8 accepted 1,047,296 input tokens in the Runpod B300 context test.](images/long-context-result.png)

## Startup time and GPU cost

My first vLLM launch hit the **600-second readiness timeout** with checkpoint shards still loading from the network volume. The 64K retry used a 1,800-second timeout and took **19m 14s** from `vllm serve` to API readiness. That successful startup alone cost more GPU time than the entire benchmark sequence. If the goal is SPEED-Bench plus long-context testing, starting with `auto` lets both share the same server.

| Current run | Elapsed time | Estimated GPU cost at $9.29/hr |
| --- | ---: | ---: |
| Eight measured baseline passes | 5m 05s | $0.79 |
| All baseline runner attempts, including smoke and warmup | 6m 48s | $1.05 |
| Successful 64K vLLM startup | 19m 14s | $2.98 |

The estimates use elapsed seconds × hourly GPU rate ÷ 3,600. The **$1.05** includes the **$0.79** for the measured passes. Runner wall time includes client setup, while output throughput uses the vLLM benchmark’s timed request interval. If you run this yourself, budget for any failed startup attempts, idle time, and staging or storage charges.

**Actual Runpod bill:** [Add billed B300 and staging time, container and network storage charges, credits applied, and net cost.]

> **Screenshot placeholder — billing breakdown.** Show the relevant charges and credits. Crop out account and payment details.

## Apps built with a coding agent

The serving measurements explain speed and context fit. The app examples will show how Qwen4-35B-A3B handles a concrete build task. Each example records the prompt, what the agent produced, and what worked when the app ran.

### App example 1 — [App name]

- **Prompt** — [What I asked the model to build and the constraints I gave it.]
- **Result** — [What the agent shipped, which tools it used, and any fixes I made.]
- **Verification** — [What I tried in the running app and what passed or still needs work.]

> **Screenshot placeholder — app example 1.** Show the finished app running.

### App example 2 — [App name]

- **Prompt** — [The task and the behavior the app needed to support.]
- **Result** — [What the agent produced and how many attempts it took to get it running.]
- **Verification** — [The test, interaction, or reproduction steps I used to check it.]

> **Screenshot placeholder — app example 2.** Show the app’s main workflow or state.

## Reproduce the run on Runpod

Use the [GitHub repo](https://github.com/donvito/runpod-b300-qwen4-35b-a3b) to follow along. Steps 1–3 cover inference inside the Pod. Benchmarking, Mac access, and coding-agent setup are optional. An agent helping with setup can start with [AGENTS.md](https://github.com/donvito/runpod-b300-qwen4-35b-a3b/blob/main/AGENTS.md).

### 1. Create the Runpod volume and B300 Pod

**New to Runpod?** [Sign up with my referral link](https://runpod.io?ref=8bqk5x4c). If you’re eligible, we both receive Runpod credit after you spend your first $10. [Runpod referral program](https://www.runpod.io/referral-and-affiliate-program)

**[Already have an account? Check B300 availability](https://console.runpod.io/deploy)**

On your Mac, clone the repo and look up the image digest. The preflight is optional and runs without a GPU. The digest lookup requires Docker CLI and Buildx.

```bash
git clone https://github.com/donvito/runpod-b300-qwen4-35b-a3b.git
cd runpod-b300-qwen4-35b-a3b
python3 tests/preflight.py
docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

Copy the digest from the **`linux/amd64`** manifest entry. In Runpod, enter `vllm/vllm-openai@sha256:<digest>` in **Container image**. In the repo’s `.env`, `IMAGE_DIGEST` takes only the `sha256:<digest>` part. The digest pins the container image. `MODEL_REV` separately pins the Hugging Face checkpoint.

> **Screenshot placeholder — Docker Buildx output.** Highlight the `linux/amd64` manifest entry and the digest to copy.

In Runpod Console, check B300 availability in **Secure Cloud**, then create a **250 GB Standard network volume** in the same data center. I named mine `qwen4-b300`. In **Pods → Deploy → Workload → Create new**, use these settings. [Runpod network volumes](https://docs.runpod.io/storage/network-volumes#network-volumes-for-pods) · [Runpod template settings](https://docs.runpod.io/pods/templates/manage-templates#template-configuration-options)

| Setting | Value |
| --- | --- |
| Template type and compute | Pods, NVIDIA GPU |
| GPU | 1× B300 at deployment |
| Container image | `vllm/vllm-openai@sha256:<linux_amd64_digest>` |
| Container disk | 30 GB |
| Persistent storage | Select your network volume and mount it at `/workspace` |
| HTTP ports | Add `8080` only if you want Mac access through the gateway. Keep `8000` private. |

Paste this into **Container start command**. It keeps the container running while you configure and start vLLM yourself.

```json
{"entrypoint":["/bin/bash","-lc"],"cmd":["exec sleep infinity"]}
```

Save the template, confirm that you’ve selected one B300 and the network volume, and check the hourly estimate before deploying. My B300 was listed at **$9.29 USD/hour**. [Runpod Pod deployment](https://docs.runpod.io/pods/manage-pods#deploy-a-pod)

> **Screenshot placeholder — template and deployment.** Show the pinned image, one B300, 30 GB container disk, and the network volume at `/workspace`. Crop out account details.

### 2. Set up the Pod and start vLLM

Open a Pod terminal. Verify the GPU and mount, then run the bootstrap. It installs tools such as Git and Caddy, prepares the checkout, and reuses any existing `.env` and model cache on the volume.

```bash
nvidia-smi -L
findmnt --mountpoint /workspace
df -h / /workspace

bootstrap=$(mktemp)
curl -fsSL https://raw.githubusercontent.com/donvito/runpod-b300-qwen4-35b-a3b/main/scripts/setup_pod.sh \
  -o "$bootstrap" &&
  bash "$bootstrap" &&
  cd /workspace/runpod-b300-qwen4-35b-a3b
```

Set `IMAGE_DIGEST` in `.env` to the digest you deployed and `GPU_RATE_USD_PER_HOUR` to the rate shown in your console. The measurements above use these pins and rate:

```dotenv
IMAGE_DIGEST=sha256:5db74326d369be645e368454e81e0fd46e5bc0b383996254838bd776ebcd88ae
MODEL_REV=aeea6b313e3ce2b4df043194bcb0aa3a5a25ec9c
GPU_RATE_USD_PER_HOUR=9.29
```

If the weights aren’t staged yet, download and verify the pinned checkpoint for `Qwen/Qwen4-35B-A3B-FP8` on `/workspace/hf`. You can also [stage it on a separate Pod](https://github.com/donvito/runpod-b300-qwen4-35b-a3b/blob/main/docs/staging.md) and attach that volume to the B300 later.

```bash
(
  set -e
  . ./.venv/bin/activate
  set -a
  . ./.env
  set +a
  bash scripts/preload.sh
)
```

The launch script uses the NVIDIA settings from the vLLM article, including its Rust frontend, FP8 weights and indexer, NVFP4 cache for attention, prefix caching, and three draft tokens proposed with multi-token prediction (MTP) and index sharing. [vLLM’s Qwen4-35B-A3B serving details](https://vllm.ai/blog/2026-12-04-qwen4-35b-a3b#serving-qwen4-in-vllm)

Start with `auto` for inference and long-context testing. Change `CONTEXT_CAP` to `65536` before launching to reproduce the synthetic baseline. The cap covers prompt, template, and output tokens.

```bash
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

Wait for **`OpenAI server is ready to accept requests`**. Ctrl-C exits `tail` while vLLM keeps running. Use `python3 scripts/startup_time.py --cap "$CONTEXT_CAP"` to measure your launch from the saved log.

> **Screenshot placeholder — vLLM startup.** Show the `command:` line, readiness line, and measured startup time. Hide the Web Terminal URL.

### 3. Send a test completion

Run this from the checkout in the Pod terminal. The health check must pass before the chat request runs.

```bash
curl -fsS "http://127.0.0.1:$PORT/health" &&
curl -fsS "http://127.0.0.1:$PORT/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen4-35B-A3B-FP8","messages":[{"role":"user","content":"Write a one-line greeting."}],"max_tokens":128}'
```

My smoke request returned a greeting with `finish_reason: stop`. It used **28 input tokens and 36 output tokens**. The response included reasoning text before the greeting in `message.content` in the baseline configuration.

> **Screenshot placeholder — successful localhost inference.** Show the model ID and the completion, with private terminal details cropped out.

### 4. Run the benchmarks (optional)

For the synthetic comparison, run vLLM at `65536` with agent mode disabled. The benchmark client runs inside the Pod over loopback.

```bash
bash scripts/run_benchmarks.sh baseline
```

The wrapper runs smoke checks, warmups, and the full matrix, then generates the report. For optional reference checks, [prepare the SPEED-Bench sample](https://github.com/donvito/runpod-b300-qwen4-35b-a3b/blob/main/docs/optional-benchmarks.md#speed-bench). The context runner checks the effective cap before testing 128K, 256K, and near 1M. Run both commands on the same `auto` server.

```bash
bash scripts/run_benchmarks.sh speed
bash scripts/run_benchmarks.sh context
```

### 5. Connect from your Mac and try a coding agent (optional)

Expose HTTP port `8080` on the Pod and leave vLLM listening on `127.0.0.1:8000`. The included Caddy gateway requires a bearer key and forwards the OpenAI-compatible routes used here. Runpod’s HTTP proxy supplies the HTTPS URL. [Runpod HTTP proxy](https://docs.runpod.io/pods/configuration/expose-ports#http-access-via-runpod-proxy)

Generate the gateway key on your Mac. In a separate Pod terminal, paste the same key when running the gateway command.

```bash
# Mac terminal
export PUBLIC_API_KEY="$(openssl rand -hex 32)"
printf '%s' "$PUBLIC_API_KEY" | pbcopy
```

```bash
# Pod gateway terminal, from the repo checkout
read -rsp 'Paste the gateway key: ' PUBLIC_API_KEY &&
  printf '\n' &&
  export PUBLIC_API_KEY &&
  bash scripts/expose.sh
```

From the same Mac terminal where you created the key, substitute your own Pod ID and send a completion over HTTPS.

```bash
POD_ID='your-pod-id'
RUNPOD_BASE_URL="https://${POD_ID}-8080.proxy.runpod.net/v1"
curl -fsS "$RUNPOD_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $PUBLIC_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen4-35B-A3B-FP8","messages":[{"role":"user","content":"Explain KV cache in one sentence."}],"max_tokens":128}'
```

For tool calling, use `auto --agent` in the vLLM launch command. If the server is already running, stop it with `bash scripts/stop.sh` and rerun the same `nohup` block with `bash scripts/serve.sh auto --agent` in its launch line. Keep the gateway running. Check that the startup log includes `--tool-call-parser qwen4` and use the [localhost `ping` tool test](https://github.com/donvito/runpod-b300-qwen4-35b-a3b#6-connect-a-coding-agent-optional) before connecting an agent.

**Pi.** After [installing Pi](https://docs.pi.dev/latest/quickstart), add this provider to `~/.pi/agent/models.json`. Replace `your-pod-id`, and set the client’s context window at or below the server’s effective cap. [Pi custom providers](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/models.md#configure-a-compatible-endpoint)

```json
{
  "providers": {
    "runpod": {
      "baseUrl": "https://your-pod-id-8080.proxy.runpod.net/v1",
      "api": "openai-completions",
      "apiKey": "$PUBLIC_API_KEY",
      "models": [{
        "id": "Qwen/Qwen4-35B-A3B-FP8",
        "name": "Qwen4-35B-A3B FP8",
        "contextWindow": 65536,
        "maxTokens": 4096
      }]
    }
  }
}
```

From the Mac checkout, try a read-only task:

```bash
pi --provider runpod --model Qwen/Qwen4-35B-A3B-FP8 \
  --print --no-session --tools read --no-extensions --no-mcp \
  'Read README.md and summarize how this project starts.'
```

**DeepSeek Harness Desktop.** In **Settings → Models → Add model provider**, choose **Custom model API** and **OpenAI Chat Completions**. Enter the same `/v1` base URL, gateway key, and model ID. Select the model and try the same README summary prompt. [DeepSeek Harness provider setup](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/providers.md#add-a-custom-model-api)

> **Screenshot placeholder — coding-agent setup and test.** Show a successful tool call in Pi or DeepSeek Harness. Mask the bearer key and private endpoint details.

### 6. Export the results and stop the Pod

The benchmark wrapper refreshes `results.json` and `results.html` after each set. Re-export whenever needed and copy the entire results directory so you retain the per-attempt JSON, startup logs, and `cost.csv` files.

```bash
python3 scripts/export_report.py "$RESULTS"
(cd "$(dirname "$RESULTS")" && runpodctl send "$(basename "$RESULTS")")
```

On your Mac, install the CLI with `brew install runpod/runpodctl/runpodctl` if needed. Run the `runpodctl receive` command printed in the Pod terminal from a private backup folder, then open `results.html` before releasing the GPU. [Runpod file transfer](https://github.com/runpod/runpodctl#file-transfer)

After verifying the backup, stop the Pod to release the GPU. Keep the network volume if you want to reuse the weights and results. Volume storage continues to accrue charges. [Stop a Runpod Pod](https://docs.runpod.io/pods/manage-pods#stop-a-pod)

## Try your own workload on a B300

For an interactive app, try a representative prompt and measure time to first token and p95 latency. For a batch job, test the concurrency you expect to use and track aggregate throughput. Record startup and GPU time alongside both so you can judge the cost of the full run.

Thanks to the Runpod team for giving me access to one of their new B300s. They left it up to me to decide what to test and what to write.

Runpod offers B300s on demand, and you can check availability in your region before deploying. [Runpod B300 Pods](https://www.runpod.io/b300)

**[Deploy a B300 on Runpod](https://console.runpod.io/deploy)** and follow the [walkthrough above](#reproduce-the-run-on-runpod).

New to Runpod? [Create an account through my referral link](https://runpod.io?ref=8bqk5x4c) before deploying.
