"""Revit 2026 project formats and per-view graphics from type 102 payloads."""

from revit_records.decode.view_filters import graphics_header, view_overrides
import math
import struct
from revit_records.decode.semantics import read_text


def project_units(v):
    """Read the counted format table. Reject partial tables and unknown layouts."""
    if len(v) < 125 or v[:2] != bytes.fromhex("1e11"):
        return
    count = struct.unpack_from("<I", v, 105)[0]
    if not 0 < count <= 4096:
        return
    pos = 109
    formats = []
    for _ in range(count):
        row = {}
        for label, prefix in (
            ("spec", "autodesk.spec."),
            ("symbol", "autodesk.unit.symbol:"),
            ("unit", "autodesk.unit.unit:"),
        ):
            value = read_text(v, pos)
            if value is None or not (
                value.startswith(prefix) or (label == "symbol" and not value)
            ):
                return
            pos += 4 + 2 * len(value)
            row[label] = value
        if pos + 18 > len(v):
            return
        accuracy, rounding, zeros, grouping = struct.unpack_from("<di2xBxBx", v, pos)
        if not math.isfinite(accuracy) or accuracy < 0 or zeros > 1 or grouping > 1:
            return
        row.update(
            accuracy=accuracy,
            rounding=rounding,
            zeros=bool(zeros),
            grouping=bool(grouping),
        )
        formats.append(row)
        pos += 18
    if pos + 16 != len(v):
        return
    _, decimal, symbol, amount = struct.unpack_from("<4I", v, pos)
    return dict(
        formats=formats,
        decimal_symbol={0: "Dot", 1: "Comma"}.get(decimal),
        grouping_symbol={0: "Dot", 1: "Comma", 2: "Space"}.get(symbol),
        group_amount={0: "Two", 1: "Three"}.get(amount),
    )


def view_settings(v, anchor, end, row):
    if end + 236 > len(v) or v[end + 235] not in (0, 1):
        return
    template = bool(v[end + 235])
    assigned = struct.unpack_from("<q", v, end + 206)[0]
    row["is_template"] = template
    if assigned > 0:
        row["template_id"] = assigned
    if template:
        marker = v.rfind(bytes.fromhex("ffffffff6d11"), 0, anchor)
        if marker >= 0 and marker + 14 <= anchor:
            count = struct.unpack_from("<I", v, marker + 10)[0]
            if marker + 14 + 8 * count == anchor:
                row["excluded_parameters"] = list(
                    struct.unpack_from(f"<{count}q", v, marker + 14)
                )
    start = v.find(bytes.fromhex("ffffffff680affffffff6c0a"), end)
    offset = 102
    if v[:2] == bytes.fromhex("6504"):
        marker = -1012103 if template else -1012102
        start = v.find(struct.pack("<q", marker), end)
        offset = 41
    if start >= 0:
        try:
            header = graphics_header(v, start + offset - 25)
            row["visibility"] = visibility(v, header[0], header)
        except (ValueError, struct.error):
            # Unsupported maps must not appear as a view with no overrides.
            pass


def visibility(v, pos, header=None):
    """Decode consecutive category maps. Offsets after each map depend on its count."""
    overrides = {}

    def entries(fmt):
        nonlocal pos
        count = struct.unpack_from("<I", v, pos)[0]
        pos += 4
        layout = struct.Struct("<q" + fmt)
        if count > 100000 or pos + count * layout.size > len(v):
            raise ValueError("Invalid category count")
        for _ in range(count):
            key, *args = layout.unpack_from(v, pos)
            pos += layout.size
            if key in (0, -1):
                raise ValueError("Invalid category ID")
            yield key, args

    def put(key, label, value):
        overrides.setdefault(key, dict(id=key))[label] = value

    for prefix in ("", "cut_"):
        for key, (pattern, _, weight, rgb, unset, _) in entries("qqi3sBB"):
            if weight != -1 and not 1 <= weight <= 16:
                raise ValueError("Invalid line weight")
            if weight != -1:
                put(key, prefix + "weight", weight)
            if not unset:
                put(key, prefix + "color", "#" + rgb.hex())
            if pattern != -1:
                put(key, prefix + "pattern", pattern)
    for layer in ("", "_background"):
        for suffix, fmt in (
            (layer or "_fill", "q"),
            (layer + "_color", "3sx"),
            (layer + "_visible", ""),
        ):
            for side in ("surface", "cut"):
                label = side + suffix
                if label == "cut_color":
                    label = "cut_fill_color"
                for key, args in entries(fmt):
                    put(
                        key,
                        label,
                        (
                            False
                            if not fmt
                            else "#" + args[0].hex() if fmt == "3sx" else args[0]
                        ),
                    )
    for key, _ in entries(""):
        put(key, "halftone", True)
    for key, (value,) in entries("i"):
        if not 0 <= value <= 100:
            raise ValueError("Invalid transparency")
        put(key, "transparency", value)
    pos += 8
    hidden_elements = [key for key, _ in entries("")]
    pos += 8
    hidden = [key for key, _ in entries("")]
    result = dict(hidden=hidden, overrides=list(overrides.values()))
    if hidden_elements:
        result["hidden_elements"] = hidden_elements
    if header:
        try:
            view_overrides(v, header, pos, result)
        except (ValueError, struct.error):
            result["incomplete_overrides"] = True
    return result
