"""Project-only system records. Require matching category and record class."""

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
    (-2001020, "2b0a"): ("ElectricalAnalyticalLoad", 107),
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


def routing(v):
    # A sequence of local group keys precedes the named groups and ordered rules.
    block = re.search(rb"(?:.{4}\xd7\x0e){1,32}", v, re.S)
    if not block or block.start() < 4:
        return
    keys = [key for key, in struct.iter_unpack("<i2x", block[0])]
    if struct.unpack_from("<I", v, block.start() - 4)[0] != len(keys):
        return
    pos = block.end()
    groups = {}
    try:
        for key in keys:
            label = read_text(v, pos + 4)
            if not label or not label.isprintable():
                return
            pos += 8 + len(label.encode("utf-16le"))
            count = struct.unpack_from("<I", v, pos + 4)[0]
            pos += 8
            if count > 500 or pos + 6 * count > len(v):
                return
            if any(
                v[pos + 6 * i + 4 : pos + 6 * i + 6] != b"\xd6\x0e"
                for i in range(count)
            ):
                return
            groups[key] = (label, count, [])
            pos += 6 * count
        for match in re.finditer(rb"\xff{4}\x01\x0d\x00{4}", v[pos:]):
            key, part = struct.unpack_from("<iq", v, pos + match.end())
            if key not in groups or part <= 0:
                return
            groups[key][2].append(part)
    except (IndexError, struct.error, UnicodeError):
        return
    if not all(n == len(ids) for label, n, ids in groups.values()):
        return
    return [
        dict(name=label, value=", ".join(map(str, ids)))
        for label, n, ids in groups.values()
        if ids
    ]


def circuit_members(v, headers):
    """Recognize the ordered connector records of an unassigned power circuit."""
    marker = bytes.fromhex("ffffffffd10d")
    end = v.rfind(marker)
    if end < 34 or (len(v) - end - 10) % 4:
        return
    n = (len(v) - end - 10) // 4
    first = end - 32 - (n - 1) * 42
    if not 1 <= n <= 4096 or first < 285:
        return
    ids = []
    for j in range(n):
        pos = first + 42 * j
        if at(v, pos) not in headers or v[pos + 32 : pos + 38] != marker:
            return
        if struct.unpack_from("<I", v, pos - 4)[0] != 1 or struct.unpack_from(
            "<6I", v, pos + 8
        ) != (1, 1, 2, j, 4, 1):
            return
        ids.append(at(v, pos))
    if len(set(ids)) == n:
        return ids


def decode(v, cat, cache, headers):
    key = (cat, v[:2].hex())
    if key in [(-2008000, "7400"), (-2008044, "c00d")]:
        rules = routing(v)
        if rules:
            return dict(
                kind="RoutingPreferences",
                name=read_text(v, 290 if key[1] == "7400" else 302)
                or read_text(v, 290),
                routing_rules=rules,
            )
    if key == (-2010001, "d40c") and len(v) > 260:
        base = read_text(v, 185)
        if base:
            pos = 189 + len(base.encode("utf-16le"))
            if pos + 47 < len(v):
                scale = struct.unpack_from("<d", v, pos + 16)[0]
                name = read_text(v, pos + 43)
                if (
                    name
                    and name.lower().endswith((".rcs", ".rcp"))
                    and 0 < scale < 100000
                ):
                    return dict(kind="PointCloudType", name=name, scale=scale)
    if key == (-2010001, "ce0c") and len(v) == 250:
        typ = at(v, 234)
        tr = struct.unpack_from("<12d", v, 138)
        if headers.get(typ, {}).get("category_id") == cat and all(
            math.isfinite(x) and abs(x) < 1e8 for x in tr
        ):
            return dict(
                kind="PointCloudInstance",
                type_id=typ,
                origin_mm=[round(x * 304.8, 5) for x in tr[9:]],
                basis_rows=[tr[i : i + 3] for i in (0, 3, 6)],
            )
    if key == (-2008101, "ce0d"):
        links = [
            at(v, m.end())
            for m in re.finditer(
                rb"\xff{4}(?:\xc1\x06|\xd1\x0d)\x01\x00{3}(?=.{8})", v, re.S
            )
        ]
        members = [
            i for i in links if headers.get(i, {}).get("category_id") == -2001120
        ]
        equipment = [
            i for i in links if headers.get(i, {}).get("category_id") == -2008087
        ]
        if (
            members
            and len(equipment) <= 1
            and len(links) == len(members) + len(equipment)
        ):
            return dict(
                kind="SwitchSystem",
                member_ids=members,
                equipment_id=equipment[0] if equipment else None,
            )
    if (
        key in [(-2000190, "0808"), (-2000194, "0808")]
        and len(v) > 135
        and v[129:131] == b"\x3e\xe0"
    ):
        from revit_records.geometry.surface import filled_region

        faces = filled_region(cache)
        if faces:
            return dict(
                kind="FilledRegion",
                type_id=at(v, 121),
                _faces=faces,
                geometry_source="Annotation sketch coordinates",
                annotation_local=True,
            )
    if key == (-2000985, "ac0a") and len(v) >= 161:
        name = read_text(v, 107)
        if not name or not name.isprintable():
            return
        pos = 111 + len(name.encode("utf-16le"))
        if pos + 50 > len(v) or v[pos + 12 : pos + 18] != bytes.fromhex("ffffffffad0a"):
            return
        typ = at(v, pos)
        count = struct.unpack_from("<I", v, pos + 46)[0]
        if (
            headers.get(typ, {}).get("category_id") != cat
            or count < 2
            or pos + 50 + 12 * count != len(v)
        ):
            return
        members = list(struct.iter_unpack("<qI", v[pos + 50 :]))
        if (
            len(set(i for i, j in members)) == count
            and sorted(j for i, j in members) == list(range(count))
            and all(
                headers.get(i, {}).get("category_id") == -2001140 for i, j in members
            )
        ):
            return dict(
                kind="MechanicalEquipmentSet",
                type_id=typ,
                name=name,
                member_ids=[i for i, j in members],
            )
    if key == (-2001098, "9505") and len(v) >= 115:
        n = struct.unpack_from("<I", v, 107)[0]
        if n > 65536 or 115 + n * 8 > len(v):
            return
        ids = list(struct.unpack_from(f"<{n}q", v, 111))
        name = read_text(v, 111 + 8 * n)
        if (
            name
            and name.isprintable()
            and len(set(ids)) == n
            and all(headers.get(i, {}).get("category_id") == -2001020 for i in ids)
        ):
            return dict(kind="ElectricalAnalyticalLoadSet", name=name, load_ids=ids)
    if key in NAMES:
        kind, pos = NAMES[key]
        name = read_text(v, pos)
        if name and name.isprintable():
            obj = dict(kind=kind, name=name)
            if kind == "ElectricalAnalyticalNode":
                marker = bytes.fromhex("ffffffffa905")
                offset = v.find(marker, pos + 4 + len(name.encode("utf-16le")))
                if offset >= 0 and offset + 10 <= len(v):
                    n = struct.unpack_from("<I", v, offset + 6)[0]
                    if 0 < n <= 4096 and offset + 10 + 8 * n <= len(v):
                        targets = list(struct.unpack_from(f"<{n}q", v, offset + 10))
                        if len(set(targets)) == n and all(
                            (headers.get(i, {}).get("category_id"), "2b0a") in NAMES
                            for i in targets
                        ):
                            obj["downstream_ids"] = targets
            if kind == "ZoneEquipment":
                base = pos + 14 + len(name.encode("utf-16le"))
                if (
                    v[base - 6 : base] == bytes.fromhex("ffffffffe711")
                    and len(v) >= base + 32
                ):
                    for field, off, target in (
                        ("air_system_id", 0, -2001008),
                        ("hot_water_loop_id", 24, -2001009),
                    ):
                        i = at(v, base + off)
                        if headers.get(i, {}).get("category_id") == target:
                            obj[field] = i
            return obj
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
        count = struct.unpack_from("<I", v, 107)[0]
        if count > 65536 or 271 + count * 8 > len(v):
            return
        spaces = list(struct.unpack_from(f"<{count}q", v, 111))
        if len(set(spaces)) != count or any(
            headers.get(i, {}).get("category_id") != -2003600 for i in spaces
        ):
            return
        return dict(
            kind="Zone",
            name=tagged(v, -1114300),
            level=at(v, 48),
            phase_id=at(v, 263 + count * 8),
            member_ids=spaces,
        )
    if key == (-2008037, "870d"):
        obj = dict(kind="ElectricalSystem", **typed_text(v, 0))
        members = circuit_members(v, headers)
        if members:
            obj["member_ids"] = members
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
    for row in items:
        if row.get("load_ids"):
            if all(
                struct.pack("<q", row["id"]) in records.get(i, b"")[107:]
                for i in row["load_ids"]
            ):
                for i in row["load_ids"]:
                    if i in index:
                        index[i]["load_set_id"] = row["id"]
            else:
                del row["load_ids"]
        if row.get("downstream_ids"):
            parent = row["id"]
            children = row["downstream_ids"]
            if all(
                i != parent
                and index.get(i, {}).get("kind") == "ElectricalAnalyticalNode"
                and struct.pack("<q", parent) in records.get(i, b"")[107:]
                for i in children
            ):
                for i in children:
                    index[i].setdefault("upstream_ids", []).append(parent)
            else:
                del row["downstream_ids"]
    boundaries = {}
    for r in items:
        if r["kind"] == "AreaBoundary":
            boundaries.setdefault((r["scheme_id"], r["level"]), []).append(r)
    for row in items:
        if row["kind"] in (
            "Zone",
            "ElectricalSystem",
            "ConduitRun",
            "MechanicalEquipmentSet",
        ) and row.get("member_ids"):
            members = [index.get(k, {}) for k in row["member_ids"]]
            if row["kind"] == "ElectricalSystem":
                # Require the reverse connector reference, too.
                if not all(
                    m.get("kind") == "FamilyInstance"
                    and struct.pack("<qi", row["id"], j)
                    in document.instances.get(m["id"], b"")
                    for j, m in enumerate(members)
                ):
                    del row["member_ids"]
                    continue
            row["geometry_source"] = "Member geometry only"
            for m in members:
                if m:
                    m.setdefault("system_ids", []).append(row["id"])
        if row["kind"] == "SwitchSystem":
            key = row["equipment_id"]
            value = tagged(document.instances.get(key, b""), -1140110) if key else ""
            if value is not None:
                row["switch_id"] = value
                row["name"] = "Switch System" + (" (" + value + ")" if value else "")
                row["builtin_parameters"] = [
                    dict(id=-1140110, name="Switch ID", value=value)
                ]
        if row["kind"] == "PointCloudInstance":
            typ = index.get(row["type_id"], {})
            if typ.get("kind") == "PointCloudType":
                row.update(
                    name=typ["name"],
                    scale=typ["scale"],
                    geometry_source="External point cloud - placement only",
                )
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


def rolled_beam(row, v, check_box=False):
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
        or (row.get("bounds_3d_mm") and not check_box)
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
    if check_box:
        expected = [
            start[0],
            start[1] - w,
            start[2] - h,
            end[0],
            end[1] + w,
            end[2] + h,
        ]
        a, b = row["bounds_3d_mm"]
        if any(abs(u - v) > 0.01 for u, v in zip(expected, a + b)):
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
    left, right = -half, half
    if check_box:
        # Loose members can have an automatic end setback. Preserve their
        # cached end planes when refining only the rolled profile radii.
        from revit_records.geometry.mesh import family_mesh

        pts = [pt for face in family_mesh(dict(row)) for pt in face]
        if not pts:
            return
        xs = {round(pt[0] - row["origin_mm"][0], 4) for pt in pts}
        if len(xs) != 2:
            return
        left, right = sorted(xs)
        if left < -half - 0.01 or right > half + 0.01:
            return
    faces = extrude([loop], left, right)
    if faces:
        row.update(
            _faces=[[[[x, y, z] for y, z, x in f] for f in faces]],
            geometry_source="Rolled W profile and member axis",
            cut_length_mm=right - left,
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
