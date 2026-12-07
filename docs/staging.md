# Stage the pinned FP8 model

After creating `.env` from the [README](../README.md), inspect the image manifest on your Mac:

```bash
docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

The last command uses Docker Buildx to read the registry manifest without pulling the image. Copy the `linux/amd64` manifest digest into `IMAGE_DIGEST` in `.env`. If the tag resolves directly to a single linux/amd64 image, use its top-level digest. Use `vllm/vllm-openai@sha256:…` as the pod image and confirm the digest in its configuration or pull log. The server records that deployment digest from `.env` with the GPU, vLLM version, and full command.

The example pins the [FP8 snapshot and tokenizer](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8/tree/83aaf15765b92e00101b13f36b40223021f8794c) to `83aaf15765b92e00101b13f36b40223021f8794c`. Review the pinned model code before using `--trust-remote-code`. Keep the revision and digest with the results. Changing either starts a new benchmark configuration.

Check B300 availability and the live USD/hour rate in Runpod Secure Cloud. In the same data center, use the runbook's 250 GB standard network volume mounted at `/workspace` on a CPU staging pod and later on the B300. Set `GPU_RATE_USD_PER_HOUR` in `.env` to the numeric B300 rate. Keep the pod ID, region, live rate evidence and timestamps in a private run log. Verify CPU and B300 availability, host RAM for the N-gram table, and the storage deadline before starting. [Runpod network volumes](https://docs.runpod.io/storage/network-volumes)

## Copy to the staging pod

Copy the checkout to `/workspace/runpod-b300-qwen4-35b-a3b` on the staging pod. For direct SSH, substitute the values from Runpod's Connect panel:

```bash
export STAGING_SSH='root@STAGING_HOST'
export STAGING_PORT='STAGING_SSH_PORT'
tar -czf - README.md .gitignore .env.example docs scripts tests \
  | ssh -p "$STAGING_PORT" "$STAGING_SSH" 'mkdir -p /workspace/runpod-b300-qwen4-35b-a3b && tar -xzf - -C /workspace/runpod-b300-qwen4-35b-a3b'
scp -P "$STAGING_PORT" .env "$STAGING_SSH:/workspace/runpod-b300-qwen4-35b-a3b/.env"
```

## Download and verify

On the staging pod:

```bash
cd /workspace/runpod-b300-qwen4-35b-a3b
findmnt --mountpoint /workspace
df -h /workspace
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -U huggingface_hub
hf cache verify --help
set -a
. ./.env
set +a
bash scripts/preload.sh
```

Preload downloads and verifies the entire pinned snapshot, including the N-gram data, under `/workspace/hf/hub`. It writes a verification marker only after the integrity check passes and captures download and verification times in `results/preload.*`. If authorization is required, inject `HF_TOKEN` through Runpod secrets. Check the log and record the staging rate and runtime before releasing the staging pod.
