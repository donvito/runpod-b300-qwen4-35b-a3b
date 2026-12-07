"""Extract eight unmasked single-turn prompts from the pinned qualitative file."""
import argparse
import json
from pathlib import Path

import pyarrow.parquet as parquet

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("parquet", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()

samples = []
rows = parquet.read_table(args.parquet, columns=["question_id", "turns"]).to_pylist()
for row in sorted(rows, key=lambda row: str(row["question_id"])):
    turns = row["turns"]
    if not turns or len(turns) != 1 or not isinstance(turns[0], str):
        continue
    prompt = turns[0]
    if prompt.strip() and "FULL BENCHMARK DATA SHOULD BE FETCHED" not in prompt:
        samples.append({"id": str(row["question_id"]), "prompt": prompt})
    if len(samples) == 8:
        break
if len(samples) != 8:
    parser.error("Could not find eight usable prompts")
args.output.parent.mkdir(parents=True, exist_ok=True)
with args.output.open("x") as out:
    for sample in samples:
        print(json.dumps(sample, ensure_ascii=False), file=out)
