"""An original teaching fixture. Generated locally with no RFA or project data."""

import json
import math
from runpy import run_path


def build_plate(template):
    types = ("Four holes", "Wide · five holes", "Solid blank")
    params, planes, dimensions = [], [], []

    def parameter(key, name, amounts, toggle=False):
        values = []
        for title, x in zip(types, amounts):
            v = dict(type=title, value=x if toggle else x / 304.8)
            if toggle:
                v["boolean"] = bool(x)
            else:
                v["value_mm"] = x
            values.append(v)
        p = dict(id=key, name=name, values=values, links=[], dimension_ids=[],
                 storage="Integer" if toggle else "Double")
        params.append(p)
        return p

    def dimension(p, refs, kind):
        key = 100 + len(dimensions)
        dimensions.append(dict(id=key, label_id=p["id"], kind=kind, references=refs,
                               value_mm=p["values"][0]["value_mm"]))
        p["dimension_ids"].append(key)

    def span(axis, p):
        d = p["values"][0]["value_mm"] / 2
        for sign in (-1, 1):
            a, b = [-300, -300, 0], [300, 300, 0]
            a[axis] = b[axis] = sign * d
            key = 50 + len(planes)
            planes.append(dict(id=key, name=p["name"], start=a, end=b))
        dimension(p, [key - 1, key], "Linear")

    span(0, parameter(1, "Width", [360, 460, 300]))
    span(1, parameter(2, "Height", [220, 260, 200]))
    span(0, parameter(3, "Horizontal spacing", [260, 350, 200]))
    span(1, parameter(4, "Vertical spacing", [130, 160, 120]))
    thickness = parameter(5, "Thickness", [24, 32, 16])
    thickness["links"].append(dict(owner=11, id=-1001801, target_name="Extrusion end"))
    holes = parameter(6, "Corner holes", [1, 1, 0], True)
    centre = parameter(7, "Centre hole", [0, 1, 0], True)
    diameter = parameter(8, "Hole diameter", [42, 48, 36])
    bore = parameter(9, "Centre diameter", [94, 110, 82])

    outer = [[-180, -110], [180, -110], [180, 110], [-180, 110]]
    sections = {11: dict(curves=[], loops=[[dict(at=p) for p in outer]])}
    mesh = [outer]
    for i, (x, y) in enumerate([(-130, -65), (130, -65), (130, 65), (-130, 65), (0, 0)]):
        form, curve = 12 + i, 30 + i
        r = 21 if i < 4 else 47
        toggle = holes if i < 4 else centre
        toggle["links"].append(dict(owner=form, id=-1155218, target_name="Cuts Geometry"))
        dimension(diameter if i < 4 else bore, [curve], "Radial")
        arcs = [dict(at=[x + sign * r, y], radius=r, center=[x, y], sweep=math.pi)
                for sign in (-1, 1)]
        sections[form] = dict(curves=[curve], loops=[arcs])
        if i < 4:
            mesh.append([[round(x + r * math.cos(j * math.pi / 12), 6),
                          round(y + r * math.sin(j * math.pi / 12), 6)] for j in range(24)])

    family = dict(planes=planes, lines=[], dimensions=dimensions, parameters=params,
                  sections=sections, combinations={10: dict(solid=11, cutters=list(range(12, 17)))})
    extrude = run_path("revit_records/geometry/mesh.py")["extrude"]
    points, faces = [], []
    for face in extrude(mesh, 0, 24):
        faces.append(list(range(len(points), len(points) + len(face))))
        points.extend(face)
    row = dict(id=10, kind="GeomCombination", name="Mounting plate", category="Generic Models",
               category_id=-2000151, parameter_keys=[], display_color="#5489ae")
    scene = dict(counts=dict(drawn_objects=1), candidates=[row], meshes={10: [points, faces]})
    info = dict(name="Mounting plate · synthetic example", categories={"-2000151": "Generic Models"},
                inventory=[[10, -2000151, "bc07", "Mounting plate"]], family=family)
    return template.replace("__SCENE__", json.dumps(scene), 1).replace("__INFO__", json.dumps(info), 1)
