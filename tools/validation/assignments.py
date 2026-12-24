"""Compare offline RVT assignments with the native element JSONL export."""

from collections import Counter
import csv
import json
from pathlib import Path
import sys


def compare(folder, reference):
    with (folder / "lifecycle.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = {int(r["id"]): r for r in csv.DictReader(file)}
    fields = {
        -1012100: "phase_created_id",
        -1012101: "phase_demolished_id",
        -1002053: "workset_id",
        -1013201: "design_option_id",
    }
    totals = Counter()
    with reference.open(encoding="utf-8-sig") as file:
        for record in map(json.loads, file):
            for param in record["parameters"]:
                key = fields.get(param["id"])
                if key and param["value"] is not None:
                    actual = rows.get(record["id"], {}).get(key)
                    status = "matched" if actual == str(param["value"]) else "different"
                    totals[key + "_" + status] += 1
    return totals


if __name__ == "__main__":
    print(compare(Path(sys.argv[1]), Path(sys.argv[2])))
