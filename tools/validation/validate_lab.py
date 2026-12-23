"""Compare offline family structure with the C# FamilyManager export."""

from pathlib import Path
import math, json, sys
from collections import Counter


def audit(actual, expected):
    errors = []
    counts = Counter()
    for group in ("planes", "lines", "parameters"):
        found = {r["id"]: r for r in actual[group]}
        wanted = {r["id"]: r for r in expected[group]}
        if set(found) != set(wanted) or len(found) != len(actual[group]):
            errors.append((group, "ID mismatch", list(set(found) ^ set(wanted))[:8]))
        for i in found.keys() & wanted.keys():
            r, q = found[i], wanted[i]
            if r.get("name") != q.get("name"):
                errors.append((group, i, "name", r.get("name"), q.get("name")))
            if group != "parameters":
                for k in ("start", "end"):
                    if math.dist(q[k], r[k]) > 0.001:
                        errors.append((group, i, k, r[k], q[k]))
            else:
                if sorted((x["owner"], x["id"]) for x in r["links"]) != sorted(
                    (x["owner"], x["id"]) for x in q["links"]
                ):
                    errors.append((i, "links"))
                for k in ("instance", "formula"):
                    if r[k] != q[k]:
                        errors.append((i, k, r[k], q[k]))
                if bool(r.get("formula_present")) != bool(q["formula"]):
                    errors.append((i, "formula marker"))
                a, b = [{p["type"]: p["value"] for p in t["values"]} for t in (r, q)]
                if a != b:
                    errors.append((i, "values", a, b))
                counts["values"] += len(b)
                counts["formulas"] += int(bool(q["formula"]))
                counts["links"] += len(q["links"])
            counts[group] += 1
    return counts, errors


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:3])
    total = Counter()
    failed = False
    for path in sorted(root.glob("*.family.json")):
        name = path.name.split(".")[0]
        counts, errors = audit(
            json.loads(
                (out / name / "family_structure.json").read_text(encoding="utf-8")
            ),
            json.loads(path.read_text(encoding="utf-8-sig")),
        )
        print(name, errors[:3] if errors else "OK")
        total.update(counts)
        failed |= bool(errors)
    print(total)
    sys.exit(int(failed or not total))
