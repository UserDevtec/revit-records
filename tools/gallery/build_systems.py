"""Create small, field-limited demos from the synthetic systems and steel probes."""

import json, sys
from pathlib import Path
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump
from revit_records.reports.steel import geometry, fields

DEST = Path("examples/systems")


def scene(path):
    html = (path / "webgl.html").read_text(encoding="utf8")
    return json.loads(html.split('id="scene">')[1].split("</script>")[0])


def write(name, title, rows, meshes, groups, reference=None):
    keys = """id kind name category category_id area_m2 length_mm height_mm host type_id
 bar_spacing_mm primary_length_mm reinforcement_volume_m3 run_id member_ids
 geometry_source display_color cut_length_mm reference_parameters masking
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


def steel(six, four):
    rows = []
    meshes = {}
    refs = []
    cases = []
    for folder, count in [(six, 6), (four, 4)]:
        parts = []
        for r in map(
            json.loads,
            (folder / "Fine.jsonl").read_text(encoding="utf-8-sig").splitlines(),
        ):
            if r.get("api_class") != "SteelProxyElement" or r.get("category") not in (
                "Plates",
                "Bolts",
            ):
                continue
            params = fields(r)
            i = r["id"]
            if i in refs:
                raise ValueError("ID collision between samples")
            refs.append(i)
            parts.append(i)
            plate = r["category"] == "Plates"
            if plate:
                t = next(p["value_mm"] for p in params if p["name"] == "Thickness")
                title = f"Plate · {t:g} mm"
            else:
                assert (
                    next(p["value"] for p in params if p["name"] == "Number") == count
                )
                title = f"{count} bolts · ASTM A325"
            rows.append(
                dict(
                    id=i,
                    category=r["category"],
                    category_id=r["category_id"],
                    kind=r["api_class"],
                    name=title,
                    display_color=(
                        ("#396e85" if len(parts) == 1 else "#61b6ac")
                        if plate
                        else "#f5a441"
                    ),
                    reference_parameters=params,
                    geometry_source="C# reference · Fine view",
                )
            )
            meshes[str(i)] = geometry(r)
        assert len(parts) == 3 and rows[-1]["category"] == "Bolts"
        cases.append(parts)
    model = scene(six / "final")
    beams = []
    for r in model["candidates"]:
        if r["category_id"] == -2001320:
            beams.append(r["id"])
            rows.append(dict(r, name=r["type_name"], display_color="#68869e"))
            meshes[str(r["id"])] = model["meshes"][str(r["id"])]
    assert len(beams) == 2
    a, b = cases
    groups = {
        "Six bolts": dict(
            ids=a,
            note="C# Fine view · Two plates, 16 and 12 mm thick. Select a plate or bolt group to inspect the reference parameters.",
        ),
        "Four bolts": dict(
            ids=b,
            note="C# Fine view · Two plates, 12 and 10 mm thick. Both plates are pierced by the bolt pattern.",
        ),
        "Assembly": dict(
            ids=a + beams,
            note="Two W profiles from the RVT, with six bolts and two plates from the C# reference.",
            az=-0.64,
        ),
        "RVT only": dict(
            ids=beams,
            note="The reader reconstructs both W profiles. The connection record links the two inputs. The steel detail mesh still requires the reference.",
            az=-0.64,
        ),
        "Plate holes": dict(
            ids=a[:2],
            note="C# Fine view · Hole contours with the fasteners hidden.",
            tilt=1.22,
        ),
        "Fasteners": dict(
            ids=a[2:],
            note="C# Fine view · Six fasteners on a 160 × 180 mm grid.",
            tilt=0.34,
        ),
    }
    write("Steel", "Steel joints · Revit 2026", rows, meshes, groups, refs)


def systems(folder):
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
    write(
        "Systems", "Systems & reinforcement · Revit 2026", rows.values(), meshes, groups
    )


if __name__ == "__main__":
    six, four, project = map(Path, sys.argv[1:])
    steel(six, four)
    systems(project)
