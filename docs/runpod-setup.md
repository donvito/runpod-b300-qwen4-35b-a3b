# Set up Runpod

Use one **250 GB Standard network volume** for the model cache and benchmark files. Attach it to the staging pod and then to the B300, or stage directly on the B300 if you skip the staging pod.

## 1. Create the network volume

1. In Runpod Console, check **Pods → Deploy** for live B300 stock and pricing in Secure Cloud. Prefer a data center with both CPU and B300 capacity. If CPU capacity is unavailable, check for a cheaper compatible GPU in the same data center or plan to stage directly on the B300. The network volume does not reserve a B300.
2. Go to **Storage → New Network Volume**. Choose that data center, name it `qwen4-b300`, and select **250 GB** and **Standard**.
3. Create the volume. Select it during each pod deployment. Runpod mounts it at `/workspace`. [Runpod network volumes](https://docs.runpod.io/storage/network-volumes#network-volumes-for-pods)

## 2. Stage the model

1. In **Pods → Deploy**, select `qwen4-b300` under **Network Volume**. Choose **CPU** by default and confirm whether the staging charge is covered by credits. If CPU capacity is unavailable, choose the cheapest compatible staging GPU in the volume’s data center, or skip to step 3 to stage directly on the B300.
2. For a separate staging pod, use an image with Python 3 and SSH support. Add your SSH public key in Runpod **Credentials**. Use **Connect → SSH over exposed TCP** for the staging guide’s `ssh` and `scp` commands. This option requires a public IP and a container with an SSH server. [Runpod SSH setup](https://docs.runpod.io/pods/configuration/use-ssh)
3. Confirm the mount with the commands below and follow [Stage the FP8 model](staging.md). After verification, record the staging rate and runtime, terminate the separate pod, and keep the network volume. Recheck B300 stock before deployment.

```bash
findmnt --mountpoint /workspace
df -h /workspace
```

## 3. Create the B300 pod

In **Pods → Deploy → Workload → Create new**, enter these template settings.

| Field | Value |
| --- | --- |
| Template name | `qwen4-b300` |
| Template type and compute | **Pods**, **NVIDIA GPU** |
| Container image | `vllm/vllm-openai@sha256:<digest>` using the [linux/amd64 digest](staging.md#read-and-apply-the-image-digest) |
| Registry authentication | Leave blank for the public image |
| Container start command | Paste the JSON below |
| Container disk | **30 GB** to start for temporary files and compilation caches |
| Persistent storage | **Network storage**, then select `qwen4-b300` |
| Persistent storage mount path | `/workspace` |
| Expose HTTP ports | `8080` only if using the [authenticated gateway](serve.md#expose-inference-over-https). Keep `8000` private. |
| Environment variables | Leave blank and configure `.env` in the Pod after cloning |

```json
{"entrypoint":["/bin/bash","-lc"],"cmd":["exec sleep infinity"]}
```

Under **GPU Compatibility**, make sure **B300** is in **Compatible GPUs**. If it’s on the right under **Incompatible GPUs**, click its left arrow. Click **Create** to save the template. [Runpod template settings](https://docs.runpod.io/pods/templates/manage-templates#template-configuration-options)

1. In **Pods → Deploy**, select the saved template and **1× NVIDIA B300**. Confirm `qwen4-b300` is selected as the network volume, or select it here if the template form didn’t offer it. Check the live rate and budget for staging and storage. Staging on the B300 uses GPU time for the download and verification. [Runpod pod deployment](https://docs.runpod.io/pods/manage-pods#deploy-a-pod)
2. Open **Connect → Web Terminal**, run the checks below, then [run Pod setup](../README.md#set-up-or-restore-the-pod). Use the same setup step after starting a stopped Pod to restore tools on the container disk.

```bash
nvidia-smi -L
findmnt --mountpoint /workspace
```

The weights live under `/workspace/hf` on the network volume. After the first vLLM startup, run `df -h / /workspace` to check free space on the container disk and network volume. The 30 GB setting is a starting point. Peak usage still needs to be measured on the B300.

If you skipped separate staging, follow [Stage directly on the B300](staging.md#stage-directly-on-the-b300). Once preload verification succeeds, [start vLLM](../README.md#2-start-vllm).

### Recover a partial checkout

If `/workspace/runpod-b300-qwen4-35b-a3b` exists but is missing `.env.example`, move it aside before cloning. This keeps staged files in a backup directory and preserves the weights in `/workspace/hf`.

```bash
findmnt --mountpoint /workspace &&
  cd /workspace &&
  mv runpod-b300-qwen4-35b-a3b "runpod-b300-qwen4-35b-a3b-staged-$(date -u +%Y%m%dT%H%M%SZ)"
```

Resume with [Pod setup](../README.md#set-up-or-restore-the-pod) to clone the repo.
