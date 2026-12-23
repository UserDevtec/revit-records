"""Run offline decoding first, then compare the results with a separate API export."""

import argparse, csv, json, math, tempfile
from pathlib import Path
from collections import Counter
from revit_records.reader import run

CLASSES = {
    "Floor",
    "Wall",
    "Level",
    "Grid",
    "FamilyInstance",
    "Opening",
    "Ceiling",
    "FootPrintRoof",
    "Extrusion",
    "Pipe",
    "CableTray",
    "Conduit",
    "Duct",
}
CASES = [
    "arc0",
    "cut0",
    "void0",
    "grid0",
    "Insert",
    "Carrier",
    "nested0",
    "combined1",
    "combined2",
    *[
        kind + str(n)
        for kind in (
            "ceiling",
            "roof",
            "pipe",
            "duct",
            "tray",
            "conduit",
            "circle",
            "equipment",
        )
        for n in (0, 1)
    ],
    "Drum",
    "Locker",
    "Panel",
    "Unit",
]


def near(a, b, tol=0.0011):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < tol
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(near(x, y, tol) for x, y in zip(a, b))
    return a == b


def bounds(points):
    return [[f(x) for x in zip(*points)] for f in (min, max)]


def compare(out, reference, focus=False):
    model = json.loads((out / "model.json").read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in model["candidates"]}
    with (out / "metadata.csv").open(encoding="utf-8-sig", newline="") as f:
        categories = {
            int(r["id"]): int(r["category_id"]) if r["category_id"] else None
            for r in csv.DictReader(f)
        }
    values = {}
    if (out / "family_values.csv").exists():
        with (out / "family_values.csv").open(encoding="utf-8-sig", newline="") as f:
            values = {
                (int(r["owner_id"]), int(r["parameter_id"])): r
                for r in csv.DictReader(f)
            }
    with (out / "geometry.obj").open() as f:
        meshes = {}
        for line in f:
            if line.startswith("o "):
                key = int(line.strip().split("_")[-1])
                meshes[key] = []
            if line.startswith("v "):
                meshes[key].append(list(map(float, line.split()[1:])))
    counts = Counter()
    missing_mesh_ids = []
    errors = []

    def test(name, actual, expected, tol=0.0011):
        if near(actual, expected, tol):
            counts[name] += 1
        else:
            errors.append([eid, name])

    with reference.open(encoding="utf-8-sig") as file:
        for record in map(json.loads, file):
            eid = record["id"]
            test("category", categories.get(eid, "absent"), record.get("category_id"))
            kind = record.get("api_class")
            if kind in ("FamilyInstance", "FamilySymbol"):
                for p in record.get("parameters", []):
                    if p["id"] <= 0 or p["value"] is None:
                        continue
                    entry = values.get((eid, p["id"]))
                    if (
                        not entry
                        or entry["name"] != p["name"]
                        or entry["storage"] != p["storage"]
                    ):
                        errors.append([eid, "parameter definition"])
                        continue
                    actual = entry["value_internal"]
                    if p["storage"] != "String":
                        actual = float(actual)
                    test("custom_" + p["storage"], actual, p["value"], 1e-8)
            if focus and kind != "FamilyInstance":
                continue
            if kind not in CLASSES and not (
                kind == "ModelLine" and record["category_id"] == -2000051
            ):
                continue
            if eid not in rows:
                errors.append([eid, "missing " + kind])
                continue
            elem = rows[eid]
            test("element", elem["kind"], kind)
            if record["type_id"] != -1 and kind not in ("Grid", "Level"):
                test("type", elem.get("type_id"), record["type_id"])
            if record["level_id"] != -1 and kind not in ("Level", "Grid"):
                test("level", elem.get("level"), record["level_id"])
            loc = record.get("location") or {}
            for k in ("start", "end", "origin", "corners", "center"):
                if loc.get(k) is not None:
                    test(k, elem.get(k + "_mm"), loc[k])
            for k in ("radius_mm", "length_mm", "parent", "children", "family", "host"):
                if k in loc:
                    test(k, elem.get(k), loc[k])
            if loc.get("center"):
                test("arc midpoint", elem.get("mid_mm"), loc["mid"])
            if kind in ("Level", "Grid"):
                test("name", elem.get("name"), record["name"])
            if kind == "FamilyInstance":
                test("type name", elem.get("type_name"), record["name"])
            for p in record["parameters"]:
                if p["value"] is None:
                    continue
                field = {
                    -1001203: "mark",
                    -1010106: "comments",
                    -1001105: "height_mm",
                    -1001951: "offset_mm",
                    -1002300: "offset_mm",
                    -1001701: "offset_mm",
                    -1001900: "thickness_mm",
                    -1001800: "start_offset_mm",
                    -1001801: "end_offset_mm",
                    -1140225: "diameter_mm",
                    -1140127: "outside_diameter_mm",
                    -1114102: "height_mm",
                    -1114101: "width_mm",
                    -1140122: "width_mm",
                    -1140121: "height_mm",
                }.get(p["id"])
                if field:
                    test(
                        field,
                        elem.get(field),
                        p["value"] * (304.8 if field.endswith("_mm") else 1),
                    )
                if (
                    kind in ("Floor", "Ceiling", "FootPrintRoof")
                    and p["name"] == "Area"
                ):
                    expected = p["value"] * 0.3048**2
                    if elem.get("circles"):
                        test(
                            "circular area within 0.02%",
                            elem["area_m2"],
                            expected,
                            expected * 0.0002,
                        )
                    else:
                        test("area", elem.get("area_m2"), expected, 1e-5)
                if kind == "Floor" and p["name"] == "Perimeter":
                    test("perimeter", elem.get("perimeter_mm"), p["value"] * 304.8)
            points = [p for g in record["geometry"] for p in g.get("vertices_mm", [])]
            if points and focus:
                if meshes.get(eid):
                    test("mesh extent", bounds(meshes[eid]), bounds(points), 0.1)
                else:
                    missing_mesh_ids.append(eid)
                box = elem.get("bounds_3d_mm")
                test(
                    "envelope",
                    bool(box)
                    and all(
                        box[0][j] - 0.01 <= x <= box[1][j] + 0.01
                        for p in points
                        for j, x in enumerate(p)
                    ),
                    True,
                )
            elif points and kind not in ("Pipe", "Conduit", "CableTray", "Duct"):
                curved = (
                    elem.get("radius_mm")
                    or elem.get("circles")
                    or any(p.get("circles") for p in elem.get("local_extrusions", []))
                )
                test(
                    "curved mesh extent" if curved else "mesh extent",
                    bounds(meshes.get(eid, [])),
                    bounds(points),
                    5.0 if curved else 0.1,
                )
    result = dict(passed=dict(counts), errors=errors)
    if focus:
        result["missing_mesh_ids"] = missing_mesh_ids
        print(
            counts["mesh extent"],
            "mesh extents matched,",
            len(missing_mesh_ids),
            "meshes unavailable",
        )
    return result


def suite(root):
    results = {}
    for name in CASES:
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "decoded"
            run(root / (name + (".rfa" if name[0].isupper() else ".rvt")), folder)
            results[name] = compare(folder, root / (name + ".jsonl"))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--reference",
        type=Path,
        help="Compare an existing decoded directory against one C# family export",
    )
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    results = (
        {"family": compare(args.directory, args.reference, True)}
        if args.reference
        else suite(args.directory)
    )
    if args.save:
        args.save.write_text(json.dumps(results, indent=2), encoding="utf8")
    print(sum(sum(v["passed"].values()) for v in results.values()), "checks passed")
    failures = {k: v["errors"] for k, v in results.items() if v["errors"]}
    if failures:
        for name, errs in failures.items():
            print(name, len(errs), errs[:4])
        raise SystemExit(1)
