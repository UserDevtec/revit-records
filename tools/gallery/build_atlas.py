"""Compose a self-contained gallery from allowlisted synthetic reader reports."""

import csv
import json
import sys
from pathlib import Path
from collections import defaultdict
from revit_records.reports import TEMPLATE_DIR
from revit_records.reports.webgl import dump

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / "examples/atlas"
FIELDS = (
    """category_id category kind mark name height_mm width_mm length_mm thickness_mm
area_m2 geometry_source origin_mm risers riser_height_mm treads tread_depth_mm slope
diameter_mm builtin_parameters steel_parameters routing_rules hole_diameter_mm
washer_thickness_mm washer_diameter_mm nut_height_mm head_height_mm scale placement_mm
masking load_name bar_spacing_mm reinforcement_volume_m3 display_color cut_length_mm
type_name family number outside_diameter_mm""".split()
)


def read(path, key="scene"):
    page = path.read_text(encoding="utf8")
    return json.loads(page.split(f'id="{key}">', 1)[1].split("</script>", 1)[0])


def render(template, scene, info):
    assets = Path(__file__).parent
    template = template.replace(
        'counts.size+" categories"',
        'counts.size+(counts.size===1?" category":" categories")',
    )
    template = template.replace(
        "</style>", (assets / "atlas.css").read_text(encoding="utf8") + "</style>", 1
    )
    template = template.replace(
        "function setupAtlas(){",
        "function setupAtlas(){if(info.catalog)return setupCatalog();",
        1,
    )
    template = template.replace(
        "</script></html>",
        (assets / "atlas.js").read_text(encoding="utf8") + "\n</script></html>",
    )
    return template.replace("__INFO__", info, 1).replace("__SCENE__", scene, 1)


def build(folder, showcase, outline):
    objects = []
    meshes = {}
    cards = []
    index = {}

    def add(source, path, records=False, checks=None):
        data = read(path)
        mapped = {}
        result = []
        for row in data["candidates"]:
            original = row["id"]
            geo = data["meshes"].get(str(original))
            if not geo and not records:
                continue
            i = len(objects) + 1
            r = {k: row[k] for k in FIELDS if k in row}
            r.update(
                id=i,
                source_element_id=row.get("source_element_id", original),
                source_model=source,
            )
            if checks and original in checks:
                r["comparison"] = checks[original]
            if not r.get("category"):
                r["category"] = r["kind"]
            objects.append(r)
            index[i] = r
            mapped[original] = i
            if geo:
                meshes[str(i)] = geo
            result.append((row, r))
        for row, r in result:
            for k in ("parent", "host"):
                if row.get(k) in mapped:
                    r[k] = mapped[row[k]]
            for k in (
                "children",
                "cut_floor_ids",
                "opening_ids",
                "shaft_ids",
                "input_ids",
                "member_ids",
            ):
                if row.get(k):
                    r[k] = [mapped[v] for v in row[k] if v in mapped]
        return [r for _, r in result], mapped

    def card(section, title, rows, note="", tilt=0.57, preview=None):
        ids = [r["id"] for r in rows]
        if not ids:
            raise ValueError(title)
        lines = [str(i) in meshes for i in ids]
        if any(lines) != all(lines):
            raise ValueError("Mixed data and geometry")
        cards.append(
            dict(
                section=section,
                title=title,
                ids=ids,
                note=note,
                tilt=tilt,
                preview=preview or ids,
                records=not any(lines),
            )
        )

    def checks(path):
        with (path / "coverage.csv").open(encoding="utf-8-sig") as file:
            return {int(r["id"]): r["status"] for r in csv.DictReader(file)}

    if read(folder / "webgl.html", "info")["name"] != "Atlas.rvt":
        raise ValueError("Expected Atlas.rvt")
    atlas, _ = add("Atlas.rvt", folder / "webgl.html", checks=checks(folder))
    assert len(atlas) == 395 and sum(r["kind"] == "DirectShape" for r in atlas) == 182

    def where(kinds):
        return [r for r in atlas if r["kind"] in kinds.split()]

    def mark(r):
        return r.get("mark") or ""

    def frame(r):
        return r["kind"] == "FamilyInstance" and r["origin_mm"][0] >= 45000

    walls = [r for r in where("Wall") if mark(r).startswith("W")]
    floors = where("Floor")
    hosted = [r for r in where("FamilyInstance") if 5900 <= r["origin_mm"][1] <= 6200]
    stairs = where("StairsRun StairsSupport Railing")
    card(
        "Architecture",
        "Walls + floors",
        walls + hosted + floors,
        "18 wall studies and 20 floors at their original coordinates.",
        0.86,
    )
    card(
        "Architecture",
        "Full model",
        atlas,
        "Original 395-object atlas including both category test grids.",
        1.05,
    )
    card(
        "Architecture",
        "Native set",
        [r for r in atlas if not frame(r) and r["kind"] != "DirectShape"],
    )
    card("Architecture", "Walls", walls + hosted, tilt=0.75)
    card("Architecture", "Floors", floors, tilt=1.04)
    card("Architecture", "Stairs", stairs)
    card(
        "Architecture",
        "Profiles",
        [r for r in walls if int(mark(r)[1:3]) in [7, 8, 9, 10, 13, 14, 15, 16]],
    )
    card(
        "Architecture",
        "Openings",
        walls[:4] + [r for r in walls if mark(r).startswith("W11")] + hosted,
    )
    card(
        "Architecture",
        "Shaft",
        where("ShaftOpening") + [r for r in floors if mark(r)[:3] in ("F19", "F20")],
        "The shaft cuts the upper floor. The outline shows the boundary.",
    )
    for name, kinds in [
        ("Roof", "FootPrintRoof"),
        ("Slotted ceiling", "Ceiling"),
        ("Rooms and spaces", "Room Space"),
        ("Doors and windows", ""),
    ]:
        card("Architecture", name, where(kinds) if kinds else hosted)
    for r in sorted(walls + floors, key=lambda x: mark(x)):
        is_wall = r["kind"] == "Wall"
        title = mark(r).replace(" - ", " · ")
        note = (
            "Reverse arc · C# extent differs by 6.36 mm."
            if mark(r).startswith("W12")
            else ""
        )
        card(
            "Wall studies" if is_wall else "Floor studies",
            title,
            [r] + (hosted if mark(r).startswith("W11") else []),
            note,
            0.36 if is_wall else 1.03,
        )
    card(
        "Engineering",
        "Analysis",
        where("AnalyticalMember AnalyticalPanel AnalyticalOpening"),
        "Analytical members and panel boundaries.",
    )
    card(
        "Engineering",
        "Services",
        where(
            "Pipe FlexPipe PipeInsulation Duct FlexDuct DuctInsulation DuctLining CableTray Conduit"
        ),
    )
    for name, kinds in [
        ("Ducts and lining", "Duct DuctLining DuctInsulation FlexDuct"),
        ("Pipes and insulation", "Pipe FlexPipe PipeInsulation"),
        ("Cable trays", "CableTray"),
        ("Conduits", "Conduit"),
        ("Grids and model lines", "Grid ModelLine"),
    ]:
        card("Engineering", name, where(kinds))
    card(
        "Engineering",
        "Equipment",
        [
            r
            for r in where("FamilyInstance")
            if r["origin_mm"][1] == 26800 and not frame(r)
        ],
    )

    if read(showcase / "webgl.html", "info")["name"] != "Showcase.rvt":
        raise ValueError("Expected Showcase.rvt")
    families, _ = add("Showcase.rvt", showcase / "webgl.html", checks=checks(showcase))
    paired = defaultdict(list)
    for r in families:
        assert r["kind"] == "FamilyInstance" and r["comparison"] == "matched"
        paired[mark(r).removesuffix(" rotated")].append(r)
    assert len(paired) == 64 and len({r["category_id"] for r in families}) == 60
    for title, pair in paired.items():
        assert len(pair) == 2 and pair[0]["category_id"] == pair[1]["category_id"]
        card(
            "Components",
            title,
            pair,
            pair[0]["category"]
            + " · Generated family, straight and rotated 29.8°. Both placements match C# extents and surface area.",
            preview=[pair[0]["id"]],
        )
    card(
        "Components",
        "All components",
        families,
        "Category-specific geometry studies. Family placement does not establish system behaviour.",
        1.12,
    )
    synthetic = ROOT / "examples"
    for label, file, section in [
        ("Steel", "Steel", "Steel"),
        ("Systems", "Systems", "Engineering"),
    ]:
        path = synthetic / "systems" / (file + ".html")
        subset, remap = add(label + " study", path, True)
        for title, group in read(path, "info")["study"].items():
            card(
                "Data" if group.get("records") else section,
                title,
                [index[remap[i]] for i in group["ids"]],
                group["note"],
                group.get("tilt", 0.62),
            )
    for title, name in [
        ("Four-storey house", "house"),
        ("Nested families", "Nested"),
        ("Rotated families", "Rotated"),
        ("Reference bay", "Bay"),
        ("Equipment rack", "Rack"),
    ]:
        path = (
            ROOT / "site/house.html"
            if name == "house"
            else synthetic / "webgl" / (name + ".html")
        )
        subset, _ = add(name, path)
        card("Architecture" if name == "house" else "Engineering", title, subset)
    if read(outline / "webgl.html", "info")["name"] != "Outline.rfa":
        raise ValueError("Expected Outline.rfa")
    cad, _ = add("Outline.rfa", outline / "webgl.html")
    card(
        "Engineering",
        "Imported CAD",
        cad,
        "Polyline and model lines in the generated family.",
        1.18,
    )

    frames = [r for r in atlas if frame(r)]
    shapes = where("DirectShape")
    card(
        "Tests",
        "Families",
        frames,
        "One generic frame in 61 categories, each placed twice.",
        1.12,
    )
    card(
        "Tests",
        "DirectShape",
        shapes,
        "Prism and L-profile placement tests across 91 categories.",
        1.12,
    )
    for category in sorted(set(r["category"] for r in shapes + frames)):
        group = [r for r in shapes + frames if r["category"] == category]
        for kind, batch in [
            ("Frame", [r for r in group if frame(r)]),
            ("DirectShape", [r for r in group if not frame(r)]),
        ]:
            if batch:
                card(
                    "Tests",
                    category + " · " + kind,
                    batch,
                    "Classification and placement only. The test shape is synthetic.",
                )
    assert {i for card_ in cards for i in card_["ids"]} == set(index)
    data = dict(
        candidates=objects, meshes=meshes, counts=dict(drawn_objects=len(meshes))
    )
    info = dict(
        name="Category atlas · Revit 2026",
        inventory=[],
        categories={},
        atlas=True,
        catalog=cards,
    )
    template = (TEMPLATE_DIR / "webgl.html").read_text(encoding="utf8")
    (DEST / "Atlas.html").write_text(
        render(template, dump(data), dump(info)), encoding="utf8"
    )
    print(
        len(cards),
        "views",
        len(meshes),
        "drawn",
        len(objects) - len(meshes),
        "data records",
        len(set(r.get("category_id") for r in objects) - {None}),
        "categories",
        len(paired),
        "paired designs",
    )


if __name__ == "__main__":
    build(*map(Path, sys.argv[1:]))
