"""View-owned Revit 2026 drafting records, in model millimetres."""

from collections import defaultdict
import math
import struct


def num(data, pos, fmt="q"):
    return struct.unpack_from("<" + fmt, data, pos)[0]


def point(data, pos):
    return [x * 304.8 for x in struct.unpack_from("<3d", data, pos)]


def string(data, pos):
    n = num(data, pos, "I")
    if n > 65536 or pos + 4 + n * 2 > len(data):
        raise ValueError()
    return data[pos + 4 : pos + 4 + n * 2].decode("utf-16le")


def edge(v):
    j = v.rfind(b"\x04\x00\x08\x01")
    if j < 0:
        raise ValueError()
    start, end = struct.unpack_from("<2d", v, j + 4)
    if len(v) - j == 101:
        u, w, r, o = (
            point(v, j + 20),
            point(v, j + 44),
            num(v, j + 68, "d"),
            point(v, j + 76),
        )

        def at(t):
            return [
                x + r * (a * math.cos(t) + b * math.sin(t)) for x, a, b in zip(o, u, w)
            ]

        kind = "Arc"
    elif len(v) - j in (68, 106, 144):
        o, u = point(v, j + 20), point(v, j + 44)
        if abs(math.hypot(*u) - 304.8) > 0.001:
            raise ValueError()

        def at(t):
            return [x + t * a for x, a in zip(o, u)]

        kind = "Line"
    else:
        raise ValueError()
    return dict(kind=kind, a=at(start), b=at(end), mid=at((start + end) / 2))


def finish(records, typ):
    t = records[typ]
    if t[:2] != b"\x0a\x08":
        raise ValueError()
    info = dict(name=string(t, 193))
    style = records.get(num(t, 137), b"")
    if len(style) >= 131:
        rgb = records.get(num(style, 123), b"")
        if rgb[:2] == b"\xcc\x08" and len(rgb) >= 154:
            info["color"] = "#" + rgb[151:154].hex()
    hatch = records.get(num(t, 152), b"")
    if hatch[:2] == b"\xfe\x07":
        grid = hatch[127:129] == b"\xfb\x07"
        info["pattern"] = string(hatch, 129 if grid else 123)
        if grid and len(hatch) >= 64 and num(hatch, len(hatch) - 4, "I") == 0:
            info.update(
                angle=num(hatch, len(hatch) - 44, "d"),
                spacing=num(hatch, len(hatch) - 12, "d") * 304.8,
            )
    return info


def read_note(v, offset):
    text = string(v, offset + 71)
    j = offset + 103 + num(v, offset + 71, "I") * 2
    rtf = v.index(b"{\\rtf", j)
    end = rtf + num(v, rtf - 4, "I") + 23
    if len(v) - end not in (0, 105):
        raise ValueError()
    leaders = (
        [dict(end=point(v, end), elbow=point(v, end + 24))] if end < len(v) else []
    )
    return dict(text=text, at=point(v, j), type_id=num(v, j + 104), leaders=leaders)


def valid(x):
    if isinstance(x, float):
        return abs(x) < 1e10
    if isinstance(x, list):
        return all(map(valid, x))
    if isinstance(x, dict):
        return all(map(valid, x.values()))
    return True


def decode(records, headers):
    views = {}
    for i, v in records.items():
        if v[:2] != b"\x6c\x04" or headers.get(i, {}).get("category_id") != -2000279:
            continue
        try:
            name = string(v, 249)
            ratio = num(v, 387 + 2 * num(v, 249, "I"), "d")
            if (
                name
                and name.isprintable()
                and 0.00001 <= ratio <= 1
                and abs(1 / ratio - round(1 / ratio)) < 1e-6
            ):
                views[i] = dict(
                    id=i, name=name, scale=round(1 / ratio), items=[], unsupported=[]
                )
        except (ValueError, struct.error):
            pass
    if not views:
        return []
    sketches = defaultdict(list)
    for i, v in records.items():
        tag = v[:2].hex()
        if tag not in ("de10", "ba03", "0808", "0c0a"):
            continue
        cat = headers.get(i, {}).get("category_id")
        if cat not in (-2000300, -2000045, -2000051, -2002000, -2000260):
            continue
        offset = next(
            (k for k in (38, 40, 42, 44) if len(v) >= k + 40 and num(v, k) == i), None
        )
        if offset is None:
            continue
        owner = num(v, offset + 32)
        if owner not in views:
            continue
        view = views[owner]
        try:
            if tag == "de10":
                row = dict(kind="TextNote", **read_note(v, offset))
            elif tag == "ba03":
                curve = edge(v)
                row = dict(kind="Detail" + curve["kind"], edge=curve)
                if cat == -2000045:
                    row["sketch_id"] = num(v, offset + 99)
                    sketches[owner, row["sketch_id"]].append(i)
            elif tag == "0808":
                sketch = records[num(v, offset + 67)]
                typ = num(v, offset + 75)
                row = dict(
                    kind="FilledRegion",
                    sketch_id=num(sketch, 153 + 8 * num(sketch, 131, "I")),
                    type_id=typ,
                    **finish(records, typ)
                )
            else:
                if num(v, offset + 67, "I") != 2 or len(v) != 1147:
                    raise ValueError()
                a, b = point(v, offset + 71), point(v, offset + 95)
                row = dict(
                    kind="LinearDimension",
                    a=a,
                    b=b,
                    mm=math.dist(a, b),
                    refs=[num(v, j) for j in (967, 1017)],
                    type_id=num(v, 470),
                )
            if not valid(row):
                raise ValueError()
            view["items"].append(dict(id=i, **row))
        except (ValueError, KeyError, struct.error, OverflowError):
            view["unsupported"].append(i)
    for owner, view in views.items():
        for r in view["items"]:
            if r["kind"] == "FilledRegion":
                r["edges"] = sketches[owner, r["sketch_id"]]
                if not r["edges"]:
                    view["unsupported"].append(r["id"])
    return list(views.values())
