"""Native lifecycle fields and project phase filters (Revit 2026)."""

import struct
from revit_records.decode.semantics import read_text


def anchor(v, ident):
    # Match the leading marker too. ID zero can overlap padding.
    j = v.find(struct.pack("<Iq", 1, ident), 30, 256)
    if j >= 0:
        return j + 4


def lifecycle(v, ident):
    h = anchor(v, ident)
    if h is not None and h + 56 <= len(v):
        created, demolished = struct.unpack_from("<qq", v, h + 40)
        if created > 0 and (demolished == -1 or demolished > 0):
            return created, demolished


def phase_catalog(records):
    phases, filters, orders = {}, {}, []
    for ident, v in records.items():
        tag = v[:2].hex()
        if tag not in ("170d", "cc00", "a70c"):
            continue
        h = anchor(v, ident)
        if h is None or h + 71 > len(v):
            continue
        j = h + 67
        n = struct.unpack_from("<I", v, j)[0]
        if tag == "cc00":
            if 0 < n <= 4096 and j + 4 + 8 * n <= len(v):
                orders.append(struct.unpack_from(f"<{n}q", v, j + 4))
            continue
        name = read_text(v, j)
        if not name:
            continue
        end = j + 4 + 2 * n
        row = dict(id=ident, name=name)
        if tag == "170d":
            phases[ident] = row
            description = read_text(v, end)
            if description:
                row["description"] = description
        else:
            filters[ident] = row
            if end + 33 <= len(v) and struct.unpack_from("<I", v, end + 1)[0] == 7:
                modes = struct.unpack_from("<4I", v, end + 13)
                if max(modes) <= 2:
                    for key, mode in zip(
                        ("existing", "demolished", "new", "temporary"), modes
                    ):
                        row[key] = ("Hidden", "By category", "Overridden")[mode]
    for order in orders:
        if len(order) == len(phases) and set(order) == set(phases):
            phases = {k: phases[k] for k in order}
            for number, row in enumerate(phases.values(), 1):
                row["sequence"] = number
            break
    return phases, filters


def worksets(data):
    """Read the counted Global/PartitionTable. IDs index the last ElemTable field."""
    if len(data) < 10 or data[:2] != b"\x80\x0c":
        return {}
    count = struct.unpack_from("<I", data, 6)[0]
    if count > (len(data) - 10) // 45:
        return {}
    result = {}
    pos = 10
    for _ in range(count):
        if pos + 45 > len(data):
            return {}
        guid = data[pos : pos + 16].hex()
        key, _, _, _, kind, _, size = struct.unpack_from("<5iBI", data, pos + 16)
        name = read_text(data, pos + 37)
        pos += 45 + 2 * size
        if key < 0 or key in result or not name or pos > len(data):
            return {}
        category = {0: "User", 2: "Family", 1001: "View", 1002: "View"}.get(
            kind, "System"
        )
        result[key] = dict(id=key, name=name, kind=category, kind_code=kind, guid=guid)
    return result


def assignments(
    document, details, index, partition_table, items, table, records, backup=None
):
    sets = worksets(partition_table)
    phases = {v["id"]: v["name"] for v in details["phases"]}
    from revit_records.decode.coordination import coordination

    coordination(details, records, sets, phases, table, backup)
    options = {-1: "Main Model"}
    for key, (title, parent) in document.options.items():
        group = document.option_sets.get(parent)
        options[key] = group + " : " + title if group else title
    details["design_options"] = [dict(id=k, name=v) for k, v in options.items()]
    details["worksets"] = list(sets.values())
    values = {}
    for key, entry in index.items():
        row = {}
        if entry[-1] in sets:
            workset = sets[entry[-1]]
            row.update(workset_id=workset["id"], workset=workset["name"])
            if "owner_snapshot" in workset:
                row["workset_owner_snapshot"] = workset["owner_snapshot"]
            workset["elements"] = workset.get("elements", 0) + 1
        created, removed = document.lifecycle.get(key, (None, None))
        if created in phases and (removed == -1 or removed in phases):
            row.update(
                phase_created_id=created,
                phase_created=phases[created],
                phase_demolished_id=removed,
            )
            if removed in phases:
                row["phase_demolished"] = phases[removed]
        option = document.headers.get(key, {}).get("design_option_id")
        if option in options:
            row.update(design_option_id=option, design_option=options[option])
        values[key] = row
    for item in items:
        item.update(values.get(item["id"], {}))
    fields = "workset_id workset phase_created_id phase_created phase_demolished_id phase_demolished design_option_id design_option workset_owner_snapshot"
    table(
        "lifecycle",
        "id " + fields,
        ([k] + [v.get(f) for f in fields.split()] for k, v in values.items()),
    )
    table(
        "worksets",
        "id name kind kind_code elements visible_by_default owner_snapshot",
        (
            (
                k,
                w["name"],
                w["kind"],
                w["kind_code"],
                w.get("elements", 0),
                w.get("visible_by_default"),
                w.get("owner_snapshot"),
            )
            for k, w in sets.items()
        ),
    )
