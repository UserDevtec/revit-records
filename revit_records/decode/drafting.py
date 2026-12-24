"""View-owned Revit 2026 drafting records, in model millimetres."""

from collections import defaultdict
import math
import re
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
        count = num(hatch, 119, "I")
        if count > 64:
            raise ValueError()
        j = 123 + 6 * count
        info["pattern"] = string(hatch, j)
        j += 28 + num(hatch, j, "I") * 2
        info["grids"] = []
        for _ in range(count):
            angle, u, w, shift, spacing, n = struct.unpack_from("<5dI", hatch, j)
            if n > 256 or spacing <= 0:
                raise ValueError()
            segments = struct.unpack_from("<%dd" % n, hatch, j + 44)
            info["grids"].append(
                dict(
                    angle=angle,
                    origin=[u * 304.8, w * 304.8],
                    shift=shift * 304.8,
                    spacing=spacing * 304.8,
                    segments=[x * 304.8 for x in segments],
                )
            )
            j += 44 + n * 8
    return info


def formatted(data):
    """Read the plain runs in the RichEdit paragraph, excluding the font table."""
    body = (
        data.split(b"\\pard", 1)[1]
        .split(b"\\par\r", 1)[0]
        .decode("cp1252", errors="replace")
    )
    state = 0
    stack = []
    text = []
    flags = []
    for token in re.finditer(
        r"\\([a-z]+)(-?\d+)? ?|\\'([a-fA-F0-9]{2})|\\([\\{}])|([^\r\n])", body
    ):
        word, arg, hexcode, literal, char = token.groups()
        if word in ("b", "i", "ul", "ulnone"):
            bit = {"b": 1, "i": 2, "ul": 4, "ulnone": 4}[word]
            state = state & ~bit if arg == "0" or word == "ulnone" else state | bit
            continue
        if word:
            if word == "tab":
                char = "\t"
            elif word in ("par", "line"):
                char = "\r"
            elif word == "u":
                raise ValueError()
            else:
                continue
        if char == "{":
            stack.append(state)
            continue
        if char == "}":
            if stack:
                state = stack.pop()
            continue
        text.append(
            bytes.fromhex(hexcode).decode("cp1252", errors="replace")
            if hexcode
            else literal or char
        )
        flags.append(state)
    return "".join(text), flags


def read_note(v, offset, records):
    has_text = num(v, offset + 67, "I")
    if has_text not in (0, 1):
        raise ValueError()
    j = offset + 83
    if has_text:
        text = string(v, offset + 71)
        j = offset + 103 + num(v, offset + 71, "I") * 2
    rtf = v.index(b"{\\rtf", j)
    raw = v[rtf : rtf + num(v, rtf - 4, "I")]
    if b"\\pard" not in raw:
        raise ValueError()
    try:
        rendered, runs = formatted(raw)
        if not has_text:
            text = rendered
        elif rendered != text:
            runs = []
    except ValueError:
        if not has_text:
            raise
        runs = []
    typ = num(v, j + 104)
    style = records.get(typ, b"")
    attrs = {}
    if style[:2] == b"\xdf\x10":
        font = records.get(num(style, 131), b"")
        if font[:2] == b"\x4c\x08":
            attrs.update(
                font=string(font, 119),
                height=num(font, 123 + num(font, 119, "I") * 2, "d") * 304.8,
            )
    end = rtf + num(v, rtf - 4, "I") + 23
    if len(v) - end not in (0, 105):
        raise ValueError()
    leaders = (
        [dict(end=point(v, end), elbow=point(v, end + 24))] if end < len(v) else []
    )
    return dict(
        text=text, at=point(v, j), type_id=typ, leaders=leaders, runs=runs, **attrs
    )


def valid(x):
    if isinstance(x, float):
        return abs(x) < 1e10
    if isinstance(x, list):
        return all(map(valid, x))
    if isinstance(x, dict):
        return all(map(valid, x.values()))
    return True


def decode(records, headers):
    from revit_records.decode.project_info import view as read_view

    views = {}
    for i, v in records.items():
        if v[:2] == b"\x77\x04":
            legend = read_view(v, "7704", i)
            if legend and legend.get("scale") and not legend.get("is_template"):
                views[i] = dict(id=i, name=legend["name"], scale=legend["scale"],
                                items=[], unsupported=[], kind="Legend")
            continue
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
    # The unassigned line style inherits the built-in Thin Lines subcategory.
    styles = {}
    default = None
    for ident, data in records.items():
        if data[:2] != b"\xcc\x08" or len(data) != 156:
            continue
        cat = num(data, 111)
        if cat == -2000042:
            name = "<Thin Lines>"
            default = ident
        else:
            category = records.get(cat, b"")
            if category[:2] != b"\xe1\x02":
                continue
            try:
                name = string(category, 131)
            except (ValueError, struct.error):
                continue
        weight = num(data, 147, "I")
        if 1 <= weight <= 16:
            styles[ident] = dict(style_id=ident, style=name, weight=weight)
    sketches = defaultdict(list)
    for i, v in records.items():
        tag = v[:2].hex()
        if tag not in ("de10", "ba03", "0808", "0c0a"):
            continue
        cat = headers.get(i, {}).get("category_id")
        if cat not in (-2000300, -2000045, -2000051, -2002000, -2000260, -2000261):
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
                row = dict(kind="TextNote", **read_note(v, offset, records))
            elif tag == "ba03":
                curve = edge(v)
                row = dict(kind="Detail" + curve["kind"], edge=curve)
                style = num(v, offset + 89 if offset == 42 else offset + 91)
                row.update(styles.get(default if style == -1 else style, {}))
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
                automatic = cat == -2000261
                if num(v, offset + 67, "I") != 2 or len(v) != (
                    1167 if automatic else 1147
                ):
                    raise ValueError()
                # Sloped geometry stores projected distances, not endpoint lengths.
                mm = num(v, offset + 139, "d") * 304.8
                if abs(mm - num(v, offset + 215, "d") * 304.8) > 0.001:
                    raise ValueError()
                ref = 979 if automatic else 967
                row = dict(
                    kind="LinearDimension",
                    automatic=automatic,
                    locked=bool(v[offset + 199]),
                    a=point(v, offset + 71),
                    b=point(v, offset + 95),
                    mm=mm,
                    refs=[num(v, ref), num(v, ref + 50)],
                    type_id=num(v, offset + 432),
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
