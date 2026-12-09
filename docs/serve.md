# Run the model

Serve Qwen4-35B-A3B FP8 on one Runpod B300. You can test the API with a single completion.

## 1. Prepare the cache and pod

If you haven’t created the pods and volume yet, start with [Set up Runpod](runpod-setup.md).

If you don’t have `.env` yet, run `cp .env.example .env` from the checkout. Follow [Stage the FP8 model](staging.md) to set the image digest and verify the model cache. Attach the `/workspace` volume to one B300 using the digest-qualified image and [pod settings](baseline.md#pod-settings). Use the same pod for both terminals below.

## 2. Start vLLM

In the server terminal:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
bash scripts/serve.sh 65536
```

Wait for vLLM to finish loading. The launcher prints the startup log path and binds the API to localhost.

`65536` is the baseline cap and the default when you omit the argument. For a larger window, stop vLLM with Ctrl-C and start it with automatic sizing:

```bash
bash scripts/serve.sh auto
```

Check the startup log for the effective cap before sending a long prompt.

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

Press Ctrl-C in the server terminal when finished. Stop or release the pod in Runpod Console to end GPU billing.

For a coding agent that uses tools, restart with `bash scripts/serve.sh 65536 --agent`. [Pi and DeepSeek Harness setup](../README.md#6-connect-a-coding-agent-optional)

## Expose inference over HTTPS

Use Runpod’s HTTP proxy on port `8080` for the gateway and keep vLLM on pod-local `8000`. The gateway requires a bearer key for `/v1/models`, `/v1/chat/completions`, and `/v1/completions`. [Runpod HTTP proxy](https://docs.runpod.io/pods/configuration/expose-ports#http-access-via-runpod-proxy)

1. In the pod or template settings, set **Expose HTTP Ports** to `8080`. Keep `8000` out of the exposed ports.
2. On your Mac, generate a key with `openssl rand -hex 32` and save it privately.
3. With vLLM running, open a second terminal in the pod and start the gateway. Use the same `PORT` as vLLM if you changed it.

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
set -a
. ./.env
set +a
apt-get update && apt-get install -y caddy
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
