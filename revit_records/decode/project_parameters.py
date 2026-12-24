"""Typed built-in parameters observed in Revit 2026 project records."""

import math
import struct
from revit_records.decode.semantics import read_text

LENGTHS = {
    -1001300: "Height",
    -1001301: "Width",
    -1001302: "Thickness",
    -1001304: "Rough Height",
    -1001305: "Rough Width",
    -1001306: "Length",
    -1010003: "Depth",
    -1001320: "Default Elevation",
    -1154647: "Default Elevation",
    -1005193: "Height",
    -1152166: "Height",
    -1152165: "Hand Clearance",
    -1008622: "Baluster Height",
    -1150130: "Light Source Symbol Size",
    -1150128: "Emit from Rectangle Length",
    -1150127: "Emit from Rectangle Width",
    -1150126: "Emit from Line Length",
    -1005538: "Bolt Spacing",
    -1005528: "Web Fillet",
    -1005527: "Flange Fillet",
    -1005525: "Web Thickness",
    -1005524: "Flange Thickness",
    -1005511: "Perimeter",
    -1005509: "Centroid Vertical",
    -1005508: "Centroid Horizontal",
    -1005503: "Height",
    -1005502: "Width",
}
ANGLES = {
    -1008623: "Top Cut Angle",
    -1008624: "Bottom Cut Angle",
    -1008625: "Slope Angle",
    -1010505: "Tilt Angle",
    -1005510: "Principal Axes Angle",
}
TEXT = {
    -1001206: "Fire Rating",
    -1010103: "Description",
    -1010104: "URL",
    -1010105: "Type Comments",
    -1010108: "Manufacturer",
    -1010109: "Model",
    -1010500: "Wattage Comments",
    -1010501: "Lamp",
    -1140034: "Photometric Web File",
    -1005438: "Construction Type Id",
    -1005554: "Section Name Key",
}
NUMBERS = {
    -1010503: "Luminous Flux",
    -1150103: "Wattage",
    -1150104: "Efficacy",
    -1150105: "Luminous Intensity",
    -1150106: "Illuminance",
    -1150107: "Initial Color Temperature",
    -1114217: "Total Light Loss Factor",
    -1140004: "Apparent Power",
    -1140252: "WFU",
    -1140251: "HWFU",
    -1140250: "CWFU",
    -1005507: "Section Area",
    -1005512: "Nominal Weight",
    -1005513: "Moment of Inertia strong axis",
    -1005514: "Moment of Inertia weak axis",
    -1005515: "Elastic Modulus strong axis",
    -1005516: "Elastic Modulus weak axis",
    -1005517: "Plastic Modulus strong axis",
    -1005518: "Plastic Modulus weak axis",
    -1005519: "Torsional Moment of Inertia",
    -1005521: "Warping Constant",
}
INTEGERS = {
    -1001006: "Function",
    -1001390: "Wall Closure",
    -1008633: "Post",
    -1150108: "Color Filter",
    -1150118: "Emit Shape Visible in Rendering",
    -1005439: "Define Thermal Properties by",
}
SLOTS = {
    key: dict(name=name, storage=storage)
    for storage, fields in (
        ("Double", {**LENGTHS, **ANGLES, **NUMBERS}),
        ("Integer", INTEGERS),
        ("String", TEXT),
    )
    for key, name in fields.items()
}
ROOMS = {
    -1006900: "Name",
    -1006901: "Number",
    -1006903: "Floor Finish",
    -1006904: "Wall Finish",
    -1006905: "Ceiling Finish",
    -1006906: "Base Finish",
    -1006907: "Department",
    -1006909: "Occupancy",
}
TYPE_TEXT = {
    -1001405: "Type Mark",
    **{
        k: TEXT[k] for k in (-1001206, -1010103, -1010104, -1010105, -1010108, -1010109)
    },
}
TYPE_TAGS = {"5b02", "f70a", "9d0f", "4108", "f602", "bd0e", "b50e", "0904", "e607"}
WALL = {
    -1001108: "Base Offset",
    -1001109: "Top Offset",
    -1012828: "Top Extension Distance",
    -1012829: "Base Extension Distance",
}
DIMENSIONS = {
    "020f": WALL,
    "b701": WALL,
    "3f08": {-1001951: "Height Offset From Level"},
    "eb02": {-1002300: "Height Offset From Level"},
    "0c0d": {-1001705: "Maximum Ridge Height", -1001701: "Base Offset From Level"},
}
UNITS = {
    -1150103: (0.3048**2, "W"),
    -1140004: (0.3048**2, "VA"),
    -1150107: (1, "K"),
    -1150105: (1, "cd"),
    -1010503: (1, "lm"),
    -1150106: (1 / 0.3048**2, "lx"),
    -1150104: (1 / 0.3048**2, "lm/W"),
    -1005507: (304.8**2, "mm²"),
}


def parameter(key, name, storage, value):
    row = dict(id=key, name=name, storage=storage, value=value)
    if key in LENGTHS or any(key in fields for fields in DIMENSIONS.values()):
        row["value_mm"] = round(value * 304.8, 4)
        row["display"] = f'{row["value_mm"]:,} mm'
    elif key in ANGLES:
        row["display"] = f"{math.degrees(value):.4f}°"
    elif key in UNITS:
        scale, unit = UNITS[key]
        row["display"] = f"{value*scale:,.6g} {unit}"
    elif storage == "Double" and key in range(-1005521, -1005511):
        row["display"] = f"{value:.6g} (internal)"
    return row


def direct(v, tag, owner):
    """Read counted text after an ID or a host distance before it.

    These positions are specific to the record classes above. In particular,
    family slot IDs cannot be treated as offsets for host distances.
    """
    text = ROOMS if tag == "c80e" else TYPE_TEXT if tag in TYPE_TAGS else {}
    dims = DIMENSIONS.get(tag, {})
    result = {}
    if not (text or dims) or v.find(struct.pack("<q", owner), 36, 82) < 0:
        return result
    for key, name in text.items():
        j = v.find(struct.pack("<q", key), 100, 16384)
        if j < 0:
            continue
        value = read_text(v, j + 8)
        if value and all(c.isprintable() or c in "\t\r\n" for c in value):
            result[key] = parameter(key, name, "String", value)
    for key, name in dims.items():
        j = v.find(struct.pack("<q", key), 120, 1024)
        if j < 0:
            continue
        value = struct.unpack_from("<d", v, j - 8)[0]
        if value == 0 or 1e-30 < abs(value) < 1e6:
            result[key] = parameter(key, name, "Double", value)
    return result


def split_slots(owner, values, fields, is_type):
    custom = []
    for row in values:
        key = row["id"]
        if key >= 0:
            custom.append(row)
            continue
        if key not in SLOTS or (is_type and row["instance_slot"]):
            continue
        value = row["value"]
        # A slot can explicitly clear a previously stored text override.
        if row["storage"] == "String" and not value:
            fields.get(owner, {}).pop(key, None)
            continue
        if row["storage"] == "Double" and abs(value) > 1e30:
            continue
        fields.setdefault(owner, {})[key] = parameter(
            key, row["name"], row["storage"], value
        )
    return custom


def attach(document, items, index, table):
    owners = document.project_fields
    for item in items:
        ident = item["id"]
        if document.record_tags.get(ident) in ("020f", "b701") and ident in owners:
            if document.record_tags.get(item.get("type_id")) != "5b02":
                for pid in (-1012828, -1012829):
                    owners[ident].pop(pid, None)
            if document.headers.get(ident, {}).get("category_id") == -2000170:
                owners[ident].pop(-1001109, None)
        for key, ident in (
            ("builtin_parameters", item["id"]),
            ("type_builtin_parameters", item.get("type_id")),
        ):
            if ident in index and owners.get(ident):
                existing = {p["id"]: p for p in item.get(key, []) if "id" in p}
                existing.update(owners[ident])
                item[key] = list(existing.values())
    table(
        "project_builtins",
        "scope owner_id parameter_id name storage value_internal display",
        (
            (
                "type" if document.record_tags.get(ident) in TYPE_TAGS else "instance",
                ident,
                key,
                row["name"],
                row["storage"],
                row["value"],
                row.get("display", row["value"]),
            )
            for ident, values in owners.items()
            if ident in index
            for key, row in values.items()
        ),
    )
    # Keep unplaced types and other records with no geometry inspectable.
    placed = {item["id"] for item in items}
    return {
        ident: {
            (
                "type_builtin_parameters"
                if document.record_tags.get(ident) in TYPE_TAGS
                else "builtin_parameters"
            ): list(fields.values())
        }
        for ident, fields in owners.items()
        if fields and ident in index and ident not in placed
    }
