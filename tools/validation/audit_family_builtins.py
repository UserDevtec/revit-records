"""Compare populated API built-in slots with offline RFA fields by owner and ID."""

import csv
import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


def audit(folder, reference):
    slots = defaultdict(dict)
    with (folder / "builtin_values.csv").open(encoding="utf-8-sig", newline="") as src:
        for row in csv.DictReader(src):
            owner = int(row["owner_id"])
            pid = int(row["parameter_id"])
            if pid in slots[owner]:
                raise ValueError(f"duplicate built-in slot {owner}/{pid}")
            slots[owner][pid] = row["value_internal"]
    counts = defaultdict(Counter)
    opener = gzip.open if reference.suffix == ".gz" else open
    with opener(reference, "rt", encoding="utf-8-sig") as src:
        for obj in map(json.loads, src):
            values = slots.get(obj["id"], {})
            for field in obj.get("parameters", []):
                pid = field["id"]
                if pid >= 0 or field["value"] is None:
                    continue
                key = obj["api_class"], pid, field["name"]
                actual = values.get(pid)
                if actual is None:
                    status = "missing"
                elif field.get("storage") == "Double":
                    status = (
                        "matched"
                        if math.isclose(
                            float(actual),
                            float(field["value"]),
                            rel_tol=1e-10,
                            abs_tol=1e-9,
                        )
                        else "different"
                    )
                else:
                    status = "matched" if actual == str(field["value"]) else "different"
                counts[key][status] += 1
    total = Counter()
    with (folder / "builtin_coverage.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as dst:
        writer = csv.writer(dst)
        writer.writerow(["class", "id", "name", "matched", "different", "missing"])
        for key, c in sorted(counts.items()):
            total.update(c)
            writer.writerow([*key, c["matched"], c["different"], c["missing"]])
    return total


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    print(audit(args.folder, args.reference))
