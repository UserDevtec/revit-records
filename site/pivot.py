"""An original teaching fixture for a nested part on a rotating reference line."""

import json
import math
from runpy import run_path


def build_pivot(template, *, reach=False):
    extrude = run_path("revit_records/geometry/mesh.py")["extrude"]
    rows, meshes = [], {}

    def ring(x, y, r, count=48):
        return [[round(x + r * math.cos(j * math.tau / count), 5),
                 round(y + r * math.sin(j * math.tau / count), 5)] for j in range(count)]

    def part(key, name, loops, low, high, color):
        points, faces = [], []
        for face in extrude(loops, low, high):
            faces.append(list(range(len(points), len(points) + len(face))))
            points.extend(face)
        meshes[key] = [points, faces]
        rows.append(dict(id=key, kind="FamilyInstance", name=name, category="Generic Models",
                         category_id=-2000151, parameter_keys=[], display_color=color,
                         origin_mm=[0, 0, 0], basis_rows=[[1, 0, 0], [0, 1, 0], [0, 0, 1]]))

    base = [[-108, -94], [108, -94], [108, 94], [-108, 94]]
    part(10, "Base", [base] + [ring(x, y, 10) for x in (-85, 85) for y in (-70, 70)],
         0, 18, "#8c9cab")
    part(11, "Pivot boss", [ring(0, 0, 62)], 18, 38, "#405977")
    arm = ring(0, 230, 34)[:25] + ring(0, 0, 34)[24:] + [[34, 0]]
    part(12, "Rotating arm", [arm, ring(0, 230, 16)], 38, 63, "#4985bb")
    part(13, "Pivot pin", [ring(0, 0, 21)], 63, 76, "#ce9755")
    settings = [("Home", 0), ("Quarter turn", 90), ("Diagonal", 135), ("Return", 270)]
    values = [dict(type=name, value=math.radians(a), degrees=a) for name, a in settings]
    family = dict(
        planes=[dict(id=20, name="Home axis", start=[0, -290, 76], end=[0, 290, 76], cut_vector=[0, 0, 1])],
        lines=[dict(id=21, name="Arm axis", start=[0, -275, 76], end=[0, 275, 76])],
        dimensions=[dict(id=22, kind="Angular", references=[21, 20], value=0, degrees=0, label_id=23)],
        parameters=[dict(id=23, name="Rotation", values=values, links=[], storage="Double", dimension_ids=[22])],
        line_hosts={12: 21},
    )
    if reach:
        # Project the centre of the pin hole onto two orthogonal datums.
        # The arm can swing to either side of the same horizontal station.
        settings = [("Forward", 30), ("Return", 150), ("Back left", 210), ("Front left", 330)]
        theta = math.radians(settings[0][1])
        family["parameters"][0]["values"] = [
            dict(type=name, value=math.radians(a), degrees=a) for name, a in settings
        ]
        family["dimensions"][0].update(value=theta, degrees=30)
        family["planes"][0].update(start=[300, 10, 76], end=[300, 590, 76])
        family["lines"][0].update(start=[162.5, 300 - 275 * math.cos(theta), 76],
                                  end=[437.5, 300 + 275 * math.cos(theta), 76])
        # A low mounting bed keeps both solutions inside the same camera frame.
        part(14, "Mounting bed", [[[-122, -282], [122, -282], [122, 282], [-122, 282]]],
             -12, 0, "#b3c2cd")
        for row in rows:
            row["origin_mm"] = [300, 300, 0]
            points = meshes[row["id"]][0]
            for j, (x, y, z) in enumerate(points):
                if row["id"] == 12:
                    c, s = math.cos(theta), math.sin(theta)
                    x, y = c * x + s * y, -s * x + c * y
                points[j] = [300 + x, 300 + y, z]
        for axis, name, op, trig in [(0, "Pin X", "sin", math.sin), (1, "Pin Y", "cos", math.cos)]:
            k = 30 + axis * 4
            coords = [300 + 230 * trig(math.radians(a)) for _, a in settings]
            for num, pos in enumerate([0, coords[0]]):
                start, end = [0, 0, 76], [600, 600, 76]
                start[axis] = end[axis] = pos
                family["planes"].append(dict(id=k + num, name=name if num else name + " datum",
                                             start=start, end=end, cut_vector=[0, 0, 1]))
            family["parameters"].append(dict(
                id=k + 2, name=name, storage="Double", links=[], dimension_ids=[k + 3],
                values=[dict(type=t, value_mm=v, value=v / 304.8) for (t, _), v in zip(settings, coords)],
                formula=f"300 mm + 230 mm * {op}(Rotation)", inputs=[23],
                calculation=[["number", 300], ["number", 230], ["ref", 23], [op, 1], ["*", 2], ["+", 2]]))
            family["dimensions"].append(dict(id=k + 3, kind="Linear", references=[k, k + 1],
                                             value_mm=coords[0], label_id=k + 2))
    scene = dict(counts=dict(drawn_objects=len(rows)), candidates=rows, meshes=meshes)
    info = dict(name="Pivot · synthetic example", categories={"-2000151": "Generic Models"},
                inventory=[[r["id"], -2000151, "c507", r["name"]] for r in rows],
                family=family, showReferences=True)
    if reach:
        info.update(name="Two arm positions · synthetic example", focusReference=31)
    return template.replace("__SCENE__", json.dumps(scene), 1).replace("__INFO__", json.dumps(info), 1)
