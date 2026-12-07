# Run the model

Serve Qwen4-35B-A3B FP8 on one Runpod B300. You can test the API with a single completion.

## 1. Prepare the cache and pod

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
