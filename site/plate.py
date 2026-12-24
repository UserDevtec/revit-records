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
            side = (("left", "right"), ("front", "back"))[axis][int(sign > 0)]
            planes.append(dict(id=key, name=p["name"] + " · " + side,
                               start=a, end=b, cut_vector=[0, 0, 1]))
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

    # The span across the outside rims can be changed through the bolt
    # pitch or the drill diameter. Use the same records as a decoded RFA.
    outside = parameter(10, "Outside span", [302, 398, 236])
    outside.update(formula="Horizontal spacing + Hole diameter", inputs=[3, 8],
                   calculation=[["ref", 3], ["ref", 8], ["+", 2]])
    span(0, outside)
    for key, z, name in [(60, 0, "Mounting face"), (61, 24, "Top face")]:
        planes.append(dict(id=key, name=name, start=[-240, 0, z], end=[240, 0, z],
                           cut_vector=[0, 1, 0]))
    dimension(thickness, [60, 61], "Linear")
    # Both line ends lie on the plate top and the back row of centres.
    line = dict(id=70, name="Bolt centre line", start=[-130, 65, 24], end=[130, 65, 24])
    for plane in (54, 55, 57, 61):
        dimensions.append(dict(id=100 + len(dimensions), label_id=-1, kind="Constraint",
                               references=[plane, line["id"]], locked=True))

    # The pitch circle passes through all four corner centres. A horizontal
    # diameter has a nonlinear relation to both rectangular pitches.
    circle = parameter(17, "Bolt circle diameter", [
        math.hypot(x, y) for x, y in [(260, 130), (350, 160), (200, 120)]
    ])
    circle.update(formula="sqrt(Horizontal spacing ^ 2 + Vertical spacing ^ 2)", inputs=[3, 4],
                  calculation=[["ref", 3], ["number", 2], ["^", 2], ["ref", 4],
                               ["number", 2], ["^", 2], ["+", 2], ["sqrt", 1]])
    span(0, circle)
    radius = circle["values"][0]["value_mm"] / 2
    gauge = dict(id=71, name="Bolt circle gauge", pitch_circle=True, start=[-radius, 0, 24], end=[radius, 0, 24])
    for plane in (62, 63, 61):
        dimensions.append(dict(id=100 + len(dimensions), label_id=-1, kind="Constraint",
                               references=[plane, gauge["id"]], locked=True))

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

    family = dict(planes=planes, lines=[line, gauge], dimensions=dimensions, parameters=params,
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
                inventory=[[10, -2000151, "bc07", "Mounting plate"]], family=family, showReferences=True,
                focusReference=71, dragParameter=3)
    return template.replace("__SCENE__", json.dumps(scene), 1).replace("__INFO__", json.dumps(info), 1)
