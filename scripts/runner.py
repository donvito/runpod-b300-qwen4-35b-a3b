"""Run and meter the benchmark with Python's standard library."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import secrets
import signal
import subprocess
import sys
import time
from urllib.request import Request, urlopen
from uuid import uuid4

MODEL = os.environ["MODEL"]
BASE_URL = f"http://127.0.0.1:{os.environ['PORT']}"
OUTPUT = 256
SMOKE_OUTPUT = 16
SMOKE_LONG_INPUT = 32768
HEADROOM = 1024
BASELINE_INPUTS = (8192, 32768)
BASELINE_CONCURRENCIES = (1, 4)
CONTEXT_SIZES = {"128k": ("128K", 131072), "256k": ("256K", 262144),
                 "near-1m": ("near 1M", None)}
METRICS = [f"p{p}_{metric}_ms" for metric in ("ttft", "tpot", "e2el") for p in (50, 95)]
SUMMARY = [
    "run_id", "phase", "input_target", "concurrency", "pass", "seed",
    "requested", "completed", "errors", "input_min", "input_max",
    "total_output_tokens", "output_throughput", *METRICS, "exit_code",
]
COST = ["run_id", "phase", "start_utc", "end_utc", "elapsed_s",
        "gpu_usd_hr", "gpu_est_usd", "exit_code", "command_exit_code"]


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def append_csv(path, columns, row):
    with path.open("a", newline="") as stream:
        writer = csv.DictWriter(stream, columns, extrasaction="ignore")
        if stream.tell() == 0:
            writer.writeheader()
        writer.writerow(row)
        stream.flush()
        os.fsync(stream.fileno())


def request(endpoint, body=None):
    headers = {"Content-Type": "application/json"}
    if key := os.getenv("OPENAI_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    data = None if body is None else json.dumps(body).encode()
    return urlopen(Request(BASE_URL + endpoint, data=data, headers=headers), timeout=3600)


def get_json(endpoint, body=None):
    with request(endpoint, body) as response:
        return json.load(response)


def smoke(seed):
    with request("/health"):
        pass
    models = get_json("/v1/models")
    if MODEL not in {model["id"] for model in models["data"]}:
        raise ValueError("Expected FP8 model is absent from /v1/models")
    result = get_json("/v1/completions", {
        "model": MODEL, "prompt": "Reply with the word hello.", "max_tokens": SMOKE_OUTPUT,
        "temperature": 0, "seed": seed,
    })
    if not result["choices"][0]["text"].strip():
        raise ValueError("Smoke completion was empty")
    usage = result["usage"]
    return {"completed": 1, "input_lens": [usage["prompt_tokens"]],
            "total_output_tokens": usage["completion_tokens"],
            "response": result, "models": models}


def context(length, seed, output):
    # Send explicit token IDs to the raw completions endpoint to avoid
    # decode/re-encode drift and chat-template expansion at the ceiling.
    pool = get_json("/tokenize", {
        "model": MODEL, "add_special_tokens": False,
        "prompt": " red green blue violet amber ocean river forest stone hill sky cloud",
    })["tokens"]
    prompt = random.Random(seed).choices(pool, k=length)
    first = None
    usage = None
    done = False
    start = time.monotonic()
    with request("/v1/completions", {
        "model": MODEL, "prompt": prompt, "add_special_tokens": False,
        "max_tokens": output, "temperature": 0, "ignore_eos": True, "seed": seed,
        "stream": True, "stream_options": {"include_usage": True},
    }) as response:
        for line in response:
            if not line.startswith(b"data:"):
                continue
            payload = line[5:].strip()
            if payload == b"[DONE]":
                done = True
                break
            event = json.loads(payload)
            if "error" in event:
                raise ValueError(str(event["error"]))
            if first is None and any(choice.get("text") for choice in event.get("choices", [])):
                first = time.monotonic()
            usage = event.get("usage") or usage
    elapsed = time.monotonic() - start
    if not done or first is None or not usage or usage["completion_tokens"] < 1:
        raise ValueError("Incomplete stream or missing token usage")
    n_out = usage["completion_tokens"]
    result = {"completed": 1, "input_lens": [usage["prompt_tokens"]],
              "total_output_tokens": n_out, "output_throughput": n_out / elapsed}
    for p in (50, 95):
        result[f"p{p}_ttft_ms"] = 1000 * (first - start)
        result[f"p{p}_e2el_ms"] = 1000 * elapsed
        if n_out > 1:
            result[f"p{p}_tpot_ms"] = 1000 * (elapsed - (first - start)) / (n_out - 1)
    return result


def bench_command(raw_path, attempt, speed_file):
    cmd = [os.getenv("BENCH_BIN", "vllm"), "bench", "serve",
           "--base-url", BASE_URL, "--model", MODEL,
           "--tokenizer", os.environ["MODEL_SNAPSHOT"], "--trust-remote-code",
           "--num-prompts", str(attempt["requested"]), "--seed", str(attempt["seed"]),
           "--request-rate", "inf", "--max-concurrency", str(attempt["concurrency"]),
           "--ready-check-timeout-sec", "0", "--percentile-metrics", "ttft,tpot,e2el",
           "--metric-percentiles", "50,95", "--save-result", "--save-detailed",
           "--result-dir", str(raw_path.parent), "--result-filename", raw_path.name]
    if speed_file:
        return cmd + ["--backend", "openai-chat", "--endpoint", "/v1/chat/completions",
                      "--dataset-name", "custom", "--dataset-path", str(speed_file),
                      "--no-oversample", "--custom-output-len", str(OUTPUT),
                      "--temperature", "1.0", "--top-p", "0.95", "--top-k", "20",
                      "--extra-body", json.dumps({"seed": attempt["seed"]})]
    return cmd + ["--backend", "openai", "--endpoint", "/v1/completions",
                  "--dataset-name", "random", "--random-range-ratio", "0",
                  "--random-input-len", str(attempt["input_target"]),
                  "--random-output-len", str(attempt["output_target"]),
                  "--ignore-eos", "--temperature", "0"]


class Interrupted(Exception):
    def __init__(self, signum):
        self.code = 128 + signum
        super().__init__(signal.Signals(signum).name)


def interrupt(signum, _frame):
    raise Interrupted(signum)


class Runner:
    def __init__(self, args, rate, directory):
        self.args = args
        self.rate = rate
        self.directory = directory
        self.seed = args.seed if args.seed is not None else secrets.randbelow(2**31 - 100)
        self.largest = None

    def attempt(self, phase, length, concurrency, count, output, pass_number=1, speed=None):
        run_id = f"{phase}-{uuid4().hex}"
        path = self.directory / f"{run_id}.json"
        raw_path = self.directory / f"{run_id}.vllm.json"
        record = {
            "run_id": run_id, "phase": phase, "input_target": length, "output_target": output,
            "concurrency": concurrency, "requested": count, "pass": pass_number, "seed": self.seed,
            "model": MODEL, "model_revision": os.environ["MODEL_REV"],
            "image_digest": os.getenv("IMAGE_DIGEST"), "startup_log": os.getenv("STARTUP_LOG"),
            "effective_cap": self.args.cap if phase == "context" else None,
            "speed_dataset": speed, "start_utc": utc_now(), "gpu_usd_hr": str(self.rate),
            "state": "started",
        }
        self.seed = (self.seed + 1) % 2**31
        action = phase in {"smoke", "context"}
        command = None if action else bench_command(raw_path, record, self.args.speed_file)
        record["command"] = command
        write_json(path, record)

        print(f"{run_id} seed={record['seed']} → {path}", flush=True)
        started = time.monotonic()
        rc = None
        status = 0
        result = {}
        try:
            signal.alarm(self.args.timeout)
            if phase == "smoke" and length is None:
                result = smoke(record["seed"])
            elif action:
                result = context(length, record["seed"], output)
            else:
                with path.with_suffix(".log").open("w") as log:
                    rc = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
                status = rc if rc >= 0 else 128 - rc
                if raw_path.exists():
                    loaded = json.loads(raw_path.read_text())
                    if not isinstance(loaded, dict):
                        raise ValueError("Expected a vLLM result object")
                    result = loaded
            if not status and result.get("completed") != count:
                status = 1
                record["error"] = "Missing result or incomplete request count"
            if not action and not status and any(result.get(key) is None for key in
                                                 (*METRICS, "output_throughput", "total_output_tokens")):
                status = 1
                record["error"] = "vLLM result is missing required metrics"
            if action and length is not None and not status:
                if result["input_lens"] != [length] or result["total_output_tokens"] != output:
                    status = 1
                    record["error"] = "Server token usage differed from the requested budget"
                elif phase == "context":
                    self.largest = max(self.largest or 0, length)
        except (Interrupted, OSError, ValueError, KeyError, TypeError) as exc:
            status = status or getattr(exc, "code", 1)
            if status == 128 + signal.SIGALRM:
                status = 124
            record["error"] = str(exc)
        finally:
            signal.alarm(0)
            elapsed = Decimal(str(time.monotonic() - started))
            record.update(end_utc=utc_now(), elapsed_s=f"{elapsed:.6f}",
                          gpu_est_usd=f"{elapsed * self.rate / 3600:.9f}",
                          exit_code=status or (1 if sys.exc_info()[0] else 0),
                          command_exit_code=rc, state="finished")
            record["completed"] = result.get("completed")
            record["errors"] = None if record["completed"] is None else count - record["completed"]
            lengths = [n for n in result.get("input_lens", []) if n > 0]
            record["input_min"] = min(lengths, default=None)
            record["input_max"] = max(lengths, default=None)
            record.update({key: result.get(key) for key in (*METRICS, "total_output_tokens", "output_throughput")})
            if action:
                record["detail"] = result
            record["raw_result"] = raw_path.name if raw_path.exists() else None
            append_csv(self.directory / "cost.csv", COST, record)
            write_json(path, record)
            append_csv(self.directory / "summary.csv", SUMMARY, record)
        if status:
            print(f"{run_id} failed (exit {status}). See {path}", file=sys.stderr)
        elif phase == "smoke":
            print(f"Smoke check passed: {record['input_min']} input tokens, "
                  f"{record['total_output_tokens']} output tokens", flush=True)
        return status

    def run(self, speed):
        mode = self.args.mode
        if mode == "smoke":
            status = self.attempt("smoke", None, 1, 1, SMOKE_OUTPUT)
            if status:
                return status
            return self.attempt("smoke", SMOKE_LONG_INPUT, 1, 1, SMOKE_OUTPUT)
        if mode == "tiny":
            return self.attempt("tiny", 64, 4, 4, 16)
        if mode == "baseline":
            status = self.attempt("tiny", 64, 4, 4, 16)
            if status:
                return status
            lengths = (self.args.input_tokens,) if self.args.input_tokens else BASELINE_INPUTS
            concurrencies = (self.args.concurrency,) if self.args.concurrency else BASELINE_CONCURRENCIES
            for length in lengths:
                for concurrency in concurrencies:
                    status = self.attempt("warmup", length, concurrency, concurrency, OUTPUT)
                    if status:
                        return status
                    for pass_number in range(1, self.args.passes + 1):
                        status = self.attempt("baseline", length, concurrency, 32, OUTPUT, pass_number)
                        if status:
                            return status
            return 0
        if mode == "speed":
            for concurrency in (1, 4):
                status = self.attempt("speed", None, concurrency, len(speed["sample_ids"]), OUTPUT, speed=speed)
                if status:
                    return status
            return 0

        status = 0
        skipped = []
        near_million = min(self.args.cap, 1048576) - OUTPUT - HEADROOM
        sizes = (self.args.context_size,) if self.args.context_size else CONTEXT_SIZES
        requests_per_size = self.args.context_requests or 1
        for size in sizes:
            label, length = CONTEXT_SIZES[size]
            if length is None:
                length = near_million
            if length + OUTPUT + HEADROOM > self.args.cap or (size == "near-1m" and length < 983040):
                print(f"Skipping {label}: cap {self.args.cap} leaves insufficient headroom.", flush=True)
                skipped.append({"case": label, "reason": "effective cap leaves insufficient headroom"})
                continue
            for repeat in range(1, requests_per_size + 1):
                attempt_status = self.attempt("context", length, 1, 1, OUTPUT, pass_number=repeat)
                if attempt_status >= 128 or attempt_status == 124:
                    status = attempt_status
                    break
                status = status or attempt_status
            if status >= 128 or status == 124:
                break
        write_json(self.directory / f"context-summary-{uuid4().hex}.json", {
            "effective_cap": self.args.cap, "context_size": self.args.context_size,
            "requests_per_size": requests_per_size,
            "largest_successful_input": self.largest,
            "skipped": skipped, "exit_code": status,
        })
        print(f"Largest successful input this invocation: {self.largest}")
        return status


def speed_metadata(args):
    if args.speed_file is None or not args.speed_revision or not args.speed_license:
        raise ValueError("Speed requires --speed-file, --speed-revision and --speed-license")
    if len(args.speed_revision) != 40 or any(c not in "0123456789abcdef" for c in args.speed_revision):
        raise ValueError("Provide the full SPEED-Bench commit SHA")
    raw = args.speed_file.read_bytes()
    samples = [json.loads(line) for line in raw.splitlines() if line.strip()]
    ids = [sample["id"] for sample in samples]
    if not 4 <= len(ids) <= 16 or len(set(ids)) != len(ids):
        raise ValueError("Provide 4–16 distinct sample IDs")
    if not all(isinstance(sample["prompt"], str) and sample["prompt"].strip() for sample in samples):
        raise ValueError("Each SPEED-Bench sample needs nonempty prompt text")
    return {"repo": "nvidia/SPEED-Bench", "revision": args.speed_revision,
            "license": args.speed_license, "sample_ids": ids,
            "jsonl_sha256": hashlib.sha256(raw).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("smoke", "tiny", "baseline", "speed", "context"))
    parser.add_argument("--input-tokens", type=int, choices=BASELINE_INPUTS,
                        help="Run one baseline input size")
    parser.add_argument("--concurrency", type=int, choices=BASELINE_CONCURRENCIES,
                        help="Run one baseline concurrency")
    parser.add_argument("--context-size", choices=CONTEXT_SIZES, help="Test one context size")
    parser.add_argument("--context-requests", type=int, metavar="N",
                        help="Run N sequential requests per context size (default: 1)")
    parser.add_argument("--passes", type=int, default=2, choices=(1, 2))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--timeout", type=int, default=1800, help="Seconds per attempt")
    parser.add_argument("--cap", type=int, help="Effective cap confirmed after restart with auto")
    parser.add_argument("--speed-file", type=Path)
    parser.add_argument("--speed-revision")
    parser.add_argument("--speed-license")
    args = parser.parse_args()
    try:
        rate = Decimal(os.getenv("GPU_RATE_USD_PER_HOUR", ""))
        if not rate.is_finite() or rate <= 0:
            raise InvalidOperation
    except InvalidOperation:
        parser.error("Set GPU_RATE_USD_PER_HOUR to the live positive numeric USD/hour rate")
    if args.timeout < 1 or (args.seed is not None and not 0 <= args.seed < 2**31 - 100):
        parser.error("Use a positive timeout and a seed between 0 and 2147483547")
    if args.mode == "context" and (args.cap is None or args.cap <= 65536):
        parser.error("Provide --cap from the server restarted with max-model-len auto")
    if args.mode != "baseline" and (args.input_tokens or args.concurrency):
        parser.error("--input-tokens and --concurrency apply to baseline mode")
    if args.mode != "context" and (args.context_size or args.context_requests is not None):
        parser.error("--context-size and --context-requests apply to context mode")
    if args.context_requests is not None and args.context_requests < 1:
        parser.error("--context-requests must be at least 1")
    if args.mode != "speed" and args.speed_file:
        parser.error("--speed-file applies to speed mode")
    try:
        speed = speed_metadata(args) if args.mode == "speed" else None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))

    root = Path(os.environ["RESULTS"]).resolve()
    directory = root / ("baseline" if args.mode in {"smoke", "tiny", "baseline"} else args.mode)
    directory.mkdir(parents=True, exist_ok=True)
    with (root / ".runner.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("A runner already owns this results directory")
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGALRM):
            signal.signal(sig, interrupt)
        return Runner(args, rate, directory).run(speed)


if __name__ == "__main__":
    sys.exit(main())
