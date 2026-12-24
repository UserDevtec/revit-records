"""Cross-check emitted RVT built-ins with an independent C# JSONL export."""

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path


def audit(folder, reference, *probes):
    emitted = defaultdict(dict)
    with (folder / "project_builtins.csv").open(
        encoding="utf-8-sig", newline=""
    ) as stream:
        for row in csv.DictReader(stream):
            emitted[int(row["owner_id"])][int(row["parameter_id"])] = row
    counts = Counter()
    types = {}
    for path in (reference, *probes):
        with path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                record = json.loads(line)
                element = record.get("data", record)
                if "type_id" not in element or "parameters" not in element:
                    continue
                owner = element["id"]
                types[owner] = element["type_id"]
                if owner not in emitted:
                    continue
                params = {p["id"]: p for p in element["parameters"]}
                for key, row in emitted.pop(owner).items():
                    param = params.get(key)
                    status = "not exported"
                    if param and param["value"] is not None:
                        val = row["value_internal"]
                        expected = param["value"]
                        if row["storage"] == "Double" and isinstance(
                            expected, (int, float)
                        ):
                            same = math.isclose(
                                float(val), expected, rel_tol=1e-10, abs_tol=1e-9
                            )
                        else:
                            same = val == str(expected)
                        status = (
                            "matched"
                            if same
                            and param["storage"] == row["storage"]
                            and param["name"] == row["name"]
                            and (row["scope"] == "type") == element["is_type"]
                            else "different"
                        )
                    counts[key, row["name"], status] += 1
    for missing in emitted.values():
        for key, row in missing.items():
            counts[key, row["name"], "owner not exported"] += 1
    for row in json.loads((folder / "model.json").read_text(encoding="utf8"))[
        "candidates"
    ]:
        if row.get("type_builtin_parameters"):
            status = (
                "owner not exported"
                if row["id"] not in types
                else (
                    "matched" if types.get(row["id"]) == row["type_id"] else "different"
                )
            )
            counts[0, "Type binding", status] += 1
    with (folder / "builtin_checks.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as stream:
        writer = csv.writer(stream)
        writer.writerow(["parameter_id", "name", "status", "count"])
        for (key, name, status), n in sorted(counts.items()):
            writer.writerow([key, name, status, n])
    return counts


if __name__ == "__main__":
    totals = Counter()
    for (key, name, status), n in audit(
        Path(sys.argv[1]), *map(Path, sys.argv[2:])
    ).items():
        totals[("values" if key else "bindings", status)] += n
    print(totals)
