"""Independent checks for generated systems and steel models. Use normal Python, not -O."""

import json, re, sys, math
from pathlib import Path
from collections import Counter
from tools.validation.project_coverage import coverage
from revit_records.reports.steel import geometry
from revit_records.geometry.measure import limits


def rows(path):
    with path.open(encoding="utf-8-sig") as file:
        return {r["id"]: r for r in map(json.loads, file)}


def report(path):
    html = (path / "webgl.html").read_text(encoding="utf8")
    data = json.loads(html.split('id="scene">')[1].split("</script>")[0])
    return {r["id"]: r for r in data["candidates"]}, {
        int(i): m for i, m in data["meshes"].items()
    }


def compare(path, reference):
    coverage(path, reference)
    totals = json.loads((path / "coverage.json").read_text())["totals"]
    assert totals["reference_records"] == totals["category_matched"]
    assert totals["reference_custom_values"] == totals["custom_values_matched"]
    assert not totals.get("different")
    return totals


def param(r, name):
    return next(
        p["value"]
        for p in r["parameters"]
        if p["name"] == name and p["value"] is not None
    )


def triangles(groups):
    return Counter(
        tuple(sorted(tuple(round(x, 3) for x in pts[j]) for j in face))
        for pts, faces in groups
        for face in faces
    )


def steel(path, count):
    totals = compare(path / "final", path / "JointFine.jsonl")
    assert totals["matched"] == 2 and totals["missing"] == 1
    ref = rows(path / "JointFine.jsonl")
    parts = rows(path / "Fine.jsonl")
    items, meshes = report(path / "final")
    (joint,) = [
        r for r in ref.values() if r["api_class"] == "StructuralConnectionHandler"
    ]
    i = joint["id"]
    assert i not in meshes and items[i]["name"] == joint["name"]
    assert items[i]["type_id"] == joint["type_id"] and items[i].get(
        "mark"
    ) == param_or_none(joint, "Mark")
    ids = items[i]["input_ids"]
    assert len(ids) == 2 and ", ".join(items[k]["type_name"] for k in ids) == param(
        joint, "Input Elements"
    )
    for k in ids:
        assert (
            abs(items[k]["cut_length_mm"] - 304.8 * param(ref[k], "Cut Length")) < 0.001
        )
    (bolts,) = [r for r in parts.values() if r.get("category_id") == -2009041]
    plates = [r for r in parts.values() if r.get("category_id") == -2009038]
    assert len(plates) == 2 and param(bolts, "Number") == count
    assert param(bolts, "Number on side 1") * param(bolts, "Number on side 2") == count
    for plate in plates:
        ext = limits(geometry(plate)[0])
        for j, field in enumerate(["Length", "Width", "Thickness"]):
            assert (
                abs(ext[2 * j + 1] - ext[2 * j] - 304.8 * param(plate, field)) < 0.001
            )
    a, b = triangles([geometry(joint)]), triangles(
        [geometry(x) for x in plates + [bolts]]
    )
    print(
        count,
        "bolts. Fine triangles before / after nesting",
        sum(b.values()),
        sum(a.values()),
        "identical",
        a == b,
    )
    assert a == b


def param_or_none(r, name):
    return next((p["value"] for p in r["parameters"] if p["name"] == name), None)


def edges(paths):
    return sorted(sorted(tuple(round(x, 3) for x in p) for p in pair) for pair in paths)


def systems(path):
    totals = compare(path / "final", path / "Systems.jsonl")
    assert totals["matched"] == 10 and not totals.get("missing")
    ref = rows(path / "Systems.jsonl")
    items, meshes = report(path / "final")
    project = json.loads((path / "final/project_info.json").read_text(encoding="utf8"))
    assert project["information"]["Project Number"] == param(
        next(r for r in ref.values() if r["api_class"] == "ProjectInfo"),
        "Project Number",
    )
    for kind, name in [("sheets", "Unnamed"), ("materials", "Probe blue")]:
        r = next(r for r in project[kind] if r["name"] == name)
        assert ref[r["id"]]["name"] == name
        if kind == "sheets":
            assert r["number"] == param(ref[r["id"]], "Sheet Number")
    checked = Counter()
    for i, obj in items.items():
        if i not in ref:
            continue
        r = ref[i]
        kind = obj["kind"]
        if kind in [
            "AreaReinforcement",
            "PathReinforcement",
            "FabricSheet",
            "FabricArea",
        ]:
            pts, faces = meshes[i]
            assert edges([[pts[j] for j in face] for face in faces]) == edges(
                g["points_mm"] for g in r["geometry"]
            )
            checked["reinforcement_edges"] += len(faces)
            if "reinforcement_volume_m3" in obj:
                assert math.isclose(
                    obj["reinforcement_volume_m3"],
                    param(r, "Reinforcement Volume") * 0.3048**3,
                )
            if kind == "PathReinforcement":
                assert (
                    abs(obj["bar_spacing_mm"] - param(r, "Bar Spacing") * 304.8) < 0.001
                )
        if kind == "Area":
            assert abs(obj["area_m2"] - param(r, "Area") * 0.3048**2) < 1e-6
            assert obj["number"] == param(r, "Number")
        if kind == "ConduitRun":
            assert abs(obj["length_mm"] - param(r, "Length") * 304.8) < 0.001
        if kind == "ElectricalSystem":
            assert obj["load_name"] == param(r, "Load Name")
        if kind in (
            "RebarShapeType",
            "RebarShape",
            "ZoneEquipment",
            "AirSystem",
            "WaterLoop",
            "ElectricalAnalyticalLoadSet",
            "ElectricalAnalyticalNode",
            "SheetCollection",
            "AnalysisDisplayStyle",
            "MechanicalEquipmentSetType",
        ):
            assert obj["name"] == r["name"]
            checked["names"] += 1
        if kind == "FilledRegion":
            assert obj["masking"] == (r["name"] == "Masking Region")
        if kind == "Wire":
            pts, faces = meshes[i]
            assert edges([[pts[0], pts[-1]]]) == edges(
                [[r["location"]["start"], r["location"]["end"]]]
            )
    assert checked["reinforcement_edges"] == 40
    print(checked)
    family = rows(path / "Outline.jsonl")
    imports, lines = report(path / "rfa2")
    (obj,) = [r for r in family.values() if r.get("api_class") == "ImportInstance"]
    i = obj["id"]
    pts, faces = lines[i]
    poly = obj["geometry"][0]["points_mm"]
    assert imports[i]["type_id"] == obj["type_id"]
    assert edges([[pts[j] for j in f] for f in faces]) == edges(zip(poly, poly[1:]))
    atlas = Path("examples/atlas/categories.md").read_text(encoding="utf8")
    categories = {
        int(k): name
        for name, k in re.findall(r"\| Model \| (.*?) \| (-\d+) \| –", atlas)
    }
    classes = {
        k: sorted(
            {
                r["api_class"]
                for r in list(ref.values()) + list(family.values())
                if r.get("category_id") == k
            }
        )
        for k in categories
    }
    print(
        "Categories with API records",
        sum(bool(v) for v in classes.values()),
        "/",
        len(categories),
    )
    lines = [
        "# Follow-up on the 38 model categories",
        "",
        "The table records observed Revit API classes. Type entries and system records do not imply drawable geometry. Imports were verified in the standalone family.",
        "",
        "| Revit category | ID | API classes in the probes |",
        "| --- | ---: | --- |",
    ]
    for k, name in categories.items():
        lines.append(f"| {name} | {k} | {', '.join(classes[k]) or '–'} |")
    (path / "categories.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    a, b, c = map(Path, sys.argv[1:])
    systems(c)
    steel(a, 6)
    steel(b, 4)
