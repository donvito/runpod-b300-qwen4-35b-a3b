# Stage the FP8 model

Use a CPU pod when available, a cheaper compatible Secure Cloud GPU if needed, or the B300 itself. Mount the same 250 GB network volume at `/workspace` in the selected data center.

## Configure on your Mac

Resolve the image digest on your Mac or another machine with Docker CLI, Buildx, and access to Docker Hub. Do this before creating the B300 pod because its template needs the digest.

```bash
docker buildx imagetools inspect vllm/vllm-openai:qwen4
```

### Read and apply the image digest

Under **Manifests**, find the entry whose `Platform:` is `linux/amd64`. Copy the `sha256:…` value after `@` on that entry’s `Name:` line. If the image has a single amd64 manifest, use the top-level `Digest:` value.

| Where | Value |
| --- | --- |
| Runpod **Container Image** | `vllm/vllm-openai@sha256:<digest>` |
| Repo `.env` | `IMAGE_DIGEST=sha256:<digest>` |

Replace `<digest>` with the same hex value in both places. Runpod uses **Container Image** to pull the exact image from Docker Hub at startup. The repo uses `IMAGE_DIGEST` to record it in the startup log. `MODEL_REV` separately pins the Hugging Face checkpoint.

### Confirm the remaining settings

- Confirm the live Runpod rate. Update `GPU_RATE_USD_PER_HOUR` if it differs from `9.29`.
- Review the model code at the `MODEL_REV` pinned in `.env.example` before launch.
- If you staged an older revision, update `MODEL_REV` in `.env` from `.env.example` and rerun preload on the same volume. [Qwen December 7 FP8 update](https://huggingface.co/Qwen/Qwen4-35B-A3B-FP8/tree/aeea6b313e3ce2b4df043194bcb0aa3a5a25ec9c)

For a separate staging pod, copy the checkout and `.env` using its SSH details:

```bash
STAGING_SSH='root@STAGING_HOST'
STAGING_PORT='STAGING_SSH_PORT'
tar -czf - README.md .gitignore .env.example docs scripts tests \
  | ssh -p "$STAGING_PORT" "$STAGING_SSH" 'mkdir -p /workspace/runpod-b300-qwen4-35b-a3b && tar -xzf - -C /workspace/runpod-b300-qwen4-35b-a3b'
scp -P "$STAGING_PORT" .env "$STAGING_SSH:/workspace/runpod-b300-qwen4-35b-a3b/.env"
```

## Download and verify on the staging pod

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

Use Runpod secrets for `HF_TOKEN` if needed. The verified snapshot is in `/workspace/hf/hub` and the timing log is in `results/preload.*`. For a separate staging pod, save the runtime and rate, then move the same volume to the B300.

For the optional reference check, [prepare the SPEED-Bench sample](optional-benchmarks.md#speed-bench) before releasing the staging pod.

## Stage directly on the B300

In the B300 Web Terminal, verify the volume is mounted before copying files. If you have the intended Git revision on GitHub, clone it onto the volume. Otherwise, use the SSH copy commands above with the B300’s exposed TCP SSH details if its container runs an SSH server.

Before cloning, follow the [Git install step](../README.md#2-start-vllm) if the Pod is missing Git. If a partial checkout already occupies the destination, [back it up](runpod-setup.md#recover-a-partial-checkout) first.

```bash
REPO_REV='REPLACE_WITH_REVIEWED_REPO_COMMIT'
findmnt --mountpoint /workspace &&
  git clone https://github.com/donvito/runpod-b300-qwen4-35b-a3b.git /workspace/runpod-b300-qwen4-35b-a3b &&
  cd /workspace/runpod-b300-qwen4-35b-a3b &&
  git checkout --detach "$REPO_REV" &&
  cp .env.example .env
```

For a cloned checkout, fill in `.env` with the deployed `IMAGE_DIGEST`, reviewed `MODEL_REV`, and live `GPU_RATE_USD_PER_HOUR` from [Mac configuration](#configure-on-your-mac). Run the same [download and verification commands](#download-and-verify-on-the-staging-pod) in the B300 terminal. Record B300 preload time separately from model load-to-ready time and include both in the B300 billed runtime.

[Back to launch steps](../README.md#2-start-vllm)
