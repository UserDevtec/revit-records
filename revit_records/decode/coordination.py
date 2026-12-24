"""Read stored phase styles, link mappings and workset visibility."""

import re
import struct
from revit_records.decode.semantics import read_text
from revit_records.decode.lifecycle import anchor

STATUS = {
    -2000102: "Existing",
    -2000103: "Demolished",
    -2000104: "New",
    -2000105: "Temporary",
}


def phase_styles(graphics, materials, records):
    by_id = {m["id"]: m for m in materials}
    for g in graphics:
        if g["category_id"] not in STATUS:
            continue
        v = records[g["id"]]
        start = v.find(bytes.fromhex("ffffffffc808"), 80, 300) + 26
        marker = v.find(bytes.fromhex("ffffffff6401"), start, start + 32)
        if marker >= 0:
            start = marker + 6
        if start + 24 > len(v):
            continue
        pattern, material, weight, rgb = struct.unpack_from("<qqi3s", v, start)
        if not 1 <= weight <= 16:
            continue
        g["line_pattern_id"] = pattern
        row = dict(
            id=g["id"],
            status=STATUS[g["category_id"]],
            mode=g["mode"],
            weight=weight,
            pattern=pattern,
            color="#" + rgb.hex(),
        )
        if material > 0:
            row["material"] = material
            m = by_id.get(material, {})
            row["material_name"] = m.get("name")
            row["material_color"] = m.get("color")
        yield row


def mappings(records, phases):
    marker = bytes.fromhex("ffffffffc51100000000")
    for key, v in records.items():
        if v[:2].hex() != "ee0e":
            continue
        for match in re.finditer(re.escape(marker), v):
            j = match.end()
            if j + 4 > len(v):
                continue
            n = struct.unpack_from("<I", v, j)[0]
            if not 0 < n <= len(phases) or j + 4 + 16 * n > len(v):
                continue
            pairs = list(struct.iter_unpack("<qq", v[j + 4 : j + 4 + 16 * n]))
            if len({h for h, _ in pairs}) != n or any(
                h not in phases or t < 0 for h, t in pairs
            ):
                continue
            name = "Link " + str(key)
            for tag in (marker, bytes.fromhex("ffffffff4b0400000000")):
                k = v.find(tag, 90, match.start())
                if k >= 0:
                    text = read_text(v, k + len(tag))
                    if text and text.lower().endswith(".rvt"):
                        name = re.split(r"[\\/]", text)[-1]
                        break
            for host, linked in pairs:
                yield dict(
                    id=key, link=name, phase=phases[host], host=host, linked=linked
                )
            break


def view_modes(v, guids):
    """Match the counted list of GUIDs and visible bits. Absent IDs inherit."""
    if not guids:
        return {}
    for hit in re.finditer(b"|".join(map(re.escape, guids)), v):
        start = hit.start()
        if start < 4:
            continue
        n = struct.unpack_from("<I", v, start - 4)[0]
        if not 0 < n <= len(guids) or start + 17 * n > len(v):
            continue
        result = {}
        for guid, flag in struct.iter_unpack("<16sB", v[start : start + 17 * n]):
            if guid not in guids or flag > 1:
                break
            result[guids[guid]] = "Visible" if flag else "Hidden"
        if len(result) == n:
            return result
    return {}


def owners(folder, guids):
    """Read an explicit local permission snapshot. Never infer ownership from authorship."""
    users = (folder / "users.dat").read_bytes()
    perms = (folder / "worksetperms.dat").read_bytes()
    if not users or len(perms) % 18 or not perms.endswith(bytes(16) + b"\xfe\xff"):
        raise ValueError("Unsupported workset permission snapshot")
    # Only the single-user table layout has been independently verified.
    if len(users) != 2 + users[0] * 2 or users[-1] != 0:
        raise ValueError("Unsupported user table. Retry without ownership files.")
    name = users[1:-1].decode("utf-16le")
    result = {}
    for guid, index in struct.iter_unpack("<16sH", perms[:-18]):
        if guid not in guids or index != 0 or not name.isprintable():
            raise ValueError("Unmatched or unsupported workset permissions")
        result[guids[guid]] = name
    return result


def coordination(details, records, sets, phases, table, backup):
    details["phase_graphics"] = list(
        phase_styles(details["graphics"], details["materials"], records)
    )
    links = details["phase_mappings"] = list(mappings(records, phases))
    table(
        "phase_mappings",
        "link_id link host_phase_id host_phase linked_phase_id",
        ((r["id"], r["link"], r["host"], r["phase"], r["linked"]) for r in links),
    )
    ids = {bytes.fromhex(w["guid"]): i for i, w in sets.items() if w["kind"] == "User"}
    if backup is not None:
        for i, name in owners(backup, ids).items():
            sets[i]["owner_snapshot"] = name
    for i, v in records.items():
        if v[:2].hex() != "cf11":
            continue
        h = anchor(v, i)
        if h is None or h + 71 > len(v):
            continue
        n = struct.unpack_from("<I", v, h + 67)[0]
        if h + 71 + 16 * n > len(v):
            continue
        hidden = {v[j : j + 16] for j in range(h + 71, h + 71 + 16 * n, 16)}
        for guid, key in ids.items():
            sets[key]["visible_by_default"] = guid not in hidden
        break
    rows = []
    for view in details["views"] + details["templates"]:
        overrides = view_modes(records.get(view["id"], b""), ids)
        if overrides:
            view["workset_overrides"] = overrides
        for key in ids.values():
            mode = overrides.get(key, "UseGlobalSetting")
            rows.append((view["id"], view["name"], key, sets[key]["name"], mode))
    table("view_worksets", "view_id view workset_id workset mode", rows)
