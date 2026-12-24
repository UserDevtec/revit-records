"""Read stored built-in fields independently of the Revit API."""

import struct
from revit_records.decode.semantics import read_text
from revit_records.decode import family_styles
from revit_records.decode import project_parameters

SYMBOL_SLOTS = {
    **project_parameters.SLOTS,
    -1019017: dict(name="Type IFC Predefined Type", storage="String"),
    -1019015: dict(name="Export Type to IFC As", storage="String"),
    -1002500: dict(name="Assembly Code", storage="String"),
    -1002501: dict(name="Assembly Description", storage="String"),
    -1002502: dict(name="Classification Number", storage="String"),
    -1002503: dict(name="Classification Title", storage="String"),
    -1005556: dict(name="Code Name", storage="String"),
}

LABELS = {
    **{key: spec["name"] for key, spec in SYMBOL_SLOTS.items()},
    **project_parameters.TYPE_TEXT,
    **family_styles.LABELS,
    -1140362: "Category",
    -1140363: "Category",
    -1013201: "Design Option",
    -1019000: "IfcGUID",
    -1019001: "Type IfcGUID",
    -1140422: "Keynote",
    -1140355: "Name",
    -1002550: "Color",
    -1002551: "Transparency",
    -1002552: "Glow",
    -1019012: "Export to IFC",
    -1001131: "Show Shape Handles",
    -1002553: "Smoothness",
    -1002554: "Shininess",
    -1006205: "Visible",
    -1001808: "Visibility/Graphics Overrides",
    -1001807: "Solid/Void",
    -1001205: "Cost",
    -1006200: "Subcategory",
    -1002107: "Material",
    -1002050: "Type",
    -1002051: "Family",
    -1002052: "Family and Type",
    -1002000: "Type Id",
    -1002062: "Level",
    -1002108: "Host Id",
    -1010106: "Comments",
    -1001203: "Mark",
    -1010109: "Model",
    -1010108: "Manufacturer",
    -1010103: "Description",
    -1010104: "URL",
    -1002001: "Type Name",
    -1002002: "Family Name",
    -1005112: "View Name",
    -1005114: "Title on Sheet",
    -1005147: "None",
    -1005150: "Scale Value    1:",
    -1005151: "View Scale",
    -1005176: "View Template",
    -1005199: "View Template",
    -1011002: "Detail Level",
    -1012202: "Scope Box",
}
TEXT = (-1140422, -1010106, -1001203, -1010109, -1010108, -1010103, -1010104)


def material(v, h):
    # The counted name precedes two optional object descriptors, followed by
    # six IDs, two fractional display settings and packed colour fields.
    values = {}
    start = h + 81
    if v[h + 71 : h + 73] != b"\x9c\x0a":
        return values
    cost = v.find(struct.pack("<q", -1001205), start, min(len(v), start + 8192))
    if cost >= start + 8:
        value = struct.unpack_from("<d", v, cost - 8)[0]
        if value == 0 or 1e-20 < abs(value) < 1e15:
            values[-1001205] = value
    for pid in TEXT:
        loc = v.find(struct.pack("<q", pid), start, min(len(v), start + 8192))
        if loc >= 0:
            text = read_text(v, loc + 8)
            if text is not None:
                values[pid] = text
    # Optional parameter data can change byte parity. Searching alternating
    # offsets skipped the actual name and picked up nested asset properties.
    marker = v.find(bytes.fromhex("ffffffff6401"), start, start + 8192)
    for j in ([marker + 6] if marker >= 0 else range(start, min(start + 8192, len(v) - 84))):
        if j + 4 > len(v):
            continue
        n = struct.unpack_from("<I", v, j)[0]
        if not 0 < n <= 2048:
            continue
        pos = j + 4 + 2 * n
        if pos + 88 > len(v):
            continue
        for tag in (b"\xac\x0c", b"\x56\x0c"):
            if v[pos : pos + 4] == bytes(4):
                pos += 4
            elif v[pos : pos + 6] == b"\xff" * 4 + tag:
                pos += 6
            else:
                break
        else:
            if pos + 80 > len(v):
                continue
            transparency, smooth = struct.unpack_from("<ff", v, pos + 48)
            color, shine = struct.unpack_from("<ii", v, pos + 72)
            if not (
                0 <= transparency <= 1
                and 0 <= smooth <= 1
                and 0 <= color < 1 << 24
                and 0 <= shine <= 128
            ):
                continue
            text = read_text(v, j)
            if not text or not text.isprintable():
                continue
            if pos + 88 <= len(v) and v[pos + 80] in (0, 1):
                values[-1002552] = v[pos + 80]
                # The default IFC mode is omitted. Explicit modes use an
                # integer slot before the counted name, outside the asset.
                loc = v.find(struct.pack("<q", -1019012), start, j)
                if loc < 0:
                    values[-1019012] = 0
                elif loc + 12 <= j:
                    mode = struct.unpack_from("<i", v, loc + 8)[0]
                    if mode in (0, 1, 2):
                        values[-1019012] = mode
            values.update(
                {
                    -1140355: text,
                    -1002550: color,
                    -1002551: round(100 * transparency),
                    -1002553: round(100 * smooth),
                    -1002554: shine,
                }
            )
            break
    return values


def appearance(v):
    """Keep the original asset values. Texture references are not pixel data."""
    info = {}
    if "unifiedbitmap_Bitmap".encode("utf-16le") in v:
        info["texture_reference"] = True
    for key in ("opaque_albedo", "generic_diffuse", "surface_albedo"):
        token = struct.pack("<I", len(key)) + key.encode("utf-16le")
        offset = v.find(token)
        if offset < 0:
            continue
        end = offset + len(token) + 14
        if end + 32 > len(v) or v[end - 6:end] != bytes.fromhex("ffffffffa501"):
            continue
        values = struct.unpack_from("<4d", v, end)
        if all(0 <= n <= 1 for n in values):
            info.update(asset_field=key, asset_rgba=values)
            break
    return info


def stored(v, ident):
    h = v.find(struct.pack("<q", ident), 36, 60)
    if h < 0 or h + 87 > len(v):
        return {}
    if v[:2] == b"\xa3\x0a":
        return material(v, h)
    fields = {}
    visible = v.find(struct.pack("<q", -1006205), h + 64, 2048)
    if visible >= 0 and visible + 12 <= len(v):
        flag = struct.unpack_from("<i", v, visible + 8)[0]
        if flag in (0, 1):
            fields[-1006205] = flag
    if v[:2] == b"\x6e\x08":
        sub, mat, mask = struct.unpack_from("<qqI", v, h + 67)
        if -3000000 <= sub < 2**31 and -1 <= mat < 2**31 and mask <= 65535:
            fields.update({-1006200: sub, -1002107: mat, -1001808: mask})
            if h + 87 < len(v) and v[h + 87] in (0, 1):
                fields[-1001807] = v[h + 87]
            # The flag follows the last counted face list. Optional material
            # associations after the flag can change the next record offset.
            marker = v.rfind(bytes.fromhex("7d9f0b000200000000000000"), h + 88)
            if marker >= 0:
                # A non-null parent has an eight-byte ID and an extra flag.
                offset = marker + 16
                if v[marker + 12 : offset] != bytes(4):
                    offset += 9
                if offset + 4 > len(v):
                    return fields
                count = struct.unpack_from("<I", v, offset)[0]
                pos = offset + 8 + 4 * count
                if pos < len(v) and v[pos - 4 : pos] == bytes(4) and v[pos] in (0, 1):
                    fields[-1001131] = v[pos]
    elif visible >= h + 94:
        mask = struct.unpack_from("<I", v, visible - 30)[0]
        if mask <= 65535 and v[visible - 26 : visible - 14] == bytes(12):
            fields[-1001808] = mask
    return fields


TYPE_IDS = (-1002050, -1002051, -1002052, -1002000)
TYPE_END = (set(family_styles.SYSTEM_TYPES) - {"1c0d"}) | {"8604", "0f10", "8c02"}
TYPE_UNIT = {"be00", "bd00", "1c0d"}


def style_name(v, tag):
    end = len(v)
    if tag in TYPE_UNIT:
        unit = v.find("autodesk.unit".encode("utf-16le"), 400 if tag != "1c0d" else 120)
        if unit < 0:
            return
        end = unit - 8
    elif tag not in TYPE_END:
        return
    elif tag == "e309":
        internal = v.find(bytes.fromhex("ffffffff160f"), 145)
        if internal > 0:
            name = read_text(v, internal + 6)
            if name and name.startswith("SecretInternal"):
                return ""
    # Optional fields before the counted name can change its byte parity.
    for pos in range(end - 6, max(110, end - 1028), -2):
        if struct.unpack_from("<I", v, pos)[0] * 2 + pos + 4 == end:
            label = read_text(v, pos)
            if v[pos - 6 : pos] == bytes.fromhex("ffffffff160f"):
                # Private dimension styles carry an internal identifier.
                return "" if label and label.startswith("SecretInternal") else None
            if label and label.isprintable():
                return label


def view_slots(v, tag, ident):
    from revit_records.decode.project_info import view, view_header

    header = view_header(v)
    if not header:
        return {}, None
    _, title, name, end = header
    data = view(v, tag, ident, header)
    slots = {-1005112: name, -1005114: title}
    if "type_id" in data:
        slots.update(dict.fromkeys(TYPE_IDS, data["type_id"]))
    if "scale" in data:
        slots[-1005150] = data["scale"]
        slots[-1005151] = -1 if tag in ("7c04", "6f0d") else data["scale"]
    if "detail_level" in data:
        slots[-1011002] = data["detail_level"]
    if tag in ("7804", "8204") and end + 230 <= len(v):
        display = struct.unpack_from("<i", v, end + 226)[0]
        if display in (0, 1, 2):
            slots[-1005161] = display
    graphics = v.find(bytes.fromhex("ffffffffbe08"), end + 38)
    if graphics >= 0 and tag in ("7804", "8204", "6504"):
        hidden = struct.unpack_from("<i", v, graphics - 14)[0]
        if hidden in (0, 1, 2):
            slots[-1154613] = hidden
    if end + 222 > len(v):
        return slots, None
    template, proxy = struct.unpack_from("<qq", v, end + 206)
    if -1 <= template < 2**31:
        slots[-1005199] = template
        if tag in ("7804", "8204", "6504"):
            slots[-1005176] = template
    slots[-1005147] = struct.unpack_from("<q", v, end + 46)[0]
    return slots, proxy


def fields(header, stored, row, tag=None):
    result = dict(stored)
    if "category_id" in header and tag not in ("d402", "7b11", "180f"):
        cat = header["category_id"]
        result[-1140362] = result[-1140363] = -1 if cat is None else cat
        if tag == "750e" and cat is not None:
            result[-1006220] = cat
    if "design_option_id" in header:
        result[-1013201] = header["design_option_id"]
    if row.get("kind") == "FamilyInstance":
        if row.get("type_id") is not None:
            for pid in TYPE_IDS:
                result[pid] = row["type_id"]
        for pid, key in [
            (-1002062, "level"),
            (-1002108, "host"),
            (-1010106, "comments"),
            (-1001203, "mark"),
        ]:
            if key == "level" and row.get(key) == -1:
                # A missing stored reference may be inherited from a host.
                continue
            if row.get(key) is not None:
                result[pid] = row[key]
    return result
