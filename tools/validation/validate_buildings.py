"""Compare offline buildings to C# by element, including stair assemblies."""

import json, sys
from pathlib import Path
from collections import Counter, defaultdict
from revit_records.geometry.measure import area, limits
from tools.validation.validate_complex import compare, run


def audit(out, reference):
    result = compare(out, reference)
    records = {
        r["id"]: r for r in map(json.loads, reference.open(encoding="utf-8-sig"))
    }
    rows = {
        r["id"]: r
        for r in json.loads((out / "model.json").read_text(encoding="utf8"))[
            "candidates"
        ]
    }
    pts = [None]
    parts = defaultdict(list)
    for line in (out / "geometry.obj").read_text().splitlines():
        if line.startswith("o "):
            key = int(line.split("_")[-1])
        if line.startswith("v "):
            pts.append(list(map(float, line.split()[1:])))
        if line.startswith("f "):
            parts[key].append([pts[int(j)] for j in line.split()[1:]])
    counts = Counter()
    observations = []
    fields = {
        -1001361: "sill_mm",
        -1007200: "level",
        -1007201: "top_level",
        -1007206: "riser_height_mm",
        -1007250: "tread_depth_mm",
        -1007246: "risers",
        -1151305: "risers",
        -1151306: "treads",
        -1151307: "riser_height_mm",
        -1151308: "tread_depth_mm",
        -1151309: "width_mm",
    }
    for i, r in records.items():
        if r["errors"]:
            result["errors"].append([i, "C# export error"])
        meshes = [g for g in r["geometry"] if g.get("indices")]
        if not meshes:
            continue
        row = rows.get(i, {})
        faces = parts.get(i, [])
        if r["api_class"] == "Stairs":
            run_id = row.get("run_id")
            faces = parts.get(run_id, []) + [
                f
                for x in rows.values()
                if x["kind"] == "StairsSupport" and x.get("host") == run_id
                for f in parts.get(x["id"], [])
            ]
        if not faces:
            result["errors"].append([i, "missing mesh"])
            continue
        if row.get("type_id") != r["type_id"]:
            result["errors"].append([i, "type id"])
        ref_area = sum(
            area([m["vertices_mm"][j] for j in t]) for m in meshes for t in m["indices"]
        )
        error = abs(sum(area(f) for f in faces) / ref_area - 1) * 100
        delta = max(
            abs(x - y)
            for x, y in zip(
                limits([p for f in faces for p in f]),
                limits([p for m in meshes for p in m["vertices_mm"]]),
            )
        )
        if error > 0.01 or delta > 0.1:
            result["errors"].append([i, "geometry", delta, error])
        counts[r["category"]] += 1
        observations.append(
            dict(
                id=i,
                category=r["category"],
                extent_error_mm=delta,
                area_error_percent=error,
            )
        )
        params = r["parameters"][:]
        if r["category_id"] in (-2000023, -2000014):
            params += records[r["type_id"]]["parameters"]
        for p in params:
            field = fields.get(p["id"])
            if r["category_id"] in (-2000023, -2000014):
                field = {-1001300: "height_mm", -1001301: "width_mm"}.get(
                    p["id"], field
                )
            if field and p["value"] is not None:
                expected = p["value"] * (304.8 if field.endswith("_mm") else 1)
                if abs(row.get(field, -1e10) - expected) > 0.0011:
                    result["errors"].append([i, field])
                else:
                    result["passed"][field] = 1 + result["passed"].get(field, 0)
    result.update(mesh_categories=dict(counts), observations=observations)
    (out / "checks.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(counts, len(result["errors"]), result["errors"][:4])
    return not result["errors"]


if __name__ == "__main__":
    root, dest = map(Path, sys.argv[1:])
    ok = True
    for name in ("house2", "house3", "house4"):
        run(root / (name + ".rvt"), dest / name)
        ok &= audit(dest / name, root / (name + ".jsonl"))
    sys.exit(0 if ok else 1)
