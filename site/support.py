"""An original teaching assembly with a tubular post and paired clamp array."""

import json
import math
from runpy import run_path


def build_support(template):
    extrude = run_path("revit_records/geometry/mesh.py")["extrude"]
    rows, meshes, parameters = [], {}, []
    types = ["Standard", "Short", "Tall"]

    def parameter(name, role, values, editable=True):
        key = 100 + len(parameters)
        entries = [dict(type=t, value=v/304.8, value_mm=v) for t, v in zip(types, values)]
        parameters.append(dict(id=key, name=name, support_role=role, values=entries, storage="Double",
                               visible=editable, links=[], dimension_ids=[90] if key == 100 else []))

    parameter("Height", "Staalconstructie hoogte", [2050, 1150, 2950])
    parameter("Tube diameter", "Ronde buis diameter", [240, 200, 300])
    parameter("Tube wall", "Ronde buis dikte", [10, 8, 12])
    parameter("Base thickness", "VP hoogte", [26, 22, 32])
    parameter("Cap thickness", "TP hoogte", [20, 18, 30])
    parameter("First clamp", "UPN160 offset", [320, 320, 320])
    parameter("Bracket inset", "UPN160 correctie afstand", [20]*3, False)
    for prefix, label, size in [("VP ", "Base", 540), ("TP ", "Cap", 440)]:
        for key, name, value in [("lengte", "length", size), ("breedte", "width", size),
                                 ("h.o.h. gaten breedte", "hole spacing X", size-100),
                                 ("h.o.h. gaten lengte", "hole spacing Y", size-100),
                                 ("diameter boutgaten", "hole diameter", 34)]:
            parameter(label+" "+name, prefix+key, [value]*3, key == "diameter boutgaten")

    def ring(x, y, radius):
        return [[x + radius*math.cos(j*math.tau/24), y + radius*math.sin(j*math.tau/24)]
                for j in range(24)]

    def rect(x, y, w, h):
        return [[x-w, y-h], [x+w, y-h], [x+w, y+h], [x-w, y+h]]

    def part(symbol, name, origin, loops, low, high, color, props=None):
        key = len(rows)+1
        points, faces = [], []
        for face in extrude(loops, low, high):
            faces.append(list(range(len(points), len(points)+len(face))))
            points.extend(face)
        meshes[key] = [points, faces]
        rows.append(dict(id=key, type_id=symbol, kind="FamilyInstance", name=name,
                         category="Generic Models", category_id=-2000151, parameter_keys=[],
                         display_color=color, origin_mm=origin,
                         instance_parameters=[dict(id=i+1, name=k, value_mm=v)
                                              for i, (k, v) in enumerate((props or {}).items())],
                         basis_rows=[[1, 0, 0], [0, 1, 0], [0, 0, 1]]))

    for name, size, low, high in [("Base plate", 270, 0, 26), ("Cap plate", 220, 2030, 2050)]:
        holes = [ring(x, y, 17) for x in (50-size, size-50) for y in (50-size, size-50)]
        rim = [[sx*(size-20)+20*math.cos((j*6+i)*math.tau/24),
                sy*(size-20)+20*math.sin((j*6+i)*math.tau/24)]
               for j, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]) for i in range(7)]
        part(51, name, [0, 0, high if low else 0], [rim]+holes, low, high, "#47647e",
             {"Radius afschuining": 20, "LENGTE": size*2})
    part(52, "Hollow post", [0, 0, 26], [ring(0, 0, 120), ring(0, 0, 110)], 26, 2030,
         "#7799b5", {"HOOGTE BUIS": 2004, "DIAMETER BUIS": 240})
    part(53, "Mounting rail", [0, -160, 120], [rect(0, -166, 35, 6)], 120, 1920, "#db8941",
         {"AARDSTRIP LENGTE STAANDER": 1800, "AARDSTRIP BREEDTE": 60, "AARDSTRIP DIKTE": 12})
    for z in range(320, 1900, 450):
        part(54, "Clamp", [0, -100, z-30], [rect(0, -130, 100, 30)], z-30, z+30, "#385474")
        part(55, "Retainer", [0, -172, z], [rect(0, -186, 23, 14)], z-20, z+20, "#e4ae62")
    planes = [dict(id=i, name=label, start=[-360, 0, z], end=[360, 0, z], cut_vector=[0, 1, 0])
              for i, label, z in [(91, "Base", 0), (92, "Top", 2050)]]
    dim = dict(id=90, kind="Linear", references=[91, 92], label_id=100, value_mm=2050)
    family = dict(planes=planes, lines=[], dimensions=[dim], parameters=parameters)
    scene = dict(counts=dict(drawn_objects=len(rows)), candidates=rows, meshes=meshes)
    info = dict(name="Adjustable support · synthetic example", categories={"-2000151": "Generic Models"},
                inventory=[[r["id"], -2000151, "c507", r["name"]] for r in rows],
                family=family, showReferences=True)
    return template.replace("__SCENE__", json.dumps(scene), 1).replace("__INFO__", json.dumps(info), 1)
