"""Create small, field-limited demos from the synthetic systems and steel probes."""

import json, sys
from pathlib import Path
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump

DEST = Path("examples/systems")


def scene(path):
    html = (path / "webgl.html").read_text(encoding="utf8")
    return json.loads(html.split('id="scene">')[1].split("</script>")[0])


def write(name, title, rows, meshes, groups, reference=None):
    keys = """id kind name category category_id area_m2 length_mm height_mm host type_id
 bar_spacing_mm primary_length_mm reinforcement_volume_m3 run_id member_ids
 geometry_source display_color cut_length_mm builtin_parameters steel_parameters routing_rules source_element_id hole_diameter_mm washer_thickness_mm washer_diameter_mm nut_height_mm head_height_mm scale placement_mm masking
 vertex_count scheme_id number load_name outside_diameter_mm""".split()
    clean = [{k: r[k] for k in keys if k in r} for r in rows]
    data = dict(candidates=clean, meshes=meshes, counts=dict(drawn_objects=len(meshes)))
    meta = dict(
        name=title, study=groups, reference=reference, inventory=[], categories={}
    )
    page = (TEMPLATE_DIR / "webgl.html").read_text(encoding="utf8")
    (DEST / (name + ".html")).write_text(
        page.replace("__INFO__", dump(meta)).replace("__SCENE__", dump(data)),
        encoding="utf8",
    )


def steel(six, four, twelve):
    rows, meshes, groups = [], {}, {}
    for case, (folder, title) in enumerate(
        [(six, "Six bolts"), (four, "Four bolts"), (twelve, "Twelve bolts")]
    ):
        model = scene(folder / "loose")
        ids = []
        for r in model["candidates"]:
            if r["kind"] not in ("SteelPlate", "SteelBolts"):
                continue
            # IDs can repeat across documents. Namespace the third example.
            original = r["id"]
            i = original + (100000 if case == 2 else 0)
            assert str(i) not in meshes
            fields = {
                p["name"]: p.get("value_mm", p["value"])
                for p in r["builtin_parameters"]
            }
            if r["kind"] == "SteelPlate":
                label = f'Plate · {fields["Thickness"]:g} mm'
                color = "#396e85" if not ids else "#61b6ac"
            else:
                label = f'{fields["Number"]} bolts · {fields["Standard"]}'
                color = "#f5a441"
            rows.append(
                dict(
                    r, id=i, source_element_id=original, name=label, display_color=color
                )
            )
            meshes[str(i)] = model["meshes"][str(original)]
            ids.append(i)
        assert len(ids) == 3
        groups[title] = dict(
            ids=ids,
            note=f'RVT only · {fields["Number on side 1"]} × {fields["Number on side 2"]} bolts at {fields["Intermediate distance on side 1"]:g} × {fields["Intermediate distance on side 2"]:g} mm. Select a part for dimensions.',
        )
    a = groups["Six bolts"]["ids"]
    model = scene(six / "final")
    beams = []
    for r in model["candidates"]:
        if r["category_id"] not in (-2001320, -2009030):
            continue
        i = r["id"]
        assert str(i) not in meshes
        meshes[str(i)] = model["meshes"][str(i)]
        if r["category_id"] == -2001320:
            beams.append(i)
            rows.append(dict(r, name=r["type_name"], display_color="#68869e"))
        else:
            assert r["steel_parameters"]
            rows.append(dict(r, display_color="#dc8937"))
            joint = i
    assert len(beams) == 2
    groups["Assembly"] = dict(
        ids=beams + [joint],
        note="Joint.rvt · The connection contains both plates and the bolt group. Select the connection for component parameters.",
        az=-0.64,
    )
    groups["Plate holes"] = dict(
        ids=a[:2],
        note="Steel.rvt · Through holes from the embedded plate records.",
        tilt=1.22,
    )
    groups["Fasteners"] = dict(
        ids=a[2:],
        note="Steel.rvt · Hex heads, shanks, washers and nuts. Orbit to see the underside.",
        tilt=0.34,
    )
    write("Steel", "Steel joints · Revit 2026", rows, meshes, groups)


def systems(folder, additional):
    model = scene(folder / "final")
    groups = {}
    rows = {}
    meshes = {}

    def group(title, kinds, note, records=False, tilt=0.75):
        ids = []
        for r in model["candidates"]:
            i = r["id"]
            if r["kind"] not in kinds.split():
                continue
            if records == (str(i) in model["meshes"]):
                continue
            if r["kind"] == "Zone" and not r.get("level", 0) > 0:
                continue
            ids.append(i)
            rows[i] = r
            if not records:
                meshes[str(i)] = model["meshes"][str(i)]
        assert ids, title
        groups[title] = dict(ids=ids, note=note, records=records, tilt=tilt)

    group(
        "Area + MEP",
        "Area AreaBoundary Wire FilledRegion Conduit",
        "Closed area boundary, two detail regions, wire control points and conduit routes. The area is calculated from the saved model.",
        tilt=1.18,
    )
    group(
        "Reinforcement",
        "AreaReinforcement PathReinforcement FabricArea FabricSheet",
        "Revit returns boundary curves for these systems. Select a row to isolate a boundary and inspect its data.",
    )
    group(
        "Areas",
        "Area AreaBoundary",
        "The reader derives 16.32 m² from a single closed 5.1 × 3.2 m boundary.",
        tilt=1.4,
    )
    group(
        "Wires",
        "Wire Conduit",
        "Wire control polygon and two conduit types. Only the continuous conduit has an associated run.",
    )
    group(
        "Electrical",
        "ElectricalSystem ElectricalAnalyticalNode ElectricalAnalyticalLoadSet ConduitRun",
        "These are data records. Select an entry to inspect the saved properties.",
        True,
    )
    group(
        "HVAC",
        "Zone ZoneEquipment AirSystem WaterLoop MechanicalEquipmentSetType",
        "System definitions and names read from the RVT. These entries have no separate solid.",
        True,
    )
    model = scene(additional / "final")
    for r in model["candidates"]:
        if r["kind"].startswith("PointCloud"):
            r["name"] = (
                "Linked cloud" if r["kind"] == "PointCloudInstance" else "Cloud type"
            )
            r["placement_mm"] = ", ".join(map(str, r.get("origin_mm", [])))
        if r["kind"] in ("PointCloudInstance", "PointCloudType", "RoutingPreferences"):
            assert r["id"] not in rows
    group(
        "Routing",
        "RoutingPreferences",
        "Select a pipe or duct type for ordered part IDs from its routing preferences.",
        True,
    )
    group(
        "Point cloud",
        "PointCloudInstance PointCloudType",
        "External cloud placement and scale from the RVT. The linked scan is not included.",
        True,
    )
    write(
        "Systems", "Systems & reinforcement · Revit 2026", rows.values(), meshes, groups
    )


if __name__ == "__main__":
    six, four, project, twelve, additional = map(Path, sys.argv[1:])
    steel(six, four, twelve)
    systems(project, additional)
