"""Counted family parameter definitions and value arrays in 2026 records."""

import math
import struct
from semantics import read_text

STORAGE = {
    "c602": "Double",
    "be02": "String",
    "490c": "Integer",
    "1e02": "Integer",
    "ef0b": "ElementId",
    "c10b": "ElementId",
}


def definition(v):
    start = v.find("autodesk.parameter.group".encode("utf-16le"))
    shared = v[:2].hex() == "4f0c"
    if start == -1:
        start = 145 if shared else 124
    prefix = start - (32 if shared else 11)
    storage = STORAGE.get(v[prefix : prefix + 2].hex())
    if not storage or start < 4:
        return
    group = read_text(v, start - 4)
    if group is None:
        return
    name = read_text(v, start + len(group.encode("utf-16le")))
    if not name or not name.isprintable():
        return
    result = dict(name=name, storage=storage, group=group)
    spec = v.find("autodesk.spec.".encode("utf-16le"))
    if spec >= 4:
        result["spec"] = read_text(v, spec - 4)
    return result


def entries(v, pos, definitions):
    if pos < 0 or pos + 4 > len(v):
        return []
    count = struct.unpack_from("<I", v, pos)[0]
    pos += 4
    if count > (len(v) - pos) // 38:
        return []
    results = []
    for _ in range(count):
        text = read_text(v, pos)
        if text is None:
            return []
        pos += 4 + len(text.encode("utf-16le"))
        # Some integer slots carry a two-byte class tag after a -1 sentinel.
        ext = v[pos : pos + 4] == b"\xff" * 4
        if ext:
            pos += 2
        if pos + 34 > len(v):
            return []
        integer, number, ref, key = struct.unpack_from("<idqq", v, pos)
        pos += 34
        spec = definitions.get(key)
        if not spec:
            continue
        integer = struct.unpack_from("<i", v, pos - 6)[0]
        if not math.isfinite(number):
            continue
        value = {
            "String": text,
            "Integer": integer,
            "Double": number,
            "ElementId": ref,
        }[spec["storage"]]
        row = dict(id=key, **spec, value=value, instance_slot=v[pos - 2] == 1)
        if (spec.get("spec") or "").startswith("autodesk.spec.aec:length-") and abs(
            number
        ) < 1e8:
            row["value_mm"] = round(number * 304.8, 4)
        results.append(row)
    return results
