# Results, billing, and backup

## Find the results

Each mode writes its own `cost.csv` and `summary.csv` under `results/baseline`, `results/speed`, or `results/context`. A row joins to `<run_id>.json` by `run_id`. The native detailed `<run_id>.vllm.json` and client log are retained whenever produced. Empty counts on an early failure indicate unavailable request accounting. A record still marked `started` after a hard kill should be reconciled from timestamps and pod logs.

## Report performance

Use rows with `phase=baseline` and `exit_code=0` for the main table. Keep both passes visible. Report completed/requested, errors, actual input range, total generated output tokens, aggregate output tokens/sec, and p50/p95 TTFT, TPOT, and end-to-end latency in milliseconds. vLLM metrics come from the measured request window. TTFT is time to first token and TPOT is time per output token after the first. The raw baseline counts generated tokens without a separate reasoning-token category. Context p50 and p95 are the same observation at each input because each attempt sends one completion.

## Reconcile costs

Per-attempt estimated GPU cost is `elapsed_s × gpu_usd_hr ÷ 3600`. The timer covers the client command including its startup and result handling. It logs warmup and smoke separately and records nonzero client exits and incomplete results. For actual costs use the Runpod bill and keep the evidence in `billing/`.

| Actual billing item | Record from Console or invoice |
| --- | --- |
| B300 compute | UTC allocation window, billed time, rate, charge |
| CPU staging | UTC window, billed time, rate, charge |
| Network volume | Provisioned size, billed duration, charge |
| Container disk and other storage | Billed duration and charge |
| Total before credits | Actual charges for all categories |
| Credits applied and net paid | Applied credit and final net charge |

Use the local run log to account for GPU startup, context restart, idle time, and teardown outside the metered commands. Keep the sum of attempt estimates distinct from billed compute. Logs, caches, results, billing evidence, and local credentials belong in the ignored directories and `.env`.

## Backup before teardown

- Copy all mode directories, startup and staging logs, smoke response, and run notes to private storage outside Runpod.
- Save the image digest, model revision, launch flags, script snapshot, dataset manifest, and the live rate evidence. Add the final billing breakdown once charges settle.
- Open the backup locally and check all expected cases and run IDs against the JSON and CSV files. Release the GPU after export and retain the volume until you verify the backup. Redact secrets and account details before sharing.

## Verification status

The Mac preflight checks Bash syntax and runs the four-request gate and all eight measured passes against a fixture-writing stub. It verifies cost arithmetic and ID linkage for successful runs, a process failure, and a partial request failure, plus rejection of a missing rate. The actual container startup, offline load, endpoint calls, token counts, throughput, optional workloads, and billed costs still need the B300 run.
