"""Read family construction records in a decoded local report."""

from html import escape
import csv, json, math, struct, sys, re
from revit_records.decode.parameters import definition, entries
from revit_records.geometry.primitives import markers, line
from pathlib import Path
from zipfile import ZipFile
from revit_records.decode.semantics import read_text
from revit_records.geometry.primitives import xyz

LINK_LABELS = {
    -1001801: "Extrusion end",
    -1001800: "Extrusion start",
    -1002107: "Material",
    -1006205: "Visible",
    -1155218: "Cuts Geometry",
    -1001364: "Offset from Host",
    -1001360: "Elevation from Level",
}


def plane(v, ident):
    j = v.find(struct.pack("<q", ident), 36, 64)
    if j < 4 or len(v) < j + 71 or v[j - 4 : j] != bytes.fromhex("01000000"):
        return
    if struct.unpack_from("<q", v, j + 32)[0] != -1:
        return
    anchor = j - 6
    name = read_text(v, anchor + 73)
    if name is None:
        return
    if len(v) < 105 or v[-73] not in (0, 1):
        return
    lo, y, hi, _ = struct.unpack_from("<4d", v, len(v) - 105)
    data = struct.unpack_from("<9d", v, len(v) - 72)
    o, u, w = data[:3], data[3:6], data[6:]
    if (
        not all(abs(t) < 1e6 for t in (*data, lo, y, hi))
        or not lo < hi
        or abs(math.hypot(*u) - 1) > 1e-6
        or abs(math.hypot(*w) - 1) > 1e-6
        or abs(sum(a * b for a, b in zip(u, w))) > 1e-6
    ):
        return

    def point(x):
        return xyz([a + x * b + y * c for a, b, c in zip(o, u, w)])

    return dict(
        id=ident,
        name=name or "Reference Plane",
        start=point(hi),
        end=point(lo),
        cut_vector=w,
    )


def records(folder):
    # A family may keep older generations in another partition.
    selected = {}
    if (folder / "revisions.csv").exists():
        with (folder / "revisions.csv").open(encoding="utf-8-sig") as file:
            for r in csv.DictReader(file):
                if r["kind"] == "102":
                    selected[r["id"]] = r["selected"]
    cache = {}
    with (folder / "records.csv").open(encoding="utf-8-sig") as file:
        for r in csv.DictReader(file):
            if r["group"] != "0" or r["kind"] != "102":
                continue
            if selected.get(r["id"], r["partition"]) != r["partition"]:
                continue
            f = folder / ("p" + r["partition"] + "_0_102.bin")
            if f not in cache:
                if f.exists():
                    cache[f] = f.read_bytes()
                else:
                    with ZipFile(folder / "raw-streams.zip") as archive:
                        cache[f] = archive.read(f.name)
            j = int(r["payload_offset"])
            yield int(r["id"]), cache[f][j : j + int(r["size"])]


def after_constraints(data, pos, defs, child=None):
    original = pos
    for _ in range(256):
        if pos == len(data):
            return pos
        if pos + 8 > len(data):
            break
        if struct.unpack_from("<q", data, pos)[0] in defs:
            return pos
        # A square root or grouped expression can start its child queue
        # with a binary operator instead of a parameter reference.
        if child == b"\x70\x02" and data[pos + 4 : pos + 8] == b"\xff" * 4:
            return pos
        count = struct.unpack_from("<I", data, pos)[0]
        if not 2 <= count <= 64 or pos + 12 + 21 * count > len(data):
            break
        for j in range(count):
            coeff, key, flags, mode = struct.unpack_from(
                "<dqib", data, pos + 4 + 21 * j
            )
            if (
                not math.isfinite(coeff)
                or not 0 < abs(coeff) < 1e6
                or key <= 0
                or flags not in (-1, -2, 0)
                or mode not in (0, 1)
            ):
                return original
        pos += 12 + 21 * count
    return original


def formulas(data, params, defs):
    """Read breadth-first formula nodes when every type uses the same expression."""
    roots = []
    for key, p in params.items():
        pos = data.find(struct.pack("<q", key))
        if pos < 22:
            continue
        tag = data[pos - 22 : pos - 16]
        if tag.hex() in (
            "ffffffff610c",
            "ffffffff6a0c",
            "ffffffff1a11",
            "ffffffff7002",
            "ffffffff7708",
            "ffffffff0c0b",
            "ffffffff0110",
        ):
            p["formula_present"] = True
            roots.append((pos, key, tag[-2:]))
    if not roots:
        return
    roots.sort()
    copies = 1 + len(params[roots[0][1]]["values"])
    if copies * len(roots) > 4096:
        return

    def parse(pos):
        inputs = {}
        operations = {}
        queue = [[tag] for _ in range(copies) for _, _, tag in roots]
        for node_index, node in enumerate(queue):
            if node_index == copies * len(roots) and node[0].hex() in ("610c", "7002"):
                # Some families serialize constraint rows between root
                # descriptors and child references. A row is a count,
                # 21-byte terms (coefficient, ID, flags), and a double.
                pos = after_constraints(data, pos, defs, node[0])
            if len(queue) > 32768 or pos + 8 > len(data):
                return
            tag = node[0].hex()
            if tag == "610c":
                key = struct.unpack_from("<q", data, pos)[0]
                inputs[id(node)] = [key]
                operations[id(node)] = [["ref", key]]
                pos += 8
                if key == -1001306:
                    node.append("Length")
                elif key in defs:
                    node.append(defs[key]["name"])
                else:
                    return
            elif tag == "0110":
                value = read_text(data, pos)
                if value is None:
                    return
                pos += 4 + len(value.encode("utf-16le"))
                node.append('"' + value + '"')
            elif tag == "0c0b":
                val = struct.unpack_from("<d", data, pos)[0]
                spec = read_text(data, pos + 8)
                if not math.isfinite(val) or not spec:
                    return
                pos += 12 + len(spec.encode("utf-16le"))
                if spec.startswith("autodesk.spec.aec:length-"):
                    text = format(val * 304.8, ".12g") + " mm"
                    if math.isfinite(val * 304.8):
                        operations[id(node)] = [["number", val * 304.8]]
                elif spec.startswith("autodesk.spec.aec:angle-"):
                    text = format(math.degrees(val), ".12g") + "\u00b0"
                    operations[id(node)] = [["number", val]]
                elif spec.startswith("autodesk.spec.aec:number-"):
                    text = format(val, ".15g")
                    operations[id(node)] = [["number", val]]
                else:
                    return
                node.append(text)
            elif tag in ("6a0c", "1a11"):
                if tag == "1a11":
                    if data[pos : pos + 4] != bytes.fromhex("01000000"):
                        return
                    pos += 4
                if data[pos : pos + 4] != b"\xff" * 4:
                    return
                node.extend(["()" if tag == "6a0c" else "-", [data[pos + 4 : pos + 6]]])
                queue.append(node[-1])
                pos += 6
            elif tag in ("7002", "7708"):
                op = struct.unpack_from("<I", data, pos)[0]
                pos += 4
                if tag == "7002":
                    name = {
                        1: "+",
                        2: "-",
                        3: "*",
                        4: "/",
                        5: "^",
                        6: "=",
                        7: ">",
                        8: "<",
                    }.get(op)
                    count = 2
                else:
                    name = {
                        1: "sin",
                        2: "cos",
                        3: "tan",
                        9: "sqrt",
                        19: "roundup",
                        10: "if",
                        11: "or",
                        12: "and",
                        13: "not",
                    }.get(op)
                    count = struct.unpack_from("<I", data, pos)[0]
                    pos += 4
                if not name or not 1 <= count <= 32:
                    return
                node.append(name)
                for _ in range(count):
                    if data[pos : pos + 4] != b"\xff" * 4:
                        return
                    node.append([data[pos + 4 : pos + 6]])
                    queue.append(node[-1])
                    pos += 6
            else:
                return
        if pos != len(data):
            return
        for node in reversed(queue):
            if len(node) == 2:
                continue
            children = [x[1] for x in node[2:]]
            # Keep numeric operators as bounded postfix data, never executable text.
            parts = [operations.get(id(child)) for child in node[2:]]
            if all(parts) and sum(map(len, parts)) < 256:
                op = "neg" if node[0].hex() == "1a11" else node[1]
                operations[id(node)] = [x for part in parts for x in part] + [
                    [op, len(parts)]
                ]
            inputs[id(node)] = list(
                dict.fromkeys(
                    k for child in node[2:] for k in inputs.get(id(child), ())
                )
            )
            if node[0].hex() == "6a0c":
                node[1] = "(" + children[0] + ")"
            elif node[0].hex() == "1a11":
                node[1] = "-" + children[0]
            elif node[0].hex() == "7002":
                node[1] = (" " + node[1] + " ").join(children)
            else:
                node[1] = node[1] + "(" + ", ".join(children) + ")"

        def result(n):
            return n[1], inputs.get(id(n), []), operations.get(id(n))

        results = [result(n) for n in queue[: len(roots)]]
        if all(
            result(n) == results[i % len(roots)]
            for i, n in enumerate(queue[: copies * len(roots)])
        ):
            return results

    # Direct references have no child descriptors. Accept only repeated
    # identical queues followed by a fully validated constraint suffix.
    if all(tag.hex() == "610c" for _, _, tag in roots):
        size = len(roots) * 8
        if copies < 2:
            return
        candidates = set()
        for key in defs:
            for hit in re.compile(re.escape(struct.pack("<q", key))).finditer(
                data, roots[-1][0] + 8
            ):
                start = hit.start()
                end = start + size * copies
                if (
                    end > len(data)
                    or data[start:end] != data[start : start + size] * copies
                ):
                    continue
                ids = struct.unpack_from(f"<{len(roots)}q", data, start)
                if all(k in defs for k in ids) and after_constraints(
                    data, end, defs
                ) == len(data):
                    candidates.add(ids)
        if len(candidates) == 1:
            for (_, key, _), ref in zip(roots, candidates.pop()):
                params[key]["formula"] = defs[ref]["name"]
                params[key]["inputs"] = [ref]
                params[key]["calculation"] = [["ref", ref]]
        return
    # Unary NOT can have constraint records before its trailing references.
    if len(roots) == 1 and roots[0][2].hex() == "7708":
        pattern = struct.pack("<II", 13, 1) + bytes.fromhex("ffffffff610c")
        if pattern * copies in data and len(data) >= 8 * copies:
            key = struct.unpack_from("<q", data, len(data) - 8)[0]
            if key in defs and data.endswith(struct.pack("<q", key) * copies):
                params[roots[0][1]]["formula"] = "not(" + defs[key]["name"] + ")"
                params[roots[0][1]]["inputs"] = [key]
                params[roots[0][1]]["calculation"] = [["ref", key], ["not", 1]]
                return
    # Literal-only queues store repeated double + counted Forge spec pairs.
    if all(t.hex() == "0c0b" for _, _, t in roots):
        end = len(data)
        for _ in range(copies * len(roots)):
            spec = data.rfind(
                "autodesk.spec.".encode("utf-16le"), max(0, end - 256), end
            )
            if spec < 12:
                return
            end = spec - 12
        values = parse(end)
        if values:
            for (_, key, _), value in zip(roots, values):
                (
                    params[key]["formula"],
                    params[key]["inputs"],
                    params[key]["calculation"],
                ) = value
        return
    # Match the leading operator and the first child descriptor.
    skip = 0
    for _, _, tag in roots:
        kind = tag.hex()
        if kind == "610c":
            skip += 8
        elif kind == "0c0b":
            skip += 72
        else:
            skip += {"7708": 8, "7002": 4, "1a11": 4, "6a0c": 0}.get(kind, 0)
            break
    pattern = re.compile(
        rb"\xff{4}(?:\x61\x0c|\x0c\x0b|\x70\x02|\x77\x08|\x6a\x0c|\x1a\x11)"
    )
    attempt = 0
    for hit in pattern.finditer(data, roots[-1][0] + 8):
        if kind in ("7002", "7708", "1a11"):
            n = 8 if kind == "7708" else 4
            if not 1 <= struct.unpack_from("<I", data, hit.start() - n)[0] <= 64:
                continue
        attempt += 1
        if attempt > 128:
            break
        if hit.start() < skip:
            continue
        values = parse(hit.start() - skip)
        if values:
            for (_, key, _), value in zip(roots, values):
                (
                    params[key]["formula"],
                    params[key]["inputs"],
                    params[key]["calculation"],
                ) = value
            return


def display_formula(expression, units):
    """Match the observed millimetre display in families with whole-mm units."""
    if not expression or not units:
        return expression
    for fmt in units["formats"]:
        if (
            fmt["spec"].startswith("autodesk.spec.aec:length-")
            and fmt["unit"].startswith("autodesk.unit.unit:millimeters-")
            and fmt["accuracy"] == 1
            and fmt["rounding"] == 0
        ):
            # Preserve text constants and identifiers containing numbers.
            return re.sub(
                r'"[^"]*"|(?<![\w.])\d+\.\d+ mm\b',
                lambda m: (
                    m[0]
                    if m[0].startswith('"')
                    else format(float(m[0][:-3]), ".1f").removesuffix(".0") + " mm"
                ),
                expression,
            )
    return expression


DIMENSIONS = {
    "ae00": "Constraint",
    "0c0a": "Linear",
    "360d": "Radial",
    "9601": "Angular",
}


def dimension(v, ident, tags):
    """Decode a family dimension with a counted, ordered reference chain."""
    from revit_records.decode.family_styles import dimension_type

    tag = v[:2].hex()
    h = v.find(struct.pack("<q", ident), 36, 60)
    if tag not in DIMENSIONS or h < 0 or len(v) < h + 71:
        return
    count = struct.unpack_from("<I", v, h + 67)[0]
    if not 1 <= count <= 4096:
        return
    # Each witness contributes a point. Each additional span adds 148 bytes.
    label = h + 139 + 24 * count
    spans = max(1, count - 1)
    if label + 148 * (spans - 1) + 36 > len(v):
        return
    style = dimension_type(v, tags)
    if style is None and tag == "360d" and h + 428 <= len(v):
        # A radial dimension may have another element ID after the type.
        key = struct.unpack_from("<q", v, h + 408)[0]
        if tags.get(key) == "be00":
            style = key
    if style is None:
        return
    result = dict(id=ident, type_id=style, kind=DIMENSIONS[tag])
    owner, parent, view = struct.unpack_from("<qqq", v, h + 16)
    result["family_id"] = owner
    if tags.get(parent) == "de05":
        result["parent_id"] = parent
    if view > 0 and view in tags:
        result["view_id"] = view
    refs = []
    for m in re.compile(rb"(?=(.{4}\x00{4})\xff{16})", re.S).finditer(v, h + 280):
        key = struct.unpack("<q", m[1])[0]
        if key > 0 and key in tags:
            refs.append((m.start(), key))
    if len(refs) == count and all(b[0] - a[0] == 50 for a, b in zip(refs, refs[1:])):
        result["references"] = [key for _, key in refs]
    segments = []
    for j in range(spans):
        offset = label + 148 * j
        key = struct.unpack_from("<q", v, offset)[0]
        lock = v[offset + 12]
        value = struct.unpack_from("<d", v, offset + 28)[0]
        part = {}
        if lock in (0, 1, 2):
            part["locked"] = lock == 1
        if key == -1 or tags.get(key) in ("500c", "4f0c"):
            part["label_id"] = key
        elif key == -1001306:
            part.update(builtin_label_id=key, label_id=-1)
        if tag != "ae00" and math.isfinite(value) and abs(value) < 1e8:
            part["value"] = value
            if tag == "9601":
                part["degrees"] = round(math.degrees(value), 6)
            else:
                part["value_mm"] = round(value * 304.8, 4)
        segments.append(part)
    if spans == 1:
        result.update(segments[0])
    else:
        result["segments"] = segments
        if all(s.get("label_id") == -1 for s in segments):
            result["label_id"] = -1
    return result


def resolve_values(folder, params):
    """Keep the original numeric IDs alongside their local material/type names."""
    ids = {
        v["value"]
        for p in params.values()
        if p["storage"] == "ElementId"
        for v in p["values"]
        if v["value"] > 0
    }
    if not ids:
        return
    names = {}
    path = folder / "materials.json"
    if path.exists():
        for mat in json.loads(path.read_text(encoding="utf8")):
            if mat["id"] in ids:
                names[mat["id"]] = dict(target_name=mat["name"])
    path = folder / "builtin_values.csv"
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as file:
            for r in csv.DictReader(file):
                key = int(r["owner_id"])
                if key not in ids:
                    continue
                field = {"-1002001": "target_name", "-1002002": "target_family"}.get(
                    r["parameter_id"]
                )
                if field and r["value_internal"]:
                    names.setdefault(key, {})[field] = r["value_internal"]
    for p in params.values():
        if p["storage"] == "ElementId":
            for v in p["values"]:
                v.update(names.get(v["value"], {}))


def linear_array(v, ident, raw, tags, params):
    """Read single-instance group members in array order, including both ends."""
    h = v.find(struct.pack("<q", ident), 36, 60)
    if h < 0 or h + 127 > len(v):
        return
    count, n, first, m = struct.unpack_from("<qIqI", v, h + 67)
    if n != 1 or not 1 <= m <= 256 or params.get(count, {}).get("storage") != "Integer":
        return
    offset = h + 91
    if offset + 8 * m + 28 > len(v):
        return
    groups = (first,) + struct.unpack_from(f"<{m}q", v, offset)
    nd, *dims = struct.unpack_from("<I3q", v, offset + 8 * m)
    if nd != 3 or not all(tags.get(k) == "0c0a" for k in dims):
        return
    seeds = []
    for key in groups:
        group = raw.get(key, b"")
        if tags.get(key) != "d305" or len(group) < 16:
            return
        size, member, suffix = struct.unpack("<IqI", group[-16:])
        if size != 1 or suffix or tags.get(member) != "c507":
            return
        seeds.append(member)
    if len(set(seeds)) == len(seeds):
        item = dict(id=ident, count_id=count, seeds=seeds[:2], dimension_ids=dims)
        if m > 1:
            item["members"] = seeds
        return item


def combination(v, tags):
    """Single positive extrusion followed by the list of cutting extrusions."""
    groups = []
    pos = 111
    for _ in range(2):
        if pos + 4 > len(v):
            return
        count = struct.unpack_from("<I", v, pos)[0]
        pos += 4
        if not 0 < count <= 128 or pos + count * 8 > len(v):
            return
        ids = struct.unpack_from(f"<{count}q", v, pos)
        if any(tags.get(k) != "9006" for k in ids):
            return
        groups.append(ids)
        pos += count * 8
    if len(groups[0]) == 1 and groups[0][0] not in groups[1]:
        return dict(solid=groups[0][0], cutters=list(groups[1]))


def section_loops(v, axis=2):
    """Project connected line and arc edges into an axis-aligned sketch plane."""
    from revit_records.geometry.primitives import wall_path

    positions = markers(v)
    if not 2 <= len(positions) <= 128:
        return
    loops, loop = [], []
    previous = None
    for n, pos in enumerate(positions):
        size = positions[n + 1] - pos if n + 1 < len(positions) else None
        if size not in (84, 117, None):
            return
        # The edge index replaces the primitive tag in this array.
        order = [k for k in range(3) if k != axis] + [axis]
        payload = v[pos : pos + 100]
        if axis != 2 and size != 84 and len(payload) == 100:
            data = list(struct.unpack_from("<12d", payload, 4))
            for start in (2, 5, 9):
                data[start:start+3] = [data[start+k] for k in order]
            for j in (4, 7):
                if abs(data[j]) < 1e-10:
                    data[j] = 0.0
            payload = payload[:4] + struct.pack("<12d", *data)
        arc = size != 84 and wall_path(b"\x01" + bytes(7) + payload, True)
        edge = arc or (size != 117 and line(v, pos))
        if not edge:
            return
        a, b = edge["start_mm"], edge["end_mm"]
        if not arc and axis != 2:
            a, b = ([p[k] for k in order] for p in (a, b))
        if a[2] or b[2] or (previous and math.dist(previous, a) > 0.003):
            return
        piece = dict(at=a[:2])
        if arc:
            piece.update(center=arc["center_mm"][:2], radius=arc["radius_mm"],
                         sweep=arc["sweep_rad"])
        loop.append(piece)
        previous = b
        if math.dist(loop[0]["at"], b[:2]) < 0.003:
            if len(loop) < 2:
                return
            loops.append(loop)
            loop, previous = [], None
    if not loop:
        return loops


def construction(result, raw, tags):
    """Recover the sketch scope of radial constraints, including hidden operands."""
    if not result["dimensions"]:
        return
    combinations = {}
    sections = {}
    for key, v in raw.items():
        if tags[key] == "bc07":
            item = combination(v, tags)
            if item:
                combinations[key] = item
        if tags[key] != "4311" or len(v) < 119:
            continue
        owner = struct.unpack_from("<q", v, 111)[0]
        if tags.get(owner) != "9006" or struct.pack("<q", key) not in raw[owner]:
            continue
        for axis in (2, 0, 1):
            loops = section_loops(raw[owner], axis)
            if loops:
                break
        if not loops:
            continue
        curves = sorted({
            q for hit in re.finditer(rb"(?=(....\x00{4}))", v[119:], re.S)
            if tags.get(q := struct.unpack("<q", hit[1])[0]) == "ba03"
            and struct.pack("<q", key) in raw[q]
        })
        if curves:
            offsets = []
            for pid in (-1001800, -1001801):
                j = raw[owner].find(struct.pack("<q", pid), 100, 650)
                if j < 0:
                    break
                value = struct.unpack_from("<d", raw[owner], j - 8)[0]
                if not abs(value) < 1e5:
                    break
                offsets.append(round(value * 304.8, 3))
            if len(offsets) == 2:
                sections[owner] = dict(loops=loops, curves=curves, span=sorted(offsets))
                if axis != 2:
                    sections[owner]["axis"] = axis
                    for loop in loops:
                        for n, edge in enumerate(loop):
                            if "radius" in edge:
                                continue
                            ends = [edge["at"], loop[(n+1) % len(loop)]["at"]]
                            for curve in curves:
                                positions = markers(raw[curve])
                                if len(positions) != 1:
                                    continue
                                path = line(raw[curve], positions[0])
                                if not path:
                                    continue
                                pair = [[p[j] for j in range(3) if j != axis]
                                        for p in (path["start_mm"], path["end_mm"])]
                                if pair == ends or pair[::-1] == ends:
                                    edge["curve"] = curve
                                    break
    if sections:
        result["sections"] = sections
    if combinations:
        result["combinations"] = combinations



def decode(folder):
    result = dict(planes=[], lines=[], parameters=[], dimensions=[])
    with (folder / "metadata.csv").open(encoding="utf-8-sig") as file:
        categories = {int(r["id"]): r["category_id"] for r in csv.DictReader(file)}
    raw = {}
    tags = {}
    hosts = {"9006", "c507", "bc07", "e607", "6e08"}
    units = None
    owner = None
    for i, v in records(folder):
        tag = v[:2].hex()
        tags[i] = tag
        if tag == "1e11":
            from revit_records.decode.settings import project_units

            units = project_units(v)
        if (
            tag in hosts
            or tag in DIMENSIONS
            or tag in ("af07", "500c", "4f0c", "990c", "d305", "4311", "ba03", "5d0f")
        ):
            raw[i] = v
        if tag == "750e":
            item = plane(v, i)
            if item:
                result["planes"].append(item)
                j = v.find(struct.pack("<q", i), 36, 64)
                owner = struct.unpack_from("<q", v, j + 16)[0]
        if tag == "ba03" and categories.get(i) == "-2000083":
            paths = [line(v, j) for j in markers(v)]
            if len(paths) == 1 and paths[0]:
                result["lines"].append(
                    dict(id=i, start=paths[0]["start_mm"], end=paths[0]["end_mm"])
                )
    if owner not in raw or raw[owner][:2].hex() != "af07":
        return result
    result["family_id"] = owner
    for i, v in raw.items():
        if tags[i] in DIMENSIONS:
            row = dimension(v, i, tags)
            if row:
                group = "dimensions"
                if row["family_id"] != owner or "parent_id" in row:
                    group = "internal_dimensions"
                    label = row.get("label_id")
                    if tags.get(label) in ("500c", "4f0c"):
                        row["label_name"] = (definition(raw[label]) or {}).get("name")
                result.setdefault(group, []).append(row)
    defs = {}
    for i, v in raw.items():
        if v[:2].hex() not in ("500c", "4f0c"):
            continue
        j = v.find(struct.pack("<q", i), 34, 66)
        if j < 0 or j + 24 > len(v) or struct.unpack_from("<q", v, j + 16)[0] != owner:
            continue
        spec = definition(v)
        if spec:
            description = read_text(v, j + 67)
            if description:
                spec["description"] = description
            defs[i] = spec
    data = raw[owner]
    names = set()
    if (folder / "parameters.csv").exists():
        with (folder / "parameters.csv").open(encoding="utf-8-sig") as file:
            names = {r["type"] for r in csv.DictReader(file) if r["type"]}
    # Some templates keep a whitespace-only type omitted by PartAtom.
    for m in re.finditer(rb"(?:\x20\x00){1,32}", data):
        if (
            m.start() >= 4
            and struct.unpack_from("<I", data, m.start() - 4)[0] == len(m[0]) // 2
        ):
            names.add(m[0].decode("utf-16le"))
    params = {}
    slots = dict(defs)
    if any(d.get("builtin_label_id") == -1001306 for d in result["dimensions"]):
        slots[-1001306] = dict(name="Length", storage="Double", spec="autodesk.spec.aec:length-2.0.0")
    for name in sorted(names):
        text = name.encode("utf-16le")
        for hit in re.finditer(
            re.escape(struct.pack("<I", len(text) // 2) + text), data
        ):
            values = entries(data, hit.end(), slots)
            if not values:
                continue
            for slot in values:
                key = slot["id"]
                param = params.setdefault(
                    key,
                    dict(
                        id=key,
                        name=slot["name"],
                        instance=slot["instance_slot"],
                        storage=slot["storage"],
                        group=slot.get("group"),
                        spec=slot.get("spec"),
                        formula=None,
                        links=[],
                        values=[],
                    ),
                )
                item = dict(type=name, value=slot["value"])
                for field in (
                    "data_type",
                    "family_category_id",
                    "shared",
                    "guid",
                    "visible",
                    "description",
                    "reporting",
                    "hide_when_empty",
                    "user_modifiable",
                ):
                    if field in slot:
                        param[field] = slot[field]
                if "value_mm" in slot:
                    item["value_mm"] = slot["value_mm"]
                if (slot.get("spec") or "").startswith("autodesk.spec.aec:angle-"):
                    item["degrees"] = round(math.degrees(slot["value"]), 6)
                if slot.get("data_type") == "autodesk.spec:spec.bool-1.0.0" and slot[
                    "value"
                ] in (0, 1):
                    item["boolean"] = bool(slot["value"])
                param["values"].append(item)
            break
    if -1001306 in params:
        result["builtin_controls"] = [params.pop(-1001306)]
    resolve_values(folder, params)
    # Built-in Length can itself have a formula. Its root participates in
    # the same breadth-first queue as the user-defined parameters.
    formula_params = params.copy()
    formula_params.update((p["id"], p) for p in result.get("builtin_controls", []))
    formulas(data, formula_params, slots)
    for p in formula_params.values():
        for key in p.get("inputs", []):
            if key in formula_params:
                formula_params[key].setdefault("used_by", []).append(p["id"])
    for dim in result["dimensions"]:
        for part in dim.get("segments", [dim]):
            key = part.get("label_id")
            if key in params:
                ids = params[key].setdefault("dimension_ids", [])
                if dim["id"] not in ids:
                    ids.append(dim["id"])
    if units:
        result["units"] = units
        for param in params.values():
            expression = param["formula"]
            shown = display_formula(expression, units)
            if shown != expression:
                param["formula"] = shown
                param["formula_unrounded"] = expression
    for i, v in raw.items():
        if v[:2].hex() not in hosts:
            continue
        for m in re.finditer(rb"(?=(....\x00{4}.{8})\xff{4}\x00)", v, re.S):
            source, target = struct.unpack("<qq", m[1])
            if source in params and (
                raw.get(target, b"")[:2].hex() in ("500c", "4f0c")
                or -3000000 < target < -1000000
            ):
                params[source]["links"].append(dict(owner=i, id=target))
    for param in params.values():
        for link in param["links"]:
            if link["id"] in raw:
                target = definition(raw[link["id"]])
                if target:
                    link["target_name"] = target["name"]
            elif link["id"] in LINK_LABELS:
                link["target_name"] = LINK_LABELS[link["id"]]
    # Family type selectors are followed by an invalid parameter ID, unlike
    # ordinary associated parameters. Keep these out of the association count.
    for ident, record in raw.items():
        if tags[ident] == "990c":
            array = linear_array(record, ident, raw, tags, params)
            if array:
                result.setdefault("linear_arrays", []).append(array)
        if tags[ident] != "c507":
            continue
        # A work-plane based instance points at a sketch plane, which can
        # itself be hosted by a bound reference line.
        if result["lines"] and len(record) >= 147:
            work_plane = struct.unpack_from("<q", record, 139)[0]
            if tags.get(work_plane) == "5d0f" and len(raw[work_plane]) >= 146:
                host = struct.unpack_from("<q", raw[work_plane], 138)[0]
                if any(l["id"] == host for l in result["lines"]):
                    result.setdefault("line_hosts", {})[ident] = host
        selectors = set()
        for hit in re.finditer(rb"(?=(....\x00{4})\xff{12}\x01)", record, re.S):
            key = struct.unpack("<q", hit[1])[0]
            if params.get(key, {}).get("family_category_id"):
                selectors.add(key)
        if len(selectors) == 1:
            result.setdefault("type_selectors", {})[ident] = selectors.pop()
    result["parameters"] = list(params.values())
    construction(result, raw, tags)
    return result


def line_symbols(result, caches, *, all_hosts=False):
    """Keep local surfaces for alternate symbols, including empty containers."""
    selectors = result.get("type_selectors", {})
    ids = set(selectors.values()) if all_hosts else {
        selectors[k] for k in result.get("line_hosts", {}) if k in selectors}
    symbols = {v["value"] for p in result["parameters"] if p["id"] in ids
               for v in p["values"] if v["value"] in caches}
    return cached_meshes(symbols, caches, all_hosts)


def cached_meshes(symbols, caches, all_hosts):
    from revit_records.geometry.surface import recover_symbol, surface_mesh, symbol_solids

    meshes = {}
    total = 0
    for symbol in sorted(symbols)[:64]:
        data = caches[symbol]
        if all_hosts:
            tags = {tag for tag, _ in symbol_solids(data)}
            if b"\x04\x80" in tags and tags <= {b"\x04\x80", b"\xe4\x80"}:
                # All direct solids are hidden. Shared descendants can still draw.
                meshes[symbol] = [[], []]
                continue
        faces = surface_mesh(data, family_symbol=True)
        repair = recover_symbol(data, faces)
        if repair:
            faces = repair[0]
        vertices, polygons = {}, []
        for component in faces:
            for face in component:
                indices = list(dict.fromkeys(
                    vertices.setdefault(tuple(round(v, 5) for v in p), len(vertices))
                    for p in face
                ))
                if len(indices) >= 3:
                    polygons.append(indices)
        total += len(vertices)
        if total > 250000:
            break
        if polygons:
            meshes[symbol] = [list(vertices), polygons]
    return meshes


def nested_placements(data):
    """Rigid local frames preceding a nested family symbol ID."""
    for match in re.finditer(b"\x0b\x0c" + bytes(16), data):
        pos = match.end()
        if pos + 106 > len(data) or data[pos+104:pos+106] != b"\x3e\xe0":
            continue
        *values, symbol = struct.unpack_from("<12dq", data, pos)
        if symbol <= 0 or not all(math.isfinite(x) for x in values):
            continue
        axes = [values[i:i+3] for i in range(0, 9, 3)]
        if any(abs(sum(x*y for x, y in zip(a, b)) - int(i == j)) > 1e-6
               for i, a in enumerate(axes) for j, b in enumerate(axes)):
            continue
        origin = [x*304.8 for x in values[9:]]
        if max(map(abs, origin)) < 1e8:
            yield {"id": symbol, "basis": list(zip(*axes)), "origin": origin}


def nested_variants(folder, result, caches):
    """Decode shared placements present only in an alternate container."""
    meshes = result["line_symbols"]
    empty = [k for k, mesh in meshes.items() if not mesh[0]]
    plates = any(l.get("target_name") == "TP nummer"
                 for p in result["parameters"] for l in p["links"])
    if not empty and not plates:
        return
    symbols = {k: v for k, v in records(folder) if v[:2] == b"\xe6\x07" and k in caches}
    def name(k):
        record = symbols[k]
        pos = record.find(b"\xe8\x07")
        return (read_text(record, pos + 2) if pos >= 0 else None) or str(k)

    extra = set()
    tree = {}
    def children(k):
        return [r for r in nested_placements(symbols.get(k, b"")) if r["id"] in symbols]

    for p in result["parameters"]:
        options = {v["value"] for v in p["values"] if v["value"] in meshes}
        for k in options.intersection(empty):
            # Existing shared occurrences are already drawn by the document.
            others = [children(q) for q in options if q != k and meshes[q][0]]
            if not others:
                continue
            for placement in children(k):
                if any(placement in siblings for siblings in others):
                    continue
                q = placement["id"]
                placement["children"] = children(q)
                tree.setdefault(k, []).append(placement)
                extra.add(q)
                extra.update(c["id"] for c in placement["children"])
    choices = {}
    if plates:
        # Dutch numbered support-plate convention. Require a unique symbol
        # for each recognized profile, never infer by record ordering.
        for number, token in [(2, "vs"), (3, "rond"), (4, "it"), (5, "ut")]:
            matches = [k for k in symbols if "staalplaat " + token in name(k).lower()]
            if len(matches) == 1:
                k = matches[0]
                choices[number] = {"id": k, "name": name(k), "sign": -1 if token == "ut" else 1}
                extra.add(k)
    if not extra:
        return
    decoded = cached_meshes(extra, caches, True)
    if choices:
        result["support_plates"] = {
            n: dict(row, mesh=decoded[row["id"]]) for n, row in choices.items()
            if row["id"] in decoded and decoded[row["id"]][0]}
    if tree:
        result["symbol_children"] = tree
        result["child_symbols"] = {
            k: {"name": name(k), "mesh": mesh} for k, mesh in decoded.items() if mesh[0]}


def write(folder, symbol_rows=None, caches=None):
    result = decode(folder)
    if caches and result.get("type_selectors"):
        result["line_symbols"] = line_symbols(result, caches, all_hosts=True)
        nested_variants(folder, result, caches)
    if symbol_rows and result.get("type_selectors"):
        selectors = set(result["type_selectors"].values())
        ids = {
            v["value"]
            for p in result["parameters"]
            if p["id"] in selectors
            for v in p["values"]
            if v["value"] in symbol_rows
        }
        result["nested_lengths"] = {
            key: {p["id"]: p["value_mm"] for p in symbol_rows[key] if "value_mm" in p}
            for key in sorted(ids)
        }
    (folder / "family_structure.json").write_text(
        json.dumps(result, indent=2), encoding="utf8"
    )


if __name__ == "__main__":
    write(Path(sys.argv[1]))


def panel(data):
    def safe(x):
        return escape(str(x))

    def table(labels, rows):
        return (
            "<table><thead><tr>"
            + "".join("<th>" + label + "</th>" for label in labels)
            + "</tr></thead><tbody>"
            + "".join(
                "<tr>" + "".join("<td>" + cell + "</td>" for cell in row) + "</tr>"
                for row in rows
            )
            + "</tbody></table>"
        )

    params = []
    for p in data["parameters"]:
        vals = []
        for item in p["values"]:
            value = (
                str(item["value_mm"]) + " mm"
                if "value_mm" in item
                else str(item["value"])
            )
            vals.append(
                safe(item["type"].strip() or "(blank)") + " &nbsp; " + safe(value)
            )
        links = [
            safe(l["owner"])
            + " &rarr; "
            + safe(l.get("target_name", l["id"]))
            + " ("
            + safe(l["id"])
            + ")"
            for l in p["links"]
        ]
        formula = p["formula"] or (
            "Unsupported expression" if p.get("formula_present") else "—"
        )
        params.append(
            [
                safe(p["name"]) + " #" + str(p["id"]),
                "Instance" if p["instance"] else "Type",
                safe(formula),
                "<br>".join(vals),
                "<br>".join(links) or "No link found",
            ]
        )
    refs = []
    for group in ("planes", "lines"):
        for r in data[group]:
            refs.append(
                [
                    "Plane" if group == "planes" else "Line",
                    safe(r.get("name", "")) + " #" + str(r["id"]),
                    safe(r["start"]),
                    safe(r["end"]),
                ]
            )
    return (
        """<style>.family{background:white;margin:14px 18px 0;padding:12px 18px;border:1px solid #d6e0e3;border-radius:10px;overflow:auto}.family summary{font-weight:650;color:#0c695e;cursor:pointer}.family table{border-collapse:collapse;width:100%;margin:12px 0;font-size:13px;text-align:left}.family td,.family th{border-bottom:1px solid #e4eced;padding:8px}.family th{background:#edf5f5}.family td:first-child{font-weight:600}</style><details class="family"><summary>Family structure &nbsp; · &nbsp; """
        + str(len(params))
        + " parameters &nbsp; · &nbsp; "
        + str(len(refs))
        + " references</summary>"
        + table(
            ["Parameter", "Scope", "Formula", "Values by type", "Owner and target"],
            params,
        )
        + table(["Reference", "Name and ID", "Start XYZ (mm)", "End XYZ (mm)"], refs)
        + "<p>Only recognized records are shown. An empty link does not prove a parameter is unused. Values without units are raw.</p></details>"
    )
