"""Compare the synthetic atlas to the independent Revit API export."""

import csv
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict
from revit_records.geometry.measure import area, limits
from tools.validation.project_coverage import coverage


def measure(groups):
    points = [p for vertices, _ in groups for p in vertices]
    surface = sum(
        area([vertices[j] for j in face])
        for vertices, faces in groups
        for face in faces
    )
    return limits(points), surface


def validate(root, report):
    source = root / "Atlas.jsonl"
    coverage(report, source)

    def read(name):
        return json.loads(
            (root / ("Atlas." + name + ".json")).read_text(encoding="utf8")
        )

    with source.open(encoding="utf-8-sig") as file:
        reference = {r["id"]: r for r in map(json.loads, file)}
    with (report / "coverage.csv").open(encoding="utf-8-sig") as file:
        checks = {int(r["id"]): r for r in csv.DictReader(file)}
    page = (report / "webgl.html").read_text(encoding="utf8")
    scene = json.loads(page.split('id="scene">')[1].split("</script>")[0])
    meshes = {int(i): g for i, g in scene["meshes"].items()}
    rows = {r["id"]: r for r in scene["candidates"]}
    totals = json.loads((report / "coverage.json").read_text())["totals"]
    failures = []
    for key, expected in [
        ("category_matched", "reference_records"),
        ("custom_values_matched", "reference_custom_values"),
    ]:
        if totals.get(key) != totals[expected]:
            failures.append(key)
    if totals.get("records_with_export_errors"):
        failures.append("API export errors")
    for r in read("native"):
        if r.get("id") not in reference:
            failures.append(r["name"])
    catalog = read("categories")
    for entries, field, kind in [
        (catalog, "examples", "DirectShape"),
        (read("families"), "instances", "FamilyInstance"),
    ]:
        for r in entries:
            if not r.get("valid", True):
                continue
            ids = r[field]
            if len(set(ids)) != 2 or any(
                i not in meshes
                or rows[i]["kind"] != kind
                or rows[i]["category_id"] != r["id"]
                or reference[i]["api_class"] != kind
                or checks.get(i, {}).get("status") != "matched"
                for i in ids
            ):
                failures.append(r["category"])

    # Members and opening outlines are curves, with no reference triangles.
    def segments(paths):
        return sorted(
            tuple(sorted(tuple(round(x, 3) for x in pt) for pt in path))
            for path in paths
        )

    for i, rec in reference.items():
        if rec.get("api_class") not in ("AnalyticalMember", "AnalyticalOpening"):
            continue
        coords, edges = meshes.get(i, ([], []))
        expected = segments(
            g["points_mm"] for g in rec["geometry"] if g["kind"] == "curve"
        )
        if not expected or expected != segments(
            [coords[j] for j in edge] for edge in edges
        ):
            failures.append(i)
    by_name = {r["name"]: r["id"] for r in read("native") if "id" in r}
    shaft = by_name["Two-storey shaft"]
    top = by_name["F20 - shaft slab"]
    if rows.get(shaft, {}).get("cut_floor_ids") != [top] or rows.get(top, {}).get(
        "shaft_ids"
    ) != [shaft]:
        failures.append("shaft cut relationship")
    # The API repeats the three child solids under the assembly ID.
    (stair,) = [i for i in checks if reference[i]["api_class"] == "Stairs"]
    runs = {
        i
        for i, r in rows.items()
        if r.get("host") == stair and r["kind"] == "StairsRun"
    }
    children = runs | {
        i
        for i, r in rows.items()
        if r.get("host") in runs and r["kind"] == "StairsSupport"
    }
    ext, surface = measure([meshes[i] for i in sorted(children)])
    target, expected = measure(
        [
            (g["vertices_mm"], g["indices"])
            for g in reference[stair]["geometry"]
            if g.get("indices")
        ]
    )
    delta = max(abs(x - y) for x, y in zip(ext, target))
    percent = abs(surface / expected - 1) * 100
    print("Stair assembly", sorted(children), delta, "mm", percent, "%")
    if len(children) != 3 or delta >= 0.1 or percent > 1 or stair in meshes:
        failures.append("stairs")
    different = []
    for i, check in checks.items():
        if i == stair:
            continue
        if i not in meshes or check["status"] == "missing":
            failures.append(i)
        elif check["status"] != "matched":
            different.append(
                (
                    i,
                    rows[i].get("mark"),
                    check["extent_error_mm"],
                    check["surface_error_percent"],
                )
            )
    print("Outside tolerance", different)
    counts = defaultdict(Counter)
    for i in meshes:
        row = rows[i]
        if row.get("category_id") != reference[i].get("category_id"):
            failures.append(i)
        counts[row["category_id"]][row["kind"]] += 1
    print(len(meshes), "drawn", len(counts), "categories")
    lines = [
        "# Atlas category inventory",
        "",
        "Counts refer to drawn objects, including lines. A dash means no separate geometry. A DirectShape or generic frame tests placement and category mapping only. Category names come from the project API.",
        "",
        "| Class | Category | ID | Drawn objects by reader class |",
        "| --- | --- | ---: | --- |",
    ]
    for c in sorted(catalog, key=lambda c: (c["kind"], c["category"])):
        rendered = ", ".join(
            f"{n} × {k}" for k, n in sorted(counts.get(c["id"], {}).items())
        )
        lines.append(
            f"| {c['kind']} | {c['category']} | {c['id']} | {rendered or '–'} |"
        )
    (report / "categories.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    if failures or different:
        raise SystemExit(
            f"Failures: {failures}. Out-of-tolerance meshes: {len(different)}"
        )


if __name__ == "__main__":
    validate(Path(sys.argv[1]), Path(sys.argv[2]))
