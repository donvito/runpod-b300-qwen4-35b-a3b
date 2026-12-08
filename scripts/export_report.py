"""Export benchmark JSON and render a standalone HTML report."""
import argparse
from html import escape
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


ATTEMPT_FIELDS = (
    "run_id", "phase", "state", "start_utc", "end_utc", "model", "model_revision",
    "image_digest", "input_target", "input_min", "input_max", "output_target",
    "effective_cap", "concurrency", "pass", "seed", "requested", "completed",
    "errors", "total_output_tokens", "output_throughput", "p50_ttft_ms",
    "p95_ttft_ms", "p50_tpot_ms", "p95_tpot_ms", "p50_e2el_ms", "p95_e2el_ms",
    "elapsed_s", "gpu_usd_hr", "gpu_est_usd", "exit_code",
)
SECTIONS = [
    ("Baseline", "baseline"),
    ("SPEED-Bench", "speed"),
    ("Long context", "context"),
    ("Smoke checks and warmups", "smoke", "tiny", "warmup"),
]
HEADINGS = (
    "Run ID", "Target input", "Actual input", "Concurrency", "Pass",
    "Completed / requested", "Errors", "Output tok/s",
    "TTFT p50 / p95 (ms)", "TPOT p50 / p95 (ms)", "End-to-end p50 / p95 (ms)",
    "Est. GPU cost (USD)", "Status",
)


def collect(directory):
    attempts = []
    contexts = []
    for mode in ("baseline", "speed", "context"):
        for path in sorted((directory / mode).glob("*.json")):
            if path.name.endswith(".vllm.json"):
                continue
            record = json.loads(path.read_text(encoding="utf-8"))
            if mode == "context" and path.name.startswith("context-summary-"):
                contexts.append(record)
            elif record.get("run_id") == path.stem:
                attempts.append({field: record.get(field) for field in ATTEMPT_FIELDS})
    attempts.sort(key=lambda run: (run["start_utc"] or "", run["run_id"]))
    return {"schema_version": 1, "attempts": attempts, "context_summaries": contexts}


def display(value):
    if value is None:
        return "—"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return escape(str(value))


def pair(run, first, second):
    if run[first] is None and run[second] is None:
        return "—"
    return f"{display(run[first])} / {display(run[second])}"


def table(rows):
    headings = "".join(f'<th scope="col">{heading}</th>' for heading in HEADINGS)
    body = []
    for run in rows:
        if run["exit_code"] is None:
            status = "Started"
        elif run["exit_code"] == 0:
            status = "OK"
        else:
            status = f'Failed ({display(run["exit_code"])})'
        tokens = display(run["input_min"])
        if run["input_min"] != run["input_max"]:
            tokens += "–" + display(run["input_max"])
        run_id = f'<code>{display(run["run_id"])}</code>'
        details = (
            f'{run_id}<details><summary>Run details</summary>'
            f'<dl><dt>Phase</dt><dd>{display(run["phase"])}</dd>'
            f'<dt>Started (UTC)</dt><dd>{display(run["start_utc"])}</dd>'
            f'<dt>Model revision</dt><dd>{display(run["model_revision"])}</dd>'
            f'<dt>Image digest</dt><dd>{display(run["image_digest"])}</dd>'
            f'<dt>Seed</dt><dd>{display(run["seed"])}</dd></dl></details>'
        )
        cells = [
            details, display(run["input_target"]), tokens, display(run["concurrency"]),
            display(run["pass"]), pair(run, "completed", "requested"), display(run["errors"]),
            display(run["output_throughput"]), pair(run, "p50_ttft_ms", "p95_ttft_ms"),
            pair(run, "p50_tpot_ms", "p95_tpot_ms"), pair(run, "p50_e2el_ms", "p95_e2el_ms"),
            display(run["gpu_est_usd"]), status,
        ]
        body.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return f'<div class="table"><table><thead><tr>{headings}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def render(report):
    attempts = report["attempts"]
    context_summaries = report["context_summaries"]
    successful_lengths = [
        row["largest_successful_input"] for row in context_summaries
        if row.get("largest_successful_input") is not None
    ]
    context_notes = []
    if successful_lengths:
        context_notes.append(f"<p>Largest successful input: {max(successful_lengths):,} tokens.</p>")
    skipped = []
    for row in context_summaries:
        for probe in row.get("skipped", []):
            skipped.append(
                f'<li>{display(probe.get("case"))} skipped at cap '
                f'{display(row.get("effective_cap"))}: {display(probe.get("reason"))}</li>'
            )
    if skipped:
        context_notes.append("<ul>" + "".join(skipped) + "</ul>")

    sections = []
    for title, *phases in SECTIONS:
        rows = [row for row in attempts if row["phase"] in phases]
        notes = "".join(context_notes) if phases == ["context"] else ""
        if rows or notes:
            sections.append(f"<section><h2>{title}</h2>{notes}{table(rows) if rows else ''}</section>")
    names = ", ".join(display(name) for name in sorted({row["model"] for row in attempts if row["model"]}))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Benchmark results</title>
<style>
:root {{ color-scheme: light; font: 16px/1.5 system-ui, sans-serif; color: #17263b; background: #f5f7fa; }}
body {{ margin: 0; }}
main {{ max-width: 1500px; margin: auto; padding: 2rem clamp(1rem, 4vw, 3rem); }}
h1 {{ margin: 0 0 .25rem; line-height: 1.1; font-size: clamp(1.75rem, 4vw, 2.75rem); }}
section {{ margin-top: 2rem; }}
h2 {{ margin-bottom: .5rem; }}
.table {{ overflow-x: auto; border: 1px solid #c7d4e3; border-radius: .55rem; background: white; }}
table {{ width: 100%; border-collapse: collapse; font-size: .875rem; font-variant-numeric: tabular-nums; }}
th, td {{ text-align: right; padding: .6rem .7rem; vertical-align: top; border-bottom: 1px solid #e3eaf2; }}
th {{ color: #142d47; background: #eaf0f8; }}
th:first-child, td:first-child {{ text-align: left; min-width: 11rem; }}
td:not(:first-child) {{ white-space: nowrap; }}
tr:last-child td {{ border-bottom: 0; }}
code, dd {{ overflow-wrap: anywhere; }}
summary {{ cursor: pointer; }}
dl {{ margin: .5rem 0 0; }}
dt {{ font-weight: 600; }}
dd {{ margin: 0 0 .25rem; }}
</style>
</head>
<body><main>
<h1>Benchmark results</h1>
{f'<p>{names}</p>' if names else ''}
<p>TTFT is time to first token. TPOT is time per output token. GPU costs are estimates from metered attempts.</p>
{''.join(sections) or '<p>No benchmark attempts found.</p>'}
</main></body>
</html>
"""


def write_atomic(path, contents):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(contents)
            stream.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Results directory or an exported results.json")
    args = parser.parse_args()
    directory = args.source if args.source.is_dir() else args.source.parent
    try:
        if args.source.is_dir():
            report = collect(directory)
            if not report["attempts"] and not report["context_summaries"]:
                raise ValueError(f"No benchmark results found under {directory}")
            write_atomic(directory / "results.json", json.dumps(report, indent=2, allow_nan=False) + "\n")
            print(directory / "results.json")
        else:
            report = json.loads(args.source.read_text(encoding="utf-8"))
            if report.get("schema_version") != 1:
                raise ValueError("Expected a version 1 benchmark export")
        html_path = directory / "results.html"
        write_atomic(html_path, render(report))
        print(html_path)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
