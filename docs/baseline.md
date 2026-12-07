# Baseline deployment and method

Run the commands in the [README](../README.md).

## Pod settings

Attach the same volume to a single-B300 pod using the digest-qualified NVIDIA image. Use an interactive container with the image entrypoint overridden so you can start and restart vLLM in a pod terminal. When configuring a pod through fields that expose Docker entrypoint and command separately, set `dockerEntrypoint` to `["/bin/bash","-lc"]` and `dockerStartCmd` to `["exec sleep infinity"]`. A start-command override alone leaves the original entrypoint in place. Use the private pod terminal or SSH access and keep API port 8000 private. [Runpod pod documentation](https://docs.runpod.io/pods/overview)

The server uses the NVIDIA Qwen4 vLLM image and follows the blog's Rust frontend, NVFP4 KV cache, FP8 indexer, MTP with three draft tokens and index sharing, prefix caching, and disabled FlashInfer autotuning. The baseline sets a 65,536-token cap, uses the image's generic generation defaults with explicit benchmark sampling, and leaves tool calling and reasoning parsing disabled. [vLLM B300 recipe](https://vllm.ai/blog/2026-12-04-qwen4-35b-a3b)

The launcher prints the unique startup log path. Record the ready timestamp once the server starts accepting requests. The log contains the preceding UTC launch timestamp and the engine configuration. The server uses the verified snapshot in offline mode.

## Client checks

```bash
vllm bench serve --help
curl -fsS "http://127.0.0.1:$PORT/health"
curl -fsS "http://127.0.0.1:$PORT/v1/models"
```

Compare the help to the runner's flags before the production run, especially `--ready-check-timeout-sec` and the result-saving flags. Smoke checks health and model identity and sends one short completion. The baseline runner first requires four tiny completions to succeed at concurrency 4, then runs the cases below. Warmup uses one short batch at each cell's target input length and concurrency, with an independent seed and cost row. Reruns get new IDs and a new default seed sequence. Use `--seed N` only to replay a recorded sequence, preferably on a fresh server to avoid prefix hits.

| Target input tokens | Concurrency | Requests per pass | Default passes | Target output |
| ---: | ---: | ---: | ---: | ---: |
| 8,192 | 1 | 32 | 2 | 256 |
| 8,192 | 4 | 32 | 2 | 256 |
| 32,768 | 1 | 32 | 2 | 256 |
| 32,768 | 4 | 32 | 2 | 256 |

Synthetic prompts are generated at runtime with `vllm bench serve` and zero length jitter. Sampling uses temperature 0 and ignores EOS. Report actual token counts from the detailed results, since rendering and tokenization can affect lengths. The client runs on pod loopback for every case. If a run fails, inspect its JSON and log before rerunning. `--passes 1` runs a single pass per cell, and `--timeout SECONDS` overrides the default 1,800-second per-attempt limit.
