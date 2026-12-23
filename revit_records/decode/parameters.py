"""Counted family parameter definitions and value arrays in 2026 records."""

import math, re
import struct
from revit_records.decode.semantics import read_text

STORAGE = {
    "d30b": "ElementId",
    "f40b": "Integer",
    "a505": "ElementId",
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
    # Some types carry a variable-length reference list between the
    # storage tag and parameter group. The tag follows an invalid ID.
    prefixes = [
        m.end()
        for m in re.finditer(rb"\xff{4}", v[: max(start, 160)])
        if v[m.end() : m.end() + 2].hex() in STORAGE
    ]
    if start != -1:
        starts = [start]
    else:
        starts = [145, 124, 136, 143]
        if shared and prefixes:
            prefix = prefixes[-1]
            n = (
                struct.unpack_from("<I", v, prefix + 2)[0]
                if prefix + 6 <= len(v)
                else 0
            )
            starts.extend([prefix + 32 + 8 * n, prefix + 32 + 8 * n + 2])
    for start in starts:
        prefix = start - (32 if shared else 11)
        storage = STORAGE.get(v[prefix : prefix + 2].hex())
        if not storage and prefixes:
            storage = STORAGE.get(v[prefixes[-1] : prefixes[-1] + 2].hex())
        if not storage or start < 4:
            continue
        group = read_text(v, start - 4)
        if group is None or group and not group.startswith("autodesk.parameter.group"):
            continue
        name = read_text(v, start + len(group.encode("utf-16le")))
        if name and name.isprintable():
            break
    else:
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


def project_definition(v):
    marker = v.find(bytes.fromhex("ffffffff6401"), 100)
    if marker < 0 or v[115:117] != bytes.fromhex("be02"):
        return
    name = read_text(v, marker + 14)
    if name and name.isprintable():
        return dict(name=name, storage="String", group="Project")


def project_text(v, definitions):
    # Positive project string IDs use the same counted text as Comments.
    for m in re.finditer(rb"(?=(....\x00{4}))", v[:8192], re.S):
        pid = struct.unpack("<q", m[1])[0]
        if pid not in definitions:
            continue
        value = read_text(v, m.start() + 8)
        if value and value.isprintable():
            yield dict(id=pid, **definitions[pid], value=value)


def instance_entries(v, pos, definitions):
    direct = entries(v, pos, definitions)
    if direct:
        return direct
    # Adaptive placements can prepend reference-point data. Require a
    # complete counted array of independently recognized parameter IDs.
    for m in re.finditer(rb"(?=([\x02-\xff]\x00{7}))", v[pos : pos + 8192]):
        start = pos + m.start()
        count = v[start]
        if start + 38 * count + 4 > len(v):
            continue
        if struct.unpack_from("<q", v, start + 28)[0] not in definitions:
            continue
        result = entries(v, start, definitions)
        if len(result) == count and len({p["id"] for p in result}) == count:
            return result
    return []
