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
    assert totals["matched"] == 3 and not totals.get("missing")
    loose = compare(path / "loose", path / "Fine.jsonl")
    assert loose["matched"] == 5 and not loose.get("missing")
    components, part_meshes = report(path / "loose")
    ref = rows(path / "JointFine.jsonl")
    parts = rows(path / "Fine.jsonl")
    items, meshes = report(path / "final")
    (joint,) = [
        r for r in ref.values() if r["api_class"] == "StructuralConnectionHandler"
    ]
    i = joint["id"]
    assert i in meshes and items[i]["name"] == joint["name"]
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
    values = []
    for part in plates + [bolts]:
        rid = part["id"]
        row = components[rid]
        assert row["geometry_source"].startswith("RVT")
        fields = row["builtin_parameters"]
        assert len(fields) == (13 if part is bolts else 5)
        reference = {p["id"]: p["value"] for p in part["parameters"]}
        for field in fields:
            value = field["value"]
            target = reference[field["id"]]
            assert value == target or (
                isinstance(value, (int, float)) and abs(value - target) < 1e-7
            ), (field, target)
            values.append((field["id"], value))
        # Verify every C# ring and corner against native vertices. Strips
        # on planar plate caps introduce additional vertices.
        pts = part_meshes[rid][0]

        max_error = max(
            min(math.dist(v, w) for w in pts)
            for v in set(map(tuple, geometry(part)[0]))
        )
        print(
            part["category"], rid, "maximum reference vertex distance (mm)", max_error
        )
        assert max_error < (0.0001 if part is bolts else 0.002)
    assert Counter(values) == Counter(
        (p["id"], p["value"]) for p in items[i]["steel_parameters"]
    )
    print("RVT steel fields", len(values), "and C# vertex positions verified")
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


def additional(path):
    ref = rows(path / "Additional.jsonl")
    data = json.loads((path / "AdditionalData.json").read_text())
    items, _ = report(path / "final")
    for cloud in data["clouds"]:
        item = items[cloud["id"]]
        typ = items[cloud["type"]]
        assert item["type_id"] == typ["id"]
        assert item["name"] == typ["name"] == ref[item["id"]]["name"]
        assert math.dist(item["origin_mm"], cloud["origin"]) < 0.001
        assert abs(typ["scale"] - cloud["scale"]) < 1e-8
        assert typ["scale"] == param(ref[typ["id"]], "Scale")
    found = []
    names = {
        "Cap": "Caps",
        "Elbow": "Elbows",
        "Cross": "Crosses",
        "Junction": "Junctions",
        "Union": "Unions",
        "Transition": "Transitions",
        "Pipe Segment": "Segments",
    }
    for i, r in items.items():
        if "routing_rules" not in r:
            continue
        assert r["name"] == ref[i]["name"]
        for rule in r["routing_rules"]:
            label = rule["name"]
            group = names.get(
                label,
                label.replace("Multi-shape Transition ", "Transitions").replace(
                    " to ", "To"
                ),
            )
            for k, part in enumerate(rule["value"].split(", ")):
                found.append((i, group, k, int(part)))
    expected = [(r["owner"], r["group"], r["index"], r["part"]) for r in data["rules"]]
    assert found and Counter(found) == Counter(expected), (
        set(found) - set(expected),
        set(expected) - set(found),
    )
    print("Routing rules", len(found), "cloud placements", len(data["clouds"]))
    return ref


def installed_samples(folder):
    """Check selected API records from local copies, keeping all sample content local."""
    from revit_records.geometry.measure import area

    refs = {}
    links = 0
    for name in ("switch", "fill"):
        model = folder / (name + "-native")
        items = {
            r["id"]: r
            for r in json.loads((model / "model.json").read_text(encoding="utf8"))[
                "candidates"
            ]
        }
        if name == "fill":
            # Stream OBJ to avoid loading all Snowdon meshes in the test.
            shapes = {}
            n = 0
            active = None
            with (model / "geometry.obj").open() as obj:
                for line in obj:
                    if line.startswith("o "):
                        active = (
                            int(line.split("_")[-1])
                            if line.startswith("o FilledRegion_")
                            else None
                        )
                        if active:
                            shapes[active] = [[], 0]
                        offset = n + 1
                    if line.startswith("v "):
                        n += 1
                        if active:
                            shapes[active][0].append(list(map(float, line.split()[1:])))
                    if active and line.startswith("f "):
                        points = shapes[active][0]
                        shapes[active][1] += area(
                            [points[int(j) - offset] for j in line.split()[1:]]
                        )
        with (folder / (name + "2.jsonl")).open(encoding="utf-8-sig") as file:
            records = list(map(json.loads, file))
        assert len(records) == (52 if name == "switch" else 3)
        for record in records:
            r = record["data"]
            i = r["id"]
            item = items[i]
            assert item["category_id"] == r["category_id"]
            if name == "switch":
                assert item.get("switch_id") == param(r, "Switch ID"), (
                    i,
                    item.get("switch_id"),
                    param(r, "Switch ID"),
                )
                assert item["name"] == r["name"]
                assert sorted(item["member_ids"]) == sorted(record["members"])
                assert item["equipment_id"] == record["equipment"]
                links += len(record["members"])
            else:
                assert item["type_id"] == r["type_id"]
                points, faces = geometry(r)
                assert (
                    max(
                        abs(u - v) for u, v in zip(limits(points), limits(shapes[i][0]))
                    )
                    < 0.001
                )
                assert (
                    abs(
                        sum(area([points[j] for j in face]) for face in faces)
                        - shapes[i][1]
                    )
                    < 0.001
                )
            refs[name, i] = r
    print(
        "Verified 52 switch systems with",
        links,
        "member links and three annotation regions",
    )
    return refs


def systems(path, extra=None):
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
                for r in list(ref.values())
                + list(family.values())
                + list((extra or {}).values())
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
    a, b, c, d, e = map(Path, sys.argv[1:6])
    extra = additional(e)
    if len(sys.argv) > 6:
        extra.update(installed_samples(Path(sys.argv[6])))
    systems(c, extra)
    steel(d, 12)
    steel(a, 6)
    steel(b, 4)
