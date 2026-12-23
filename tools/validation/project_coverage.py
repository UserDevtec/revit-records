"""Report coverage on arbitrary projects without restricting the denominator to recognized classes."""

import csv, json, sys
from collections import Counter, defaultdict
from pathlib import Path
from revit_records.geometry.measure import area, limits


def coverage(folder, reference):
    with (folder / "metadata.csv").open(encoding="utf-8-sig") as file:
        categories = {
            int(r["id"]): int(r["category_id"]) if r["category_id"] else None
            for r in csv.DictReader(file)
        }
    values = {}
    if (folder / "family_values.csv").exists():
        with (folder / "family_values.csv").open(encoding="utf-8-sig", newline="") as file:
            values = {
                (int(r["owner_id"]), int(r["parameter_id"])): r
                for r in csv.DictReader(file)
            }
    parts = {}
    n = 0
    with (folder / "geometry.obj").open() as file:
        for line in file:
            if line.startswith("o "):
                key = int(line.split("_")[-1])
                offset = n + 1
                parts[key] = [[], 0]
            if line.startswith("v "):
                parts[key][0].append(list(map(float, line.split()[1:])))
                n += 1
            if line.startswith("f "):
                parts[key][1] += area(
                    [parts[key][0][int(j) - offset] for j in line.split()[1:]]
                )
    counts = Counter()
    groups = defaultdict(Counter)
    with reference.open(encoding="utf-8-sig") as file, (folder / "coverage.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as out:
        writer = csv.writer(out)
        writer.writerow(
            ["id", "category", "status", "extent_error_mm", "surface_error_percent"]
        )
        for r in map(json.loads, file):
            i = r["id"]
            counts["reference_records"] += 1
            if r.get("errors"):
                counts["records_with_export_errors"] += 1
            if (
                "category_id" in r
                and i in categories
                and categories[i] == r["category_id"]
            ):
                counts["category_matched"] += 1
            if r.get("api_class") in ("FamilyInstance", "FamilySymbol"):
                for p in r.get("parameters", []):
                    if p["id"] <= 0 or p["value"] is None:
                        continue
                    counts["reference_custom_values"] += 1
                    slot = values.get((i, p["id"]))
                    if (
                        slot
                        and slot["storage"] == p["storage"]
                        and slot["name"] == p["name"]
                    ):
                        actual = slot["value_internal"]
                        if (
                            actual == p["value"]
                            if p["storage"] == "String"
                            else abs(float(actual) - p["value"]) < 1e-8
                        ):
                            counts["custom_values_matched"] += 1
            meshes = [g for g in r.get("geometry", []) if g.get("indices")]
            if not meshes:
                continue
            category = r.get("category") or r["api_class"]
            status = "missing"
            delta = err = None
            if i in parts and parts[i][1]:
                points, measured = parts[i]
                delta = max(
                    abs(x - y)
                    for x, y in zip(
                        limits(points),
                        limits([p for m in meshes for p in m["vertices_mm"]]),
                    )
                )
                expected = sum(
                    area([m["vertices_mm"][j] for j in tri])
                    for m in meshes
                    for tri in m["indices"]
                )
                err = abs(measured / expected - 1) * 100 if expected else float("inf")
                status = "matched" if delta < 0.1 and err <= 1 else "different"
            groups[category][status] += 1
            counts[status] += 1
            writer.writerow([i, category, status, delta, err])
    (folder / "coverage.json").write_text(
        json.dumps(dict(totals=counts, meshes=groups), indent=2), encoding="utf8"
    )
    print(counts)


if __name__ == "__main__":
    coverage(Path(sys.argv[1]), Path(sys.argv[2]))
