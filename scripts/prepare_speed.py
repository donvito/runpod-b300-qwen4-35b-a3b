"""Extract unmasked single-turn prompts from a SPEED-Bench qualitative file."""
import argparse
from collections import Counter
import json
from pathlib import Path

import pyarrow.parquet as parquet

parser = argparse.ArgumentParser(
    description=__doc__,
    epilog="For example, use --category coding, writing, or qa (question answering). "
           "Use --list-categories to see the categories and usable prompt counts "
           "in your downloaded file.",
)
parser.add_argument("parquet", type=Path, help="SPEED-Bench qualitative Parquet file")
parser.add_argument("output", type=Path, nargs="?", help="New output JSONL file")
parser.add_argument("--num-prompts", type=int, default=8, metavar="N",
                    help="Number of prompts to extract, from 4 to 16 (default: 8).")
selection = parser.add_mutually_exclusive_group()
selection.add_argument(
    "--category", type=str.lower, metavar="NAME",
    help="Select prompts from one category. Default: allow prompts from any category.",
)
selection.add_argument(
    "--list-categories", action="store_true",
    help="List categories and usable prompt counts without writing JSONL.",
)
args = parser.parse_args()
if not 4 <= args.num_prompts <= 16:
    parser.error("--num-prompts must be between 4 and 16")
if not args.list_categories and args.output is None:
    parser.error("Provide an output JSONL path unless using --list-categories")

rows = parquet.read_table(args.parquet, columns=["question_id", "category", "turns"]).to_pylist()
counts = Counter()
samples = []
for row in sorted(rows, key=lambda row: str(row["question_id"])):
    category = row["category"].lower()
    counts.setdefault(category, 0)
    turns = row["turns"]
    if not turns or len(turns) != 1 or not isinstance(turns[0], str):
        continue
    prompt = turns[0]
    if not prompt.strip() or "FULL BENCHMARK DATA SHOULD BE FETCHED" in prompt:
        continue
    counts[category] += 1
    if args.category is None or category == args.category:
        samples.append({"id": str(row["question_id"]), "prompt": prompt})

if args.list_categories:
    print("Category\tUsable prompts")
    for category, count in sorted(counts.items()):
        print(f"{category}\t{count}")
    parser.exit()
if args.category is not None and args.category not in counts:
    parser.error(f"Unknown category {args.category!r}. Use --list-categories to see valid names.")
if len(samples) < args.num_prompts:
    parser.error(f"Found {len(samples)} usable prompts for {args.num_prompts} requested.")

args.output.parent.mkdir(parents=True, exist_ok=True)
try:
    with args.output.open("x") as out:
        for sample in samples[:args.num_prompts]:
            print(json.dumps(sample, ensure_ascii=False), file=out)
except FileExistsError:
    parser.error(f"{args.output} already exists. Choose a new output path.")
