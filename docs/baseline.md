# Baseline settings

## Pod settings

- Attach the staged `/workspace` volume to **one B300**. Use `vllm/vllm-openai@<digest>` and verify the digest in the pod config or pull log.
- Override `dockerEntrypoint` with `["/bin/bash","-lc"]` and `dockerStartCmd` with `["exec sleep infinity"]`.
- Open a private pod terminal. Keep port 8000 private and run the client in the same pod.

[Run the baseline](../README.md#4-run-the-benchmark-optional). The server logs its launch command, model revision, and vLLM version. Save that log and record the ready time.

## Benchmark settings

- 65,536-token cap, NVFP4 KV cache, FP8 indexer, and MTP-3 with index sharing. [vLLM B300 recipe](https://vllm.ai/blog/2026-12-04-qwen4-35b-a3b)
- Synthetic prompts, temperature 0, and EOS ignored. Each cell warms up before timing.
- For a rerun, check the failed attempt’s JSON and client log first. Use `--passes 1` for one pass per case or `--timeout SECONDS` to change the 1,800-second attempt limit. Reruns use fresh seeds by default. Use `--seed N` to replay.
