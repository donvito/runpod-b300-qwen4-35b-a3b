"""GPU-free syntax and fixture tests. Run with python3 tests/preflight.py."""
import csv
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def read_csv(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


for script in sorted((ROOT / "scripts").glob("*.sh")):
    subprocess.run(["/bin/bash", "-n", str(script)], check=True)

with tempfile.TemporaryDirectory(prefix="b300-preflight-") as tmp:
    env = dict(os.environ, RESULTS=tmp, GPU_RATE_USD_PER_HOUR="3.60",
               BENCH_BIN=str(ROOT / "tests/vllm-stub"), STUB_MODE="")
    env.pop("MODEL_REV", None)
    directory = Path(tmp) / "baseline"

    def run(mode, expected, *options, **changes):
        result = subprocess.run(["/bin/bash", "scripts/bench.sh", mode, "--seed", "42", *options],
                                cwd=ROOT, env=dict(env, **changes), capture_output=True, text=True)
        assert result.returncode == expected, (result.stdout, result.stderr)

    run("tiny", 2, GPU_RATE_USD_PER_HOUR="")
    assert not directory.exists()
    run("baseline", 0)
    run("tiny", 7, STUB_MODE="crash")
    run("tiny", 1, STUB_MODE="partial")
    cost = read_csv(directory / "cost.csv")
    summary = read_csv(directory / "summary.csv")
    measured = [row for row in summary if row["phase"] == "baseline"]
    assert len(measured) == 8
    assert {(row["input_target"], row["concurrency"], row["pass"]) for row in measured} == {
        (length, concurrency, repeat)
        for length in ("8192", "32768") for concurrency in ("1", "4") for repeat in ("1", "2")
    }
    assert all(row["completed"] == "32" and row["p95_e2el_ms"] == "130" for row in measured)
    assert [row["phase"] for row in summary[:13]] == ["tiny"] + ["warmup", "baseline", "baseline"] * 4
    assert len({row["seed"] for row in summary[:13]}) == 13
    assert len({row["run_id"] for row in cost}) == len(cost) == len(summary) == 15
    assert [row["exit_code"] for row in cost[-3:]] == ["0", "7", "1"]
    assert summary[-2]["completed"] == "" and summary[-1]["errors"] == "1"

    for row, metrics in zip(cost, summary):
        record = json.loads((directory / (row["run_id"] + ".json")).read_text())
        assert record["run_id"] == row["run_id"] == metrics["run_id"]
        assert str(record["exit_code"]) == row["exit_code"] == metrics["exit_code"]
        assert record["start_utc"] == row["start_utc"] and record["end_utc"] == row["end_utc"]
        assert datetime.fromisoformat(row["end_utc"].replace("Z", "+00:00")) >= datetime.fromisoformat(
            row["start_utc"].replace("Z", "+00:00"))
        elapsed = Decimal(row["elapsed_s"])
        estimate = Decimal(row["gpu_est_usd"])
        assert elapsed > 0 and estimate > 0
        assert abs(estimate - elapsed * Decimal(row["gpu_usd_hr"]) / 3600) <= Decimal("0.000000002")
        if record["raw_result"]:
            raw = json.loads((directory / record["raw_result"]).read_text())
            assert raw["fixture"] == "SYNTHETIC TEST DATA ONLY"
        else:
            assert row["command_exit_code"] == "7"

    run("baseline", 0, "--input-tokens", "32768", "--concurrency", "4")
    selected = read_csv(directory / "summary.csv")[len(summary):]
    assert [row["phase"] for row in selected] == ["tiny", "warmup", "baseline", "baseline"]
    assert all(row["input_target"] == "32768" and row["concurrency"] == "4" for row in selected[1:])
    run("context", 0, "--cap", "131072", "--context-size", "128k")
    context_dir = Path(tmp) / "context"
    context_summary, = context_dir.glob("context-summary-*.json")
    context_result = json.loads(context_summary.read_text())
    assert [case["case"] for case in context_result["skipped"]] == ["128K"]
    assert context_result["largest_successful_input"] is None
    assert not (context_dir / "cost.csv").exists()

    subprocess.run([sys.executable, str(ROOT / "scripts/export_report.py"), tmp], check=True)
    report_path = Path(tmp) / "results.json"
    report = json.loads(report_path.read_text())
    assert len(report["attempts"]) == 19
    assert sum(run["phase"] == "baseline" for run in report["attempts"]) == 10
    assert any(run["exit_code"] == 7 and run["gpu_est_usd"] for run in report["attempts"])
    assert report["context_summaries"] == [context_result]
    assert all("command" not in run and "detail" not in run for run in report["attempts"])
    html = report_path.with_suffix(".html").read_text()
    assert "<h2>Baseline</h2>" in html and "128K skipped" in html and "Failed (7)" in html

    copied = Path(tmp) / "copied"
    copied.mkdir()
    copied_json = copied / report_path.name
    copied_json.write_bytes(report_path.read_bytes())
    subprocess.run([sys.executable, str(ROOT / "scripts/export_report.py"), str(copied_json)], check=True)
    assert copied_json.with_suffix(".html").read_text() == html

print("PASS: JSON and HTML export, case selection, context headroom skip, shell syntax, tiny and full matrix, required rate, success, subprocess failure, partial result, and cost linkage")
