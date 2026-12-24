"""Resolve family editor styles and their font and line style records."""

import math
import re
import struct

from revit_records.decode.semantics import read_text

LABELS = {
    -1005166: "Associated Level",
    -1007102: "Elevation",
    -1008000: "Name",
    -1012201: "Scope Box",
    -1006220: "Subcategory",
    -1004012: "Wall Closure",
    -1004003: "Is Reference",
    -1004002: "Defines Origin",
    -1015254: "Name",
    -1015250: "Name",
    -1018850: "Name",
    -1008211: "New views are dependent on template",
    -1008210: "View Template applied to new views",
    -1008209: "View Direction",
    -1008208: "Coarse Poche Material",
    -1008207: "Elevation Tag",
    -1008206: "Callout Tag",
    -1008205: "Section Tag",
    -1005122: "Default Reference Label",
    -1005090: "Crop View",
    -1005091: "Crop Region Visible",
    -1005161: "Display Model",
    -1154613: "Show Hidden Lines",
    -1139999: "Family",
    -1139998: "Family and Type",
    -1139997: "Type",
    -1012109: "Family",
    -1012106: "Family and Type",
    -1006300: "Text Font",
    -1006301: "Text Size",
    -1006303: "Line Weight",
    -1006304: "Color",
    -1006311: "Bold",
    -1006312: "Italic",
    -1006313: "Underline",
    -1006327: "Width Factor",
    -1006326: "Tab Size",
    -1006323: "Tick Mark",
    -1006401: "Text Offset",
    -1006404: "Witness Line Extension",
    -1006405: "Witness Line Gap to Element",
    -1006412: "Tick Mark Line Weight",
    -1006413: "Arrow Style",
    -1006414: "Tick Size",
    -1006425: "Fill Tick",
    -1006426: "Arrow Width Angle",
    -1006430: "Centerline Symbol",
    -1006431: "Dimension Line Extension",
    -1006433: "Witness Line Length",
    -1006436: "Symbol",
    -1006442: "Leader Arrowhead",
    -1006443: "Leader Arrowhead Line Weight",
    -1006444: "Leader Line Weight",
    -1006447: "Heavy End Pen Weight",
    -1006449: "Arrow Closed",
    -1006465: "Flipped Dimension Line Extension",
    -1006501: "Leader/Border Offset",
    -1006524: "Tick Mark Centered",
}

# English Revit display names of system families, keyed by serialized class.
SYSTEM_TYPES = {
    "dd0d": "Wire Insulation Types",
    "e50d": "Wire Material Types",
    "ec0d": "Wire Temperature Rating Types",
    "df10": "Text",
    "aa10": "Tag Label",
    "e809": "Level",
    "ab09": "Elevation Tag",
    "e309": "Arrowhead",
    "a90e": "Reveal",
    "e203": "Wall Sweep",
    "d910": "Model Text",
    "190f": "Section Tag",
    "1c0d": "Property Lines",
    "ab0e": "Revision Clouds",
    "da02": "Callout Tag",
    "e903": "Rebar Cover Settings",
    "840e": "View Reference",
    "2601": "Analytical Link",
}
DIMENSIONS = {
    0: "Linear Dimension Style",
    1: "Angular Dimension Style",
    2: "Radial Dimension Style",
    4: "Spot Elevations",
    5: "Spot Coordinates",
    8: "Spot Slopes",
    9: "Diameter Dimension Style",
}
VIEW_TYPES = {
    102: "3D View",
    105: "Schedule",
    107: "Sheet",
    108: "Drafting View",
    109: "Floor Plan",
    111: "Ceiling Plan",
    112: "Section",
    113: "Detail View",
    114: "Elevation",
    117: "Legend",
    120: "Structural Plan",
}
STYLES = {"be00", "bd00", "df10", "aa10", "e309", "8604"}
LINKS = {"4c08", "e102", "cc08"}
DIMENSION_RECORDS = {"ae00", "360d", "0c0a"}


def dimension_type(v, tags):
    """The type ID follows a variable-length list of references. Zero is valid."""
    candidates = set()
    for hit in re.finditer(rb"\xff{8}.{8}\x06\x00\x00\x00", v[250:], re.S):
        pos = 250 + hit.start() - 8
        key = struct.unpack_from("<q", v, pos)[0]
        if tags.get(key) == "be00":
            candidates.add(key)
    if len(candidates) == 1:
        return candidates.pop()


def level_slots(v, ident, tags):
    from revit_records.decode.semantics import interpret

    level = interpret(v, ident)
    if not level or level.get("kind") != "Level":
        return {}, None
    fields = {-1007102: struct.unpack_from("<d", v, len(v) - 56)[0]}
    if level.get("name"):
        fields[-1008000] = level["name"]
    j = v.find(struct.pack("<q", -1012201), 120)
    if j >= 0 and j + 16 <= len(v):
        fields[-1012201] = struct.unpack_from("<q", v, j + 8)[0]
        typ = struct.unpack_from("<q", v, j - 17)[0]
        if tags.get(typ) == "e809":
            return fields, typ
    return fields, None


def view_type(v, pos, slots):
    label = read_text(v, pos)
    if label is None:
        return
    pos += 4 + len(label.encode("utf-16le"))
    if pos + 49 > len(v) or read_text(v, pos + 49) != slots.get(-1002001):
        return
    section, callout, elevation, poche, template, code, direction, flag = (
        struct.unpack_from("<5qiiB", v, pos)
    )
    if code not in VIEW_TYPES or flag > 1:
        return
    slots[-1002002] = VIEW_TYPES[code]
    if code != 107:
        slots[-1008211] = flag
        slots[-1008210] = template
    if code in (108, 109, 111, 112, 113, 114, 120):
        slots[-1005122] = label
        slots[-1008206] = callout
    if code in (108, 112, 113):
        slots[-1008205] = section
    if code == 114:
        slots[-1008207] = elevation
    if code == 102:
        slots[-1008208] = poche
    if code == 120:
        slots[-1008209] = direction


def plane_slots(v, ident):
    from revit_records.decode.family_structure import plane

    if not plane(v, ident):
        return {}
    name = read_text(v, v.find(struct.pack("<q", ident), 36, 64) + 67)
    slots = {-1008000: name} if name is not None else {}
    pos = v.find(struct.pack("<q", -1012201), 120)
    if pos >= 0 and pos + 16 <= len(v):
        slots[-1012201] = struct.unpack_from("<q", v, pos + 8)[0]
        ref, origin, _, closure = struct.unpack_from("<iBBB", v, pos - 23)
        if 0 <= ref <= 16 and max(origin, closure) <= 1:
            slots.update({-1004003: ref, -1004002: origin, -1004012: closure})
    return slots


def pen(records, link):
    group = records.get(link, b"")
    marker = group.find(bytes.fromhex("ffffffffde02"), 90, 150)
    if marker < 0 or marker + 18 > len(group):
        return
    count, target = struct.unpack_from("<Iq", group, marker + 6)
    if count != 1:
        return
    data = records.get(target, b"")
    anchor = data.find(bytes.fromhex("ffffffffc808"), 90, 150)
    if (
        anchor < 0
        or anchor + 50 > len(data)
        or struct.unpack_from("<q", data, anchor + 6)[0] != link
    ):
        return
    return struct.unpack_from("<ii", data, anchor + 42)


def style_slots(records, ident, v, tag, slots):
    marker = v.find(bytes.fromhex("ffffffff9010"), 95, 160)
    if marker < 0:
        return
    pos = marker + 22
    if tag == "8604":
        view_type(v, pos, slots)
        return
    if pos + 31 > len(v):
        return
    if tag == "e309":
        style, fill, closed, centered = struct.unpack_from("<iiBB", v, pos + 8)
        if max(fill, closed, centered) <= 1 and min(style, fill) >= 0:
            slots.update(
                {-1006413: style, -1006425: fill, -1006449: closed, -1006524: centered}
            )
        ink = pen(records, struct.unpack_from("<q", v, pos)[0])
        if ink and ink[0] > 0:
            slots[-1006447] = ink[0]
    for pid in (
        -1006327,
        -1006326,
        -1006401,
        -1006404,
        -1006405,
        -1006414,
        -1006426,
        -1006431,
        -1006433,
        -1006465,
    ):
        j = v.find(struct.pack("<q", pid), pos + 8)
        if j >= 0:
            value = struct.unpack_from("<d", v, j - 8)[0]
            if math.isfinite(value) and (value == 0 or 1e-14 < abs(value) < 1e6):
                slots[pid] = value
    for pid in (-1006430, -1006436):
        j = v.find(struct.pack("<q", pid), pos)
        if j >= 0 and j + 16 <= len(v):
            slots[pid] = struct.unpack_from("<q", v, j + 8)[0]
    if tag in ("be00", "bd00") and len(v) >= pos + 281:
        code = struct.unpack_from("<i", v, pos + 277)[0]
        if code in DIMENSIONS:
            slots[-1002002] = DIMENSIONS[code]
        if slots.get(-1002001):
            spot = tag == "bd00"
            slots[-1006442 if spot else -1006323] = struct.unpack_from(
                "<q", v, pos + 221
            )[0]
            ink = pen(records, struct.unpack_from("<q", v, pos + 189)[0])
            if ink and ink[0] > 0:
                slots[-1006443 if spot else -1006412] = ink[0]
            if spot:
                leader = pen(records, struct.unpack_from("<q", v, pos + 205)[0])
                if leader and leader[0] > 0:
                    slots[-1006444] = leader[0]


def resolve(records, builtins):
    for ident, v in records.items():
        tag = v[:2].hex()
        if tag in STYLES:
            style_slots(records, ident, v, tag, builtins.setdefault(ident, {}))
        if tag != "4c08":
            continue
        j = v.find(bytes.fromhex("ffffffff4908"), 95, 160)
        if j < 8:
            continue
        owner = struct.unpack_from("<q", v, j - 8)[0]
        style = records.get(owner, b"")
        if style[:2].hex() not in ("be00", "bd00", "df10", "aa10"):
            continue
        loc = style.find(struct.pack("<q", ident), 120)
        font = read_text(v, j + 6)
        if not font or loc < 0 or loc + 23 > len(style):
            continue
        end = j + 10 + 2 * struct.unpack_from("<I", v, j + 6)[0]
        if end + 12 != len(v):
            continue
        size = struct.unpack_from("<d", v, end)[0]
        link, _, bold, italic, underline = struct.unpack_from("<qiBBB", style, loc + 8)
        ink = pen(records, link)
        if not ink or max(bold, italic, underline) > 1 or not 0 < size < 100:
            continue
        slots = builtins.setdefault(owner, {})
        slots.update(
            {
                -1006300: font,
                -1006301: size,
                -1006311: bold,
                -1006312: italic,
                -1006313: underline,
            }
        )
        if 0 <= ink[1] < 2**24:
            slots[-1006304] = ink[1]
        if style[:2] != bytes.fromhex("bd00"):
            slots[-1006303] = ink[0]
        if style[:2] in (
            bytes.fromhex("df10"),
            bytes.fromhex("aa10"),
        ) and loc + 31 <= len(style):
            offset = struct.unpack_from("<d", style, loc + 23)[0]
            if 0 <= offset < 100:
                slots[-1006501] = offset
