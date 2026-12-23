"""Project-only system records. Require matching category and record class."""

import math
import math
import re
import struct
from revit_records.decode.semantics import read_text, typed_text
from revit_records.geometry.primitives import line, xyz, mm, markers

NAMES = {
    (-2001112, "3a0f"): ("SheetCollection", 105),
    (-2001010, "e611"): ("ZoneEquipment", 107),
    (-2001008, "2e0a"): ("AirSystem", 107),
    (-2001009, "2e0a"): ("WaterLoop", 107),
    (-2001098, "9505"): ("ElectricalAnalyticalLoadSet", 111),
    (-2000304, "e000"): ("AnalysisDisplayStyle", 139),
    (-2000985, "af0a"): ("MechanicalEquipmentSetType", 127),
}
for cat in [-2001021, -2001023, -2001026, -2001077]:
    NAMES[cat, "2b0a"] = ("ElectricalAnalyticalNode", 107)

REINFORCEMENT = {
    (-2009003, "590e"): ("AreaReinforcement", 121),
    (-2009009, "930c"): ("PathReinforcement", 123),
    (-2009017, "9906"): ("FabricArea", 285),
    (-2009016, "a806"): ("FabricSheet", 632),
}


def at(v, pos):
    return struct.unpack_from("<q", v, pos)[0]


def tagged(v, pid):
    pos = v.find(struct.pack("<q", pid), 80)
    if pos != -1:
        label = read_text(v, pos + 8)
        if label and label.isprintable():
            return label


def reinforcement(v, cache, info, headers):
    kind, offset = info
    obj = dict(kind=kind)
    if offset + 8 <= len(v):
        host = at(v, offset)
        if headers.get(host, {}).get("category_id") in (
            -2000032,
            -2000011,
            -2009017,
            -2001300,
        ):
            obj["host"] = host
    if (
        kind in ("AreaReinforcement", "PathReinforcement")
        and len(v) > 270
        and v[offset - 6 : offset - 4] == b"\x60\x0e"
    ):
        volume = struct.unpack_from("<d", v, offset + 24)[0]
        if 0 < volume < 1e6:
            obj["reinforcement_volume_m3"] = volume * 0.3048**3
        obj["type_id"] = at(v, offset + 16)
        if kind == "PathReinforcement":
            length, spacing = (struct.unpack_from("<d", v, j)[0] for j in (186, 258))
            if 0 < length < 1e4 and 0 < spacing < 100:
                obj.update(primary_length_mm=mm(length), bar_spacing_mm=mm(spacing))
    # These are API boundary lines, not the swept solids of individual bars.
    segments = []
    for m in re.finditer(rb"\x04[\x80\x82]\x08\x01", cache):
        if m.start() + 68 > len(cache):
            return obj
        edge = line(cache, m.start())
        if not edge:
            return obj
        segments.append([edge["start_mm"], edge["end_mm"]])
    if segments:
        obj.update(_faces=segments, geometry_source="Reinforcement boundary curves")
    return obj


def decode(v, cat, cache, headers):
    key = (cat, v[:2].hex())
    if key in NAMES:
        kind, pos = NAMES[key]
        name = read_text(v, pos)
        if name and name.isprintable():
            return dict(kind=kind, name=name)
    if key in REINFORCEMENT:
        return reinforcement(v, cache, REINFORCEMENT[key], headers)
    if key == (-2009000, "2e0e"):
        for pos in (455, 495, 457, 353):
            name = read_text(v, pos)
            if name and name.isprintable():
                return dict(kind="RebarShape", name=name)
    if key == (-2009013, "e607") and v[608:610] == b"\xe8\x07":
        name = read_text(v, 610)
        if name and name.isprintable():
            return dict(kind="RebarShapeType", name=name)
    if key == (-2000079, "ba03") and len(v) > 223 and v[-68:-64] == b"\x04\x00\x08\x01":
        seg = line(v, len(v) - 68)
        if seg:
            return dict(
                kind="AreaBoundary",
                scheme_id=at(v, 147),
                level=at(v, 50),
                _faces=[[seg["start_mm"], seg["end_mm"]]],
                **seg,
            )
    if key == (-2008039, "db0d") and len(v) >= 232:
        count = struct.unpack_from("<I", v, 228)[0]
        if 2 <= count <= 4096 and 232 + count * 24 <= len(v):
            pts = list(struct.iter_unpack("<3d", v[232 : 232 + 24 * count]))
            if all(abs(t) < 1e6 for pt in pts for t in pt):
                pts = [xyz(pt) for pt in pts]
                return dict(
                    kind="Wire",
                    type_id=at(v, 190),
                    owner_view_id=at(v, 78),
                    level=at(v, 54),
                    _faces=list(zip(pts, pts[1:])),
                    vertex_count=count,
                    geometry_source="Wire control polygon",
                )
    if key == (-2003200, "c80e") and len(v) >= 375:
        origin = struct.unpack_from("<3d", v, 111)
        if all(abs(x) < 1e6 for x in origin):
            return dict(
                kind="Area",
                name=tagged(v, -1006900),
                number=tagged(v, -1006901),
                level=at(v, 48),
                origin_mm=xyz(origin),
                scheme_id=at(v, 367),
            )
    if key == (-2008107, "e411") and len(v) >= 271:
        return dict(
            kind="Zone", name=tagged(v, -1114300), level=at(v, 48), phase_id=at(v, 263)
        )
    if key == (-2008037, "870d"):
        obj = dict(kind="ElectricalSystem", **typed_text(v, 0))
        name = read_text(v, 285)
        if (
            name
            and name.isprintable()
            and read_text(v, 289 + len(name.encode("utf-16le"))) == name
        ):
            obj["load_name"] = name
        return obj
    if key == (-2001352, "e70e") and len(v) >= 16:
        return dict(
            kind="RevitLinkInstance", type_id=at(v, len(v) - 16), **typed_text(v, 0)
        )
    if key == (-2000560, "7309") and len(v) == 286:
        origin = struct.unpack_from("<3d", v, 234)
        if all(abs(x) < 1e6 for x in origin):
            return dict(
                kind="ImageInstance",
                type_id=at(v, 258),
                owner_view_id=at(v, 70),
                origin_mm=xyz(origin),
            )
    if key == (-2008149, "6803") and len(v) >= 125:
        n = struct.unpack_from("<I", v, 105)[0]
        if 0 < n <= 4096 and 117 + 8 * n == len(v):
            return dict(
                kind="ConduitRun",
                type_id=at(v, -8),
                member_ids=list(struct.unpack_from(f"<{n}q", v, 109)),
            )
    if key == (-2000321, "0404"):
        obj = dict(kind="CurtainGridLine")
        if len(cache) >= 80 and cache[-80:-76] == b"\x24\x82\x08\x01":
            seg = line(cache, len(cache) - 80)
            if seg:
                obj.update(
                    _faces=[[seg["start_mm"], seg["end_mm"]]],
                    geometry_source="Grid line",
                    **seg,
                )
        if len(v) >= 144 and headers.get(at(v, 136), {}).get("category_id") == -2000011:
            obj["host"] = at(v, 136)
        return obj
    if key == (-2009030, "2610") and len(v) > 176:
        for pos in (111, 113):
            n = struct.unpack_from("<I", v, pos)[0]
            if not 1 <= n <= 64 or pos + 40 + 12 * n > len(v):
                continue
            ids = [at(v, pos + 4 + 12 * j) for j in range(n)]
            symbol = at(v, pos + 32 + 12 * n)
            if (
                all(i in headers for i in ids)
                and headers.get(symbol, {}).get("category_id") == cat
            ):
                return dict(
                    kind="StructuralConnectionHandler",
                    type_id=symbol,
                    input_ids=ids,
                    geometry_source="Steel detail stored separately",
                    **typed_text(v, 0),
                )
    if key in [(-2009038, "fb0f"), (-2009041, "fb0f")]:
        return dict(
            kind="SteelPlate" if cat == -2009038 else "SteelBolts", **typed_text(v, 0)
        )


def extend(document, records, items):
    from revit_records.decode.relations import CATEGORIES

    index = {r["id"]: r for r in items}
    for i, v in records.items():
        header = document.headers.get(i, {})
        cat = header.get("category_id")
        if i in index:
            if (
                index[i]["kind"] == "FilledRegion"
                and v[:2] == b"\x08\x08"
                and len(v) > 131
                and v[127:129] == b"\x3e\xe0"
            ):
                index[i]["masking"] = bool(v[131])
                index[i]["owner_view_id"] = at(v, 76)
            continue
        obj = decode(v, cat, document.cached.get(i, b""), document.headers)
        if obj:
            obj.update(header)
            obj.update(id=i, category=CATEGORIES.get(cat, obj["kind"]))
            items.append(obj)
            index[i] = obj
    boundaries = {}
    for r in items:
        if r["kind"] == "AreaBoundary":
            boundaries.setdefault((r["scheme_id"], r["level"]), []).append(r)
    for row in items:
        if row["kind"] == "StructuralConnectionHandler":
            v = records.get(row["type_id"], b"")
            if v[:2] == b"\x29\x10":
                for pos in (133, 135, 167, 169):
                    name = read_text(v, pos)
                    if name and name.isprintable():
                        row["name"] = name
                        break
            for key in row["input_ids"]:
                beam = index.get(key)
                if (
                    beam
                    and beam.get("category_id") == -2001320
                    and beam.get("kind") == "FamilyInstance"
                    and not beam.get("cut_length_mm")
                ):
                    rolled_beam(beam, document.instances.get(key, b""))
        if row["kind"] == "ConduitRun":
            members = [index.get(k, {}) for k in row["member_ids"]]
            if all(m.get("kind") == "Conduit" and m.get("length_mm") for m in members):
                row["length_mm"] = round(sum(m["length_mm"] for m in members), 3)
                for m in members:
                    m["run_id"] = row["id"]
        if row["kind"] == "Area":
            area_surface(
                row,
                boundaries.get((row["scheme_id"], row["level"]), []),
                records[row["id"]],
            )


def area_surface(row, edges, v):
    from revit_records.geometry.mesh import extrude
    from revit_records.geometry.surface import rings

    # Restrict to a single closed area on one level and scheme.
    if not 3 <= len(edges) <= 512 or not {at(v, -16), at(v, -8)}.issubset(
        {e["id"] for e in edges}
    ):
        return
    loops = rings([[e["start_mm"], e["end_mm"]] for e in edges])
    if len(loops) != 1:
        return
    ring = loops[0]
    if len(ring) < 3 or len({p[2] for p in ring}) != 1:
        return
    z = ring[0][2]
    x, y, _ = row["origin_mm"]
    if (
        not sum(
            (b > y) != (d > y) and x < a + (c - a) * (y - b) / (d - b)
            for (a, b, _), (c, d, _) in zip(ring, ring[1:] + ring[:1])
        )
        % 2
    ):
        return
    row.update(
        _faces=extrude([[(a, b) for a, b, _ in ring]], z, z),
        geometry_source="Closed area boundary",
        area_m2=abs(
            sum(
                a * d - c * b for (a, b, _), (c, d, _) in zip(ring, ring[1:] + ring[:1])
            )
        )
        / 2e6,
    )


def rolled_beam(row, v):
    """Prismatic, uncut W sections only. Fine detail uses six chords per fillet."""
    from revit_records.geometry.mesh import extrude

    params = {p["name"]: p.get("value_mm") for p in row.get("type_parameters", [])}
    vals = [params.get(k) for k in ("bf", "d", "tf", "tw", "kr")]
    if not all(isinstance(x, (int, float)) and 0 < x < 10000 for x in vals):
        return
    width, height, t, web, r = vals
    h = height / 2
    w = width / 2
    if web / 2 + r >= w or t + r >= h:
        return
    marks = markers(v)
    if len(marks) != 2:
        return
    axis = line(v, marks[-1])
    if (
        not axis
        or row.get("bounds_3d_mm")
        or [list(a) for a in row.get("basis_rows", [])]
        != [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    ):
        return
    start, end = axis["start_mm"], axis["end_mm"]
    if (
        start[1:] != end[1:]
        or start[0] >= end[0]
        or any(
            abs((a + b) / 2 - c) > 0.01 for a, b, c in zip(start, end, row["origin_mm"])
        )
    ):
        return
    fillet = [
        (
            web / 2 + r - r * math.cos(j * math.pi / 12),
            h - t - r + r * math.sin(j * math.pi / 12),
        )
        for j in range(7)
    ]
    quarter = fillet + [(w, h - t), (w, h)]
    right = [(y, -z) for y, z in reversed(quarter)] + quarter
    loop = right + [(-y, z) for y, z in reversed(right)]
    half = axis["length_mm"] / 2
    faces = extrude([loop], -half, half)
    if faces:
        row.update(
            _faces=[[[[x, y, z] for y, z, x in f] for f in faces]],
            geometry_source="Rolled W profile and member axis",
            cut_length_mm=2 * half,
        )


def cad_lines(v, caches):
    """Single imported polyline and its orthogonal placement in a family."""
    if len(v) < 128:
        return
    key = at(v, -16)
    data = caches.get(key, b"")
    start = data.find(b"\xbc\x08")
    if start < 0:
        return
    pos = data.find(b"\x04\x82\x08\x00", start)
    if pos < 0 or pos + 8 > len(data):
        return
    n = struct.unpack_from("<I", data, pos + 4)[0]
    if not 2 <= n <= 10000 or pos + 9 + 24 * n + 48 != len(data):
        return
    mat = struct.unpack_from("<12d", v, len(v) - 112)
    axes = [mat[j : j + 3] for j in (0, 3, 6)]
    if not all(
        abs(sum(a * b for a, b in zip(u, w)) - int(i == j)) < 1e-7
        for i, u in enumerate(axes)
        for j, w in enumerate(axes)
    ):
        return
    pts = list(struct.iter_unpack("<3d", data[pos + 8 : pos + 8 + n * 24]))
    if not all(abs(x) < 1e6 for pt in pts + [mat] for x in pt):
        return
    world = [
        xyz([s + sum(a * b for a, b in zip(axis, p)) for s, axis in zip(mat[9:], axes)])
        for p in pts
    ]
    return dict(
        kind="ImportInstance",
        type_id=key,
        geometry_source="Imported polyline",
        _faces=list(zip(world, world[1:])),
    )
