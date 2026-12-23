"""Revit 2026 schedule definitions, placements and limited row reconstruction."""

import struct
import math
from revit_records.decode.semantics import read_text


def integer(data, pos):
    return struct.unpack_from("<i", data, pos)[0]


def definition(data):
    start = data.find(bytes.fromhex("ffffffff0f0fffffffff0f0f"))
    if start < 0:
        return None
    j = start + 21
    sorts = integer(data, j)
    if (
        not 0 <= sorts <= 4
        or data[j + 4 : j + 4 + sorts * 6] != bytes.fromhex("ffffffff150f") * sorts
    ):
        return None
    j += 4 + sorts * 6
    count = integer(data, j)
    if (
        not 1 <= count <= 256
        or data[j + 4 : j + 4 + count * 6] != bytes.fromhex("ffffffff060f") * count
    ):
        return None
    j += 4 + count * 6
    if integer(data, j) != count:
        return None
    ids = struct.unpack_from("<%di" % count, data, j + 4)
    j += 4 + count * 4
    if len(set(ids)) != count:
        return None
    filters = integer(data, j)
    if (
        not 0 <= filters <= 8
        or data[j + 4 : j + 4 + filters * 6] != bytes.fromhex("ffffffff080f") * filters
    ):
        return None
    cat = j + 12 + 6 * filters
    groups = integer(data, cat - 4)
    if not 0 <= groups <= 256:
        return None
    for _ in range(groups):
        label = read_text(data, cat + 4)
        if label is None:
            return None
        cat += 8 + len(label.encode("utf-16le"))
        if data[cat : cat + 6] != bytes.fromhex("ffffffffa110"):
            return None
        cat += 6
    category = struct.unpack_from("<q", data, cat)[0]
    if data[cat + 108] not in (0, 1):
        return None
    itemized = bool(data[cat + 108])
    positions = []
    import re

    for m in re.finditer(
        rb"(?:\xff\xff\xff\xff\xa4\x10)+", data[cat + 100 : cat + 200000]
    ):
        pos = cat + 100 + m.end()
        if data[pos : pos + 4] == bytes(4) and data[pos + 4 : pos + 8] in (
            bytes(4),
            b"\x01\0\0\0",
        ):
            positions.append(pos + 9)
    if not positions:
        return None
    pos = positions[-1]
    # Compact tables store a single empty style block before the sort descriptors.
    if len(positions)==1 and data[pos-9:pos+20]==bytes(29):
        pos+=25
    sorting = []
    for _ in range(sorts):
        field = integer(data, pos)
        direction = integer(data, pos + 8)
        if field not in ids or direction not in (0, 1):
            return None
        sorting.append(
            dict(field=field, order="Descending" if direction else "Ascending")
        )
        pos += 12
    pos += 4
    fields = []
    for field in ids:
        title = read_text(data, pos)
        if title is None or len(title) > 2048:
            return None
        end = pos + 4 + len(title.encode("utf-16le"))
        ng = integer(data, end + 12)
        if not 0 <= ng <= 256:
            return None
        # Calculated fields add another four bytes to the style descriptor.
        marker=bytes.fromhex("ffffffffa110")
        style=end+16+4*ng
        if data[style:style+6]!=marker:return None
        tail=data.find(marker,style+24,style+34)
        if tail not in (style+24,style+28):return None
        k=tail+22
        width, parameter = struct.unpack_from("<dq", data, k - 8)
        if not 0 < width < 1000 or data[k + 29] not in (0, 1):
            return None
        fields.append(
            dict(
                id=field,
                title=title,
                parameter=parameter,
                width=round(width * 304.8, 6),
                hidden=bool(data[k + 29]),
            )
        )
        pos = k + 35
    spec = dict(
        category=category,
        itemized=itemized,
        fields=fields,
        sorting=sorting,
        filters=[],
        filter_count=filters,
    )
    if groups:
        spec["group_headers"] = groups
    rules = []
    pos -= 4
    for _ in range(filters):
        field, op = struct.unpack_from("<ii", data, pos)
        value = read_text(data, pos + 8)
        if field not in ids or op != 2 or value is None:
            return spec
        pos += 12 + len(value.encode("utf-16le"))
        if integer(data, pos + 20) != 3:
            return spec
        rules.append(dict(field=field, operator="equals", value=value))
        pos += 24
    spec["filters"] = rules
    return spec


def rebuild(schedule, project, items):
    """Derive cell values from the same document. Unknown definitions stay metadata only."""
    if schedule["filter_count"] != len(schedule["filters"]) or schedule.get(
        "group_headers"
    ):
        return
    category = schedule["category"]
    if category == -2003100:
        source = project["sheets"]
        mapping = {-1007401: "number", -1007400: "name"}
    elif category == -2000279:
        source = [
            v
            for v in project["views"]
            if v["record_kind"] not in ("Project browser", "System browser", "Schedule")
        ]
        mapping = {-1005112: "name", -1005150: "scale"}
    elif category == -2000011:
        source = sorted(
            (r for r in items if r["kind"] == "Wall"), key=lambda r: r["id"]
        )
        mapping = {-1001203: "mark", -1004005: "length_mm", -1010106: "comments"}
    else:
        return
    fields = schedule["fields"]
    if any(f["parameter"] not in mapping for f in fields):
        return
    if any(f["parameter"] == -1004005 for f in fields) and not any(
        ":length-" in f["spec"] and ":millimeters-" in f["unit"] and f["accuracy"] == 1
        for f in (project.get("units") or {}).get("formats", [])
    ):
        return
    records = []
    for r in source:
        values = {}
        for f in fields:
            key = mapping[f["parameter"]]
            val = r.get(key)
            if key == "length_mm":
                if val is None or not math.isfinite(val):
                    return
                val = round(val)
            values[f["id"]] = val if val is not None else ""
        if all(
            str(values[q["field"]]).casefold() == q["value"].casefold()
            for q in schedule["filters"]
        ):
            records.append(values)
    for rule in reversed(schedule["sorting"]):

        def key(r):
            val = r[rule["field"]]
            return (
                (0, val) if isinstance(val, (float, int)) else (1, str(val).casefold())
            )

        records.sort(key=key, reverse=rule["order"] == "Descending")
    visible = [f for f in fields if not f["hidden"]]
    groups = {}
    for index, row in enumerate(records):
        key = (
            index
            if schedule["itemized"]
            else tuple(row[s["field"]] for s in schedule["sorting"])
        )
        groups.setdefault(key, []).append(row)
    result = []
    for rows in groups.values():
        cells = []
        for f in visible:
            vals = {str(r[f["id"]]) for r in rows}
            if len(vals) != 1:
                return
            cells.append(vals.pop())
        result.append(cells)
    schedule["columns"] = [f["title"] for f in visible]
    schedule["rows"] = result


def attach(project, records, items):
    sheets = {r["id"]: r for r in project["sheets"]}
    tables = {}
    for view in project["views"] + project["templates"]:
        if view["record_kind"] != "Schedule":
            continue
        row = dict(
            id=view["id"],
            name=view["name"],
            sheets=[],
            is_template=bool(view.get("is_template")),
        )
        tables[row["id"]] = row
        try:
            spec = definition(records[row["id"]])
            if spec:
                row.update(spec)
                if not row["is_template"]:
                    rebuild(row, project, items)
        except (ValueError, IndexError, struct.error, OverflowError):
            continue
    placements = []
    for ident, data in records.items():
        if data[:2] != b"\x0a\x0f" or len(data) != 149:
            continue
        sheet_id = struct.unpack_from("<q", data, 70)[0]
        schedule_id = struct.unpack_from("<q", data, 137)[0]
        table = tables.get(schedule_id)
        sheet = sheets.get(sheet_id)
        xy = struct.unpack_from("<2d", data, 113)
        if table and sheet and all(abs(x) < 1e5 for x in xy):
            placements.append(
                dict(
                    id=ident,
                    sheet_id=sheet_id,
                    schedule_id=schedule_id,
                    point_mm=[round(x * 304.8, 6) for x in xy],
                )
            )
            sheet.setdefault("schedules", []).append(table["name"])
            table["sheets"].append(sheet.get("number", sheet["name"]))
    project.update(schedules=list(tables.values()), schedule_placements=placements)
