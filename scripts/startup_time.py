"""Measure vLLM launch-to-ready time from the Pod's UTC startup log."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import re


LAUNCH = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
READY = re.compile(
    r"\b(?P<date>(?:\d{4}-)?\d{2}-\d{2})[ T](?P<time>\d{2}:\d{2}:\d{2})"
    r".*OpenAI server is ready to accept requests"
)


def latest_log(directory, cap):
    logs = [path for path in directory.glob(f"startup-{cap}.*") if path.is_file()]
    if not logs:
        raise ValueError(f"No startup-{cap} log found in {directory}. Pass --log to select one.")
    return max(logs, key=lambda path: (path.stat().st_mtime_ns, path.name))


def read_startup(path):
    started = None
    with path.open(encoding="utf-8", errors="replace") as log:
        for line in log:
            if started is None:
                if LAUNCH.fullmatch(line.strip()):
                    started = datetime.strptime(line.strip(), "%Y-%m-%dT%H:%M:%SZ")
                continue

            marker = READY.search(line)
            if marker is None:
                continue

            day = marker["date"]
            if len(day) == 5:
                year = started.year + (started.month == 12 and day.startswith("01-"))
                day = f"{year}-{day}"
            ready = datetime.fromisoformat(f"{day}T{marker['time']}")
            elapsed = int((ready - started).total_seconds())
            if elapsed < 0:
                raise ValueError(f"Readiness precedes launch in {path}. Check that the log uses UTC.")
            return started.replace(tzinfo=timezone.utc), ready.replace(tzinfo=timezone.utc), elapsed

    if started is None:
        raise ValueError(f"No UTC launch timestamp found in {path}.")
    raise ValueError(f"No readiness timestamp found in {path}. Startup is incomplete or failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cap", choices=("auto", "65536"), default="auto",
                        help="Select the latest startup log for this cap (default: auto)")
    parser.add_argument("--results-dir", type=Path,
                        default=Path(os.getenv("RESULTS") or "results"),
                        help="Directory to search for startup logs (default: $RESULTS or results)")
    parser.add_argument("--log", type=Path, help="Use this exact startup log")
    reference = parser.add_mutually_exclusive_group()
    reference.add_argument("--compare-log", type=Path, help="Compare against another startup log")
    reference.add_argument("--compare-seconds", type=int, help="Compare against a known startup duration")
    args = parser.parse_args()
    if args.compare_seconds is not None and args.compare_seconds < 0:
        parser.error("--compare-seconds must be nonnegative.")

    try:
        log = args.log or latest_log(args.results_dir, args.cap)
        started, ready, elapsed = read_startup(log)
        minutes, seconds = divmod(elapsed, 60)
        lines = [
            f"Startup log: {log}",
            f"Launch UTC: {started:%Y-%m-%dT%H:%M:%SZ}",
            f"Ready UTC: {ready:%Y-%m-%dT%H:%M:%SZ}",
            f"vLLM startup: {elapsed}s ({minutes}m {seconds:02d}s)",
        ]
        comparison = args.compare_seconds
        if args.compare_log is not None:
            _, _, comparison = read_startup(args.compare_log)
            lines.append(f"Reference log: {args.compare_log}")
        if comparison is not None:
            lines.append(f"Reference startup: {comparison}s")
            lines.append(f"Difference: {elapsed - comparison:+d}s (positive means slower)")

        report = "\n".join(lines) + "\n"
        timing_file = log.with_name(f"timing-{log.name}.txt")
        timing_file.write_text(report, encoding="utf-8")
        print(report, end="")
        print(f"Saved timing: {timing_file}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
