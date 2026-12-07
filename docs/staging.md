# Stage the FP8 model

Use a CPU pod and one 250 GB network volume in a Runpod Secure Cloud data center with B300 availability. Mount the volume at `/workspace`.

## Configure on your Mac

After creating `.env`, find the image digest:

```bash
docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

- Set `IMAGE_DIGEST` to the `linux/amd64` manifest digest. For a single amd64 image, use its top-level digest. Deploy `vllm/vllm-openai@<digest>`.
- Confirm the live Runpod rate. Update `GPU_RATE_USD_PER_HOUR` if it differs from `9.29`.
- Review the model code at the `MODEL_REV` pinned in `.env.example` before launch.

Copy the checkout and `.env` using the staging pod’s SSH details:

```bash
STAGING_SSH='root@STAGING_HOST'
STAGING_PORT='STAGING_SSH_PORT'
tar -czf - README.md .gitignore .env.example docs scripts tests \
  | ssh -p "$STAGING_PORT" "$STAGING_SSH" 'mkdir -p /workspace/runpod-b300-qwen4-35b-a3b && tar -xzf - -C /workspace/runpod-b300-qwen4-35b-a3b'
scp -P "$STAGING_PORT" .env "$STAGING_SSH:/workspace/runpod-b300-qwen4-35b-a3b/.env"
```

## Download on the CPU pod

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
findmnt --mountpoint /workspace
df -h /workspace
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -U huggingface_hub
set -a
. ./.env
set +a
bash scripts/preload.sh
```

Use Runpod secrets for `HF_TOKEN` if needed. Once verification passes, save the staging runtime and rate, then move the same volume to the B300. The verified snapshot is in `/workspace/hf/hub` and the timing log is in `results/preload.*`.

For the optional reference check, [prepare the SPEED-Bench sample](optional-benchmarks.md#speed-bench) before releasing the CPU pod.

[Back to launch steps](../README.md#2-start-vllm)
