# Run the model

Serve Qwen4-35B-A3B FP8 on one Runpod B300. You can test the API with a single completion.

## 1. Prepare the cache and pod

If you haven’t created the pods and volume yet, start with [Set up Runpod](runpod-setup.md).

If you don’t have `.env` yet, run `cp .env.example .env` from the checkout. Follow [Stage the FP8 model](staging.md) to set the image digest and verify the model cache. Attach the `/workspace` volume to one B300 using the digest-qualified image and [pod settings](baseline.md#pod-settings). Use the same pod for both terminals below.

## 2. Start vLLM

Start vLLM with `nohup` in the Pod terminal. The default cap is `auto`. Set `CONTEXT_CAP=65536` for the synthetic baseline. SPEED-Bench can use either cap. The timeout allows up to 30 minutes for the engine to become ready when loading weights from the network volume.

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a

CONTEXT_CAP=auto
results_dir=${RESULTS:-$PWD/results}
mkdir -p "$results_dir"
log=$(mktemp "$results_dir/serve-console.XXXXXX")
VLLM_ENGINE_READY_TIMEOUT_S=1800 nohup bash scripts/serve.sh "$CONTEXT_CAP" \
  >"$log" 2>&1 </dev/null &
printf 'Console log %s\n' "$log"
tail -F "$log"
```

Wait for `OpenAI server is ready to accept requests`. Ctrl-C exits `tail` while vLLM keeps running. If you reconnect, check `/health` before starting another copy.

### Measure startup time

Run this from the checkout after the latest `auto` launch reports ready. The script prints and saves the elapsed time in a `timing-*.txt` file beside the startup log.

```bash
python3 scripts/startup_time.py
```

Use `--cap 65536` to select the latest baseline startup or `--log` to select an exact log. For a comparison, pass `--compare-log` with the earlier startup log or `--compare-seconds` with its elapsed time. Keep both launch conditions comparable when interpreting the difference.

### Restart or change the context cap

In the Pod terminal, stop the current vLLM server before running the launch block again.

```bash
bash scripts/stop.sh
```

The script sends `SIGTERM` and waits up to 60 seconds. If it lists multiple servers, pass the intended PID as the first argument. Relaunch after shutdown completes.

To switch caps, set `CONTEXT_CAP` to `auto` or `65536` in the launch block. With `auto`, check the startup log or `/v1/models` for the effective cap. The [main README](../README.md#2-start-vllm) also has a foreground launch with the same timeout.

## 3. Send a prompt

In a second pod terminal:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
curl -fsS "http://127.0.0.1:$PORT/health"
curl -fsS "http://127.0.0.1:$PORT/v1/chat/completions" \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen4-35B-A3B-FP8","messages":[{"role":"user","content":"Write a one-line greeting."}],"max_tokens":128,"temperature":0}'
```

For a foreground server, press Ctrl-C in the server terminal when finished. Stop or release the Pod in Runpod Console to end GPU billing.

For a coding agent that uses tools, stop the current server and repeat the launch block with `--agent` after `"$CONTEXT_CAP"`. [Pi and DeepSeek Harness setup](../README.md#6-connect-a-coding-agent-optional)

## Expose inference over HTTPS

Use Runpod’s HTTP proxy on port `8080` for the gateway and keep vLLM on pod-local `8000`. The gateway requires a bearer key for `/v1/models`, `/v1/chat/completions`, and `/v1/completions`. [Runpod HTTP proxy](https://docs.runpod.io/pods/configuration/expose-ports#http-access-via-runpod-proxy)

1. In the pod or template settings, set **Expose HTTP Ports** to `8080`. Keep `8000` out of the exposed ports.
2. On your Mac, generate a key with `openssl rand -hex 32` and save it privately.
3. With vLLM running, open a second terminal in the Pod and start the gateway. [Pod setup](../README.md#set-up-or-restore-the-pod) installs Caddy. Use the same `PORT` as vLLM if you changed it.

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
printf 'Paste the public API key: '
read -rs PUBLIC_API_KEY
printf '\n'
export PUBLIC_API_KEY
bash scripts/expose.sh
```

From your Mac, set your pod ID and paste the same key:

```bash
POD_ID='your-pod-id'
BASE_URL="https://${POD_ID}-8080.proxy.runpod.net/v1"
printf 'Paste the public API key: '
read -rs PUBLIC_API_KEY
printf '\n'
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE_URL/models"  # Expect 401
curl -fsS "$BASE_URL/chat/completions" \
  -H "Authorization: Bearer $PUBLIC_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen4-35B-A3B-FP8","messages":[{"role":"user","content":"Write a one-line greeting."}],"max_tokens":128}'
```

Set your OpenAI-compatible client’s base URL to `https://<pod-id>-8080.proxy.runpod.net/v1`. For long requests, use `"stream":true`. Runpod’s HTTP proxy can time out if it receives no response within 100 seconds. Keep the benchmark client on loopback. [Runpod proxy behavior](https://docs.runpod.io/pods/configuration/expose-ports#proxy-limitations-and-behavior)
