"""Optional, explicitly attributed Revit API overlays. Never used by the decoder."""

import json
import math
from revit_records.reports.webgl import dump

STEEL = {
    -2009030: "StructuralConnectionHandler",
    -2009038: "SteelPlate",
    -2009041: "SteelBolts",
}
PARAMETERS = {
    -1155138: "Width",
    -1155137: "Length",
    -1155003: "Thickness",
    -1155060: "Number",
    -1155052: "Number on side 2",
    -1155051: "Number on side 1",
    -1155008: "Diameter",
    -1155006: "Grade",
    -1155005: "Standard",
    -1153004: "Input Elements",
}


def geometry(row):
    vertices, faces = [], []
    for mesh in row.get("geometry", []):
        if not mesh.get("indices"):
            continue
        points = mesh["vertices_mm"]
        if not all(
            len(p) == 3 and all(math.isfinite(x) and abs(x) < 1e10 for x in p)
            for p in points
        ):
            raise ValueError("Invalid reference vertices")
        for face in mesh["indices"]:
            if len(face) != 3 or not all(
                type(j) == int and 0 <= j < len(points) for j in face
            ):
                raise ValueError("Invalid triangle")
            faces.append([len(vertices) + j for j in face])
        vertices.extend(points)
    return [vertices, faces]


def fields(row):
    result = []
    for p in row["parameters"]:
        key = p["id"]
        if key not in PARAMETERS or p["value"] is None:
            continue
        value = p["value"]
        param = dict(id=key, name=PARAMETERS[key], value=value)
        if key in (-1155138, -1155137, -1155003):
            param["value_mm"] = round(value * 304.8, 4)
        result.append(param)
    return result


def overlay(scene, lines):
    rows = {r["id"]: r for r in scene["candidates"] if r["kind"] in STEEL.values()}
    added = []
    decoded = False
    for line in lines:
        if not line.strip():
            continue
        rec = json.loads(line)
        item = rows.get(rec.get("id"))
        if not item or not item.get("unique_id") or item["unique_id"] != rec.get("uid"):
            continue
        if (
            item.get("category_id") != rec.get("category_id")
            or STEEL.get(rec["category_id"]) != item["kind"]
        ):
            continue
        key = str(item["id"])
        if key in scene["meshes"]:
            if item.get("geometry_source", "").startswith("RVT") and rec.get(
                "geometry"
            ):
                decoded = True
            continue
        mesh = geometry(rec)
        if mesh[1]:
            scene["meshes"][key] = mesh
            item.update(
                geometry_source="C# reference · Fine view",
                reference_parameters=fields(rec),
            )
            added.append(item["id"])
    if not added and not decoded:
        raise ValueError("No matching steel meshes")
    scene["counts"]["drawn_objects"] = len(scene["meshes"])
    return added


def attach(page, reference):
    html = page.read_text(encoding="utf8")

    def read(key):
        return html.split(f'id="{key}">', 1)[1].split("</script>", 1)[0]

    raw, meta = read("scene"), read("info")
    scene, info = json.loads(raw), json.loads(meta)
    with reference.open(encoding="utf-8-sig") as file:
        added = overlay(scene, file)
        if not added:
            return
        info["reference"] = added
    page.write_text(
        html.replace(raw, dump(scene), 1).replace(meta, dump(info), 1), encoding="utf8"
    )
