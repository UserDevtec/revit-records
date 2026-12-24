"""Read-only hypotheses for the Revit 2026 record layout."""

import math
import struct
from revit_records.geometry.primitives import (
    mm,
    xyz,
    line,
    markers,
    profiles,
    transform,
    wall_path,
)


def metadata(v):
    if v[:2] != bytes.fromhex("e505") or len(v) < 14:
        return {}
    count = struct.unpack_from("<I", v, 2)[0]
    start = 6 + 22 * count
    if start + 8 > len(v):
        return {}
    category = struct.unpack_from("<q", v, start)[0]
    result = dict(
        category_id=category if category != -1 else None,
        parameter_keys=[struct.unpack_from("<q", v, j)[0] for j in range(6, start, 22)],
    )
    if start + 32 <= len(v):
        result["design_option_id"] = struct.unpack_from("<q", v, start + 24)[0]
    if (
        v[start + 60 : start + 70] == bytes.fromhex("ffff6101fffffffff105")
        and len(v) >= start + 118
    ):
        box = struct.unpack_from("<6d", v, start + 70)
        if all(abs(t) < 1e6 for t in box) and all(
            a <= b for a, b in zip(box[:3], box[3:])
        ):
            result["bounds_3d_mm"] = [xyz(box[:3]), xyz(box[3:])]
    return result


def read_text(v, pos):
    if pos < 0 or pos + 4 > len(v):
        return None
    size = struct.unpack_from("<I", v, pos)[0] * 2
    if size > 65536 or pos + 4 + size > len(v):
        return None
    try:
        return v[pos + 4 : pos + 4 + size].decode("utf-16le")
    except UnicodeError:
        return None


def typed_text(v, anchor):
    values = {}
    for pid, key in [(-1001203, "mark"), (-1010106, "comments")]:
        pos = v.find(struct.pack("<q", pid), anchor + 60, 65536)
        if pos != -1:
            value = read_text(v, pos + 8)
            if value is not None:
                values[key] = value
    return values


def grid_record(v, ident):
    # A grid is a vertical datum surface. The two parameter intervals are
    # stored in local U,V order, either of which can be the vertical axis.
    marker = bytes.fromhex("7d9f0b000200000000000000")
    h = v.find(struct.pack("<q", ident), 36, 60) if ident else -1
    name = read_text(v, h + 67 if h >= 0 else 111)
    if not name or not name.isprintable():
        return
    row = dict(kind="Grid", name=name)
    if v[-117:-105] == marker:
        u0, v0, u1, v1, flag, x, y, z, ux, uy, uz, vx, vy, vz = struct.unpack_from(
            "<4dB9d", v, -105
        )
        if abs(abs(uz) - 1) < 1e-8 and abs(vz) < 1e-8:
            a, b, dx, dy = v0, v1, vx, vy
        elif abs(abs(vz) - 1) < 1e-8 and abs(uz) < 1e-8:
            a, b, dx, dy = u0, u1, ux, uy
        else:
            return
        if flag != 1 or not abs(math.hypot(dx, dy) - 1) < 1e-8:
            return
        if uz - vz < 0:
            a, b = b, a
        length = abs(b - a)

        def point(t):
            return [x + t * dx, y + t * dy, 0]

    elif v[-149:-137] == marker:
        a, _, b, _, flag, x, y, z, ux, uy, uz, vx, vy, vz, nx, ny, nz, radius = (
            struct.unpack_from("<4dB13d", v, -137)
        )
        if not (
            flag == 1
            and 0 < radius < 1e6
            and 0 < abs(b - a) <= math.tau
            and abs(abs(nz) - 1) < 1e-8
            and abs(uz) + abs(vz) < 1e-8
        ):
            return

        def point(t):
            return [
                x + radius * (ux * math.cos(t) + vx * math.sin(t)),
                y + radius * (uy * math.cos(t) + vy * math.sin(t)),
                0,
            ]

        length = radius * abs(b - a)
        row.update(
            center_mm=xyz([x, y, 0]),
            radius_mm=mm(radius),
            sweep_rad=(b - a) * (ux * vy - uy * vx),
        )
    else:
        return
    if not 0 < length < 1e6 or not all(abs(n) < 1e7 for t in (a, b) for n in point(t)):
        return
    return dict(
        row,
        length_mm=mm(length),
        start_mm=xyz(point(a)),
        end_mm=xyz(point(b)),
        mid_mm=xyz(point((a + b) / 2)),
    )


def interpret(v, ident=None):
    tag = v[:2].hex()

    def read(fmt, pos):
        return struct.unpack_from("<" + fmt, v, pos)[0]

    if tag == "ee04":
        # DirectShape records carry their display name after the geometry descriptor.
        pos = v.find(bytes.fromhex("ffffffff0505030000009e08"))
        if pos >= 0:
            name = read_text(v, pos + 20)
            if name is not None and (not name or name.isprintable()):
                return dict(kind="DirectShape", name=name, **typed_text(v, 0))
    if tag == "e709" and len(v) >= 704 and v[42:48] == bytes.fromhex("fd0201000000"):
        name = read_text(v, 115)
        if name and name.isprintable() and abs(read("d", -56)) < 100000:
            return dict(kind="Level", name=name, elevation_mm=mm(read("d", -56)))
    if tag == "e709" and len(v) >= 704:
        z = read("d", -213)
        if z == read("d", -56) and abs(z) < 100000:
            return dict(kind="Level", elevation_mm=mm(z), name=read_text(v, 111))
    if tag == "0e09" and len(v) > 300:
        return grid_record(v, ident)
    if tag == "ba03" and len(v) > 150 and v[-68:-64] == bytes.fromhex("04000801"):
        shape = line(v, len(v) - 68)
        if shape:
            return dict(kind="ModelLine", **shape)
    mep = {"af0d": "Pipe", "720d": "Duct", "b602": "CableTray", "630d": "Conduit"}
    if (
        tag
        not in ("020f", "b701", "3f08", "030f", "c507", "eb02", "0c0d", "9006", *mep)
        or len(v) < 300
    ):
        return
    anchor = v.find(bytes.fromhex("fd0201000000"), 30, 70)
    if anchor < 0 or (ident is not None and read("q", anchor + 6) != ident):
        return
    common = dict(level=read("q", anchor + 14), **typed_text(v, anchor))

    def dimension(pid):
        pos = v.find(struct.pack("<q", pid), anchor + 70, 650)
        if pos != -1:
            val = read("d", pos - 8)
            if abs(val) < 1e5:
                return mm(val)

    if tag in mep:
        for pos in markers(v):
            shape = line(v, pos)
            if shape:
                w, h = struct.unpack_from("<2d", v, anchor + 94)
                if not 0 < w < 100 or not 0 < h < 100:
                    return
                size = dict(width_mm=mm(w), height_mm=mm(h))
                if tag in ("af0d", "630d"):
                    size = {
                        "diameter_mm" if tag == "af0d" else "outside_diameter_mm": mm(w)
                    }
                return dict(
                    kind=mep[tag],
                    type_id=read("q", anchor + 150),
                    **common,
                    **shape,
                    **size
                )
    if tag == "c507":
        placement = transform(v)
        if placement:
            n = read("I", anchor + 123)
            children = []
            if 0 < n <= (len(v) - anchor - 123) // 12:
                children = [read("q", anchor + 127 + 12 * i) for i in range(n)]
            return dict(kind="FamilyInstance", **common, **placement, children=children)
    if tag == "030f":
        pos = v.find(bytes.fromhex("ffffffff2d11"), anchor + 120)
        if pos < 0 or pos + 54 > len(v):
            return
        coords = struct.unpack_from("<6d", v, pos + 6)
        if not all(abs(x) < 1e6 for x in coords):
            return
        a, b = xyz(coords[:3]), xyz(coords[3:])
        if b[2] > a[2] and math.dist(a[:2], b[:2]) > 0:
            return dict(
                kind="Opening",
                **common,
                host=read("q", anchor + 73),
                corners_mm=[a, b],
                width_mm=round(math.dist(a[:2], b[:2]), 3),
                height_mm=round(b[2] - a[2], 3)
            )
    if tag in ("020f", "b701"):
        shape = wall_path(v, tag == "b701")
        h = dimension(-1001101) or dimension(-1001105)
        if shape and h and 0 < h < 3048000:
            return dict(
                kind="Wall",
                **common,
                type_id=read("q", anchor + 150),
                base_offset_mm=dimension(-1001108),
                top_offset_mm=dimension(-1001109),
                room_bounding=v[anchor + 81] & 1,
                top_extension_mm=dimension(-1012828),
                base_extension_mm=dimension(-1012829),
                height_mm=h,
                **shape
            )
    if tag in ("3f08", "eb02", "0c0d", "9006"):
        shape = profiles(v)
        if not shape and tag == "3f08":
            shape = {"profile_unresolved": True}
        if not shape:
            return
        if tag == "9006":
            return dict(
                kind="Extrusion",
                start_offset_mm=dimension(-1001800),
                end_offset_mm=dimension(-1001801),
                **shape
            )
        if tag in ("eb02", "0c0d"):
            ceiling = tag == "eb02"
            return dict(
                kind="Ceiling" if ceiling else "FootPrintRoof",
                **common,
                **shape,
                type_id=read("q", anchor + (86 if ceiling else 82)),
                offset_mm=dimension(-1002300 if ceiling else -1001701)
            )
        # Floor layer data can shift the type and adjacent elevations.
        unset = bytes.fromhex("ea8ca039593e29c6")
        pos = v.find(unset, anchor + 100)
        offset = anchor + 122
        if pos >= 0 and pos + 24 <= len(v) and v[pos + 16 : pos + 24] == unset:
            # Either the lower elevation or the slot after the type can be unset.
            for candidate in (pos - 8, pos + 8):
                if (
                    0 < read("q", candidate) < 2**40
                    and v[candidate + 8 : candidate + 16] == unset
                ):
                    offset = candidate
                    break
        result = dict(
            kind="Floor",
            **common,
            **shape,
            type_id=read("q", offset),
            offset_mm=dimension(-1001951)
        )
        bottom = read("d", offset - 8)
        top = read("d", offset + 16)
        if (
            0.00001 < top - bottom < 100
            and abs(top) < 1e6
            and (
                "elevation_mm" not in shape
                or round(mm(top) - shape["elevation_mm"], 3) == result["offset_mm"]
            )
        ):
            result["thickness_mm"] = mm(top - bottom)
            result["top_mm"] = mm(top)
        flag = v.find(struct.pack("<q", -1001954), anchor + 70, 400)
        if flag >= 0 and read("i", flag + 8) in (0, 1):
            result["structural"] = bool(read("i", flag + 8))
        return result
