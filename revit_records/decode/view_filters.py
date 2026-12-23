"""Revit 2026 view filter definitions and sparse per-view override tables."""

import math
import struct
from collections import deque
from revit_records.decode.semantics import read_text

STRINGS = {0x823: "BeginsWith", 0x825: "Contains", 0x826: "EndsWith", 0x827: "Equals"}
NUMBERS = {
    0x81E: "Greater",
    0x81C: "Equals",
    0x81F: "GreaterOrEqual",
    0x820: "Less",
    0x821: "LessOrEqual",
}
LOGIC = {0xA22: "LogicalAndFilter", 0xA23: "LogicalOrFilter"}


class Cursor:
    def __init__(self, data, pos):
        self.data, self.pos = data, pos

    def get(self, fmt):
        result = struct.unpack_from("<" + fmt, self.data, self.pos)
        self.pos += struct.calcsize("<" + fmt)
        return result[0] if len(result) == 1 else result

    def count(self):
        n = self.get("I")
        if n > 10000:
            raise ValueError("Unsupported table size")
        return range(n)

    def text(self):
        s = read_text(self.data, self.pos)
        if s is None:
            raise ValueError("Invalid text")
        self.pos += 4 + len(s.encode("utf-16le"))
        return s

    def tag(self):
        if self.get("i") != -1:
            raise ValueError("Missing record marker")
        return self.get("H")


def definition(key, v):
    c = Cursor(v, 105)
    row = dict(id=key, name=c.text())
    if v[:2].hex() == "2a0f":
        row["selection"] = [c.get("q") for _ in c.count()]
    else:
        if c.tag() != 0x810:
            raise ValueError("Filter header")
        tag = c.tag()
        c.get("q")
        row["categories"] = [c.get("q") for _ in c.count()]
        row["tree"] = {}
        # Rule descriptors and their parameter providers are serialized breadth first.
        queue = deque([(tag, row["tree"], 0)])
        while queue:
            tag, node, depth = queue.popleft()
            if depth > 32:
                raise ValueError("Filter nesting")
            if tag in LOGIC or tag == 0x5EF:
                if c.get("B") or (tag == 0x5EF and c.get("B")):
                    raise ValueError("Unsupported predicate")
                children = []
                for _ in c.count():
                    child = {}
                    children.append(child)
                    queue.append((c.tag(), child, depth + 1))
                if not children:
                    raise ValueError("Empty filter")
                if tag in LOGIC:
                    node.update(op=LOGIC[tag], children=children)
                else:
                    node["rules"] = children
            elif tag == 0x81B:
                node["inverse"] = {}
                queue.append((c.tag(), node["inverse"], depth + 1))
            elif tag in (0x82C, 0x813):
                if c.tag() != 0xC64:
                    raise ValueError("Unknown provider")
                op = c.tag()
                if tag == 0x82C:
                    node.update(op="FilterString" + STRINGS[op], value=c.text())
                else:
                    epsilon, value = c.get("dd")
                    if not (
                        math.isfinite(value) and math.isfinite(epsilon) and epsilon >= 0
                    ):
                        raise ValueError("Invalid number")
                    node.update(
                        op="FilterNumeric" + NUMBERS[op], epsilon=epsilon, value=value
                    )
                queue.append((0xC64, node, depth + 1))
            elif tag == 0xC64:
                node["parameter"] = c.get("q")
                c.get("I")
            else:
                raise ValueError("Unknown filter type")
    if c.pos != len(v):
        raise ValueError("Unparsed rule data")
    return row


def evaluate(node, item):
    if "inverse" in node:
        result = evaluate(node["inverse"], item)
        return None if result is None else not result
    if "rules" in node or "children" in node:
        values = [evaluate(n, item) for n in node.get("rules", node.get("children"))]
        if node.get("op") == "LogicalOrFilter":
            return True if True in values else None if None in values else False
        return False if False in values else None if None in values else True
    param = node["parameter"]
    field = {-1001203: "mark", -1010106: "comments", -1001108: "base_offset_mm"}.get(
        param
    )
    actual = item.get(field)
    target = node["value"]
    op = node["op"]
    if isinstance(actual, str) and isinstance(target, str):
        a, b = actual.casefold(), target.casefold()
        return {
            "FilterStringBeginsWith": a.startswith(b),
            "FilterStringContains": b in a,
            "FilterStringEndsWith": a.endswith(b),
            "FilterStringEquals": a == b,
        }.get(op)
    if param == -1001108 and isinstance(actual, (int, float)) and "epsilon" in node:
        delta = actual / 304.8 - target
        e = node["epsilon"]
        return {
            "FilterNumericGreater": delta > e,
            "FilterNumericLess": delta < -e,
            "FilterNumericLessOrEqual": delta <= e,
            "FilterNumericGreaterOrEqual": delta >= -e,
            "FilterNumericEquals": abs(delta) <= e,
        }.get(op)
    return None


def definitions(records, items):
    result = []
    for key, v in records.items():
        if v[:2].hex() not in ("620c", "2a0f"):
            continue
        try:
            row = definition(key, v)
        except (ValueError, KeyError, struct.error):
            result.append(dict(id=key, name=read_text(v, 105), unsupported=True))
            continue
        if "selection" in row:
            row["matches"] = row["selection"]
        else:
            matches = []
            unknown = 0
            for item in items:
                if item.get("category_id") not in row["categories"]:
                    continue
                match = evaluate(row["tree"], item)
                if match is None:
                    unknown += 1
                elif match:
                    matches.append(item["id"])
            row.update(matches=matches, unresolved=unknown)
        result.append(row)
    return result


def graphics_header(v, pos):
    c = Cursor(v, pos)
    links = [c.get("qi") for _ in c.count()]
    styles = c.count()
    if any(c.tag() != 0x8A for _ in styles) or any(
        not 0 <= i < len(styles) for _, i in links
    ):
        raise ValueError("Invalid override indices")
    if c.get("q") != 0:
        raise ValueError("Unknown override map")
    filters = c.count()
    if any(c.tag() != 0x819 for _ in filters):
        raise ValueError("Invalid filter references")
    return c.pos + 5, links, len(styles), len(filters)


def descriptors(v, n):
    # The descriptor table ends where the named rendering options begin.
    end = v.find("lightAndMaterialAccuracy".encode("utf-16le")) - 4
    if end < 69 * n or n > 2048:
        raise ValueError("Unsupported style count")
    kinds = (
        0x8B6,
        0x8B6,
        0x8AF,
        0x8AF,
        0x8CA,
        0x8CA,
        *([0x8A4] * 4),
        *([0x8A3] * 4),
        0x8CE,
    )
    sizes = {0x8B6: 4, 0x8AF: 8, 0x8CA: 4, 0x8A4: 9, 0x8A3: 5, 0x8CE: 4}
    pos = end
    result = []
    length = 0
    for _ in range(n):
        for kind in reversed(kinds):
            if v[pos - 4 : pos] == bytes(4):
                pos -= 4
            elif v[pos - 6 : pos] == struct.pack("<iH", -1, kind):
                pos -= 6
                length += sizes[kind]
            else:
                raise ValueError("Unsupported style slot")
        start = pos
        pos -= 9
        if pos < 0 or any(b > 1 for b in v[pos:start]):
            raise ValueError("Invalid style flags")
        result.append((v[pos + 4], start))
    c = Cursor(v, len(v) - length)
    if c.pos < end:
        raise ValueError("Style table overlaps descriptors")
    labels = (
        "weight",
        "cut_weight",
        "pattern",
        "cut_pattern",
        "color",
        "cut_color",
        "surface_fill",
        "surface_background",
        "cut_fill",
        "cut_background",
        "surface_color",
        "surface_background_color",
        "cut_fill_color",
        "cut_background_color",
        "transparency",
    )
    styles = []
    for half, start in reversed(result):
        style = {"halftone": True} if half else {}
        for label, kind in zip(labels, kinds):
            if v[start : start + 4] == bytes(4):
                start += 4
                continue
            start += 6
            if kind in (0x8B6, 0x8CE):
                value = c.get("i")
                if not 0 <= value <= (100 if kind == 0x8CE else 16):
                    raise ValueError("Style range")
            elif kind in (0x8CA, 0x8A3):
                value = "#" + c.get("3sx").hex()
            else:
                value = c.get("q")
            if kind in (0x8A4, 0x8A3):
                c.get("B")
            style[label] = value
        styles.append(style)
    return styles


def view_overrides(v, header, after_categories, graphics):
    _, links, count, filters = header
    if not (count or filters):
        return
    marker = bytes.fromhex("ffffffffeb04")
    start = v.find(marker, after_categories)
    if start < 0:
        raise ValueError("Missing filter list")
    c = Cursor(v, start if count else start - 10)
    for _ in range(count):
        if c.tag() != 0x4EB:
            raise ValueError("Style descriptor")
        c.get("I")
    applied = []
    for _ in range(filters):
        key, visible, enabled = c.get("qBB")
        if key <= 0 or visible > 1 or enabled > 1 or c.tag() != 0x4EB:
            raise ValueError("Filter assignment")
        applied.append(dict(id=key, visible=bool(visible), enabled=bool(enabled)))
    graphics["filters"] = applied
    styles = descriptors(v, count + filters)
    graphics["elements"] = [dict(id=k, **styles[i]) for k, i in links]
    for f, style in zip(applied, styles[count:]):
        f["style"] = style
