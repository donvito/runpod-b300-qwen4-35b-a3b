# Results and costs

## Report performance

- Each mode has its own `summary.csv` and `cost.csv` under `results/`. Match rows to JSON and logs by `run_id`.
- For the main table, use `phase=baseline` and `exit_code=0`. Keep both passes visible. Report actual input lengths, successes and errors, aggregate output tokens/sec, and p50/p95 time to first token (TTFT), time per output token (TPOT), and end-to-end latency.
- Keep failed attempts. For a run still marked `started` after a hard kill, reconcile its timing from the pod logs.

## Report cost

`cost.csv` estimates each attempt as `elapsed_s × gpu_usd_hr ÷ 3600`. It includes warmup and failed attempts. Report the Runpod bill separately:

| Bill item | Record |
| --- | --- |
| B300 and CPU staging | Billed time, rate, and charge for each |
| Network volume and container disk | Billed time and charge for each |
| Credits | Total before credits, credits applied, and net paid |

Account for startup, idle time, and teardown using the pod timestamps. Keep billing evidence in `billing/`.

## Back up before teardown

- Copy results, logs, launch settings, model revision, image digest, and billing evidence to private storage.
- Open the backup and verify all cases and run IDs. Release the GPU after export and keep the volume until the backup is verified.
