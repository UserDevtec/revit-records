"""Read project-level metadata from selected RVT records, without the API."""

from revit_records.decode.view_filters import definitions
import io
import math
import struct
import zipfile
import xml.etree.ElementTree as ET
from revit_records.decode.semantics import read_text
from revit_records.decode.settings import project_units, view_settings

FIELDS = {
    -1019008: "Organization Name",
    -1019007: "Organization Description",
    -1019006: "Building Name",
    -1019005: "Author",
    -1019004: "IfcSite GUID",
    -1019003: "IfcBuilding GUID",
    -1019002: "IfcProject GUID",
    -1006321: "Project Issue Date",
    -1006320: "Project Status",
    -1006319: "Client Name",
    -1006318: "Project Address",
    -1006317: "Project Name",
    -1006316: "Project Number",
}
CATALOG = {
    "020a": ("Line pattern", 119),
    "2603": ("Color fill scheme", 119),
    "4e0c": ("Parameter definition", 228),
    "2c09": ("HVAC space type", 254),
    "2b09": ("Daily schedule", 105),
    "9102": ("Annual schedule", 3029),
    "8604": ("View type", 186),
}
TAGS = {
    *CATALOG,
    *"6c04 de10 df10 4c08 0c0a 4311 0a08 e102 cc08 fe07".split(),  # Drafting views and styles
    *"3a0f e611 2e0a 9505 e000 af0a ac0a 2b0a 590e 930c 9906 a806 2e0e db0d c80e e411 870d e70e 7309 0404 fb0f ce0d ce0c d40c 7400 c00d 0808 2610 2910 e607 ba03 6803".split(),
    "620c",
    "2a0f",
    "1e11",
    "6504",
    "cc08",
    "fe07",
    "130d",
    "170d",
    "cc00",
    "cf11",
    "ee0e",
    "a70c",
    "180d",
    "e008",
    "e108",
    "af07",
    "de05",
    "7d04",
    "7704",
    "8204",
    "7e04",
    "0a0f",
    "7804",
    "6e04",
    "8d08",
    "7c04",
    "6f0d",
    "8604",
}
VIEWS = {
    "6c04": "Drafting",
    "7d04": "Rendering",
    "7704": "Legend",
    "8204": "Section",
    "7e04": "Schedule",
    "7804": "Plan",
    "6504": "3D",
    "6e04": "Sheet",
    "7c04": "Project browser",
    "6f0d": "System browser",
}


def file_info(ole):
    result = {"file": {}, "information": {}}
    if ole.exists("BasicFileInfo"):
        v = ole.openstream("BasicFileInfo").read(512)
        version = read_text(v, 14)
        if version and version.isdigit() and len(version) == 4:
            result["file"]["Format"] = version
            build = read_text(v, 26)
            if (
                build
                and build.isprintable()
                and len(build) < 80
                and not any(c in build for c in "/\\")
            ):
                result["file"]["Build"] = build
    if not ole.exists("ProjectInformation"):
        return result
    try:
        # Never extract archive paths. Some contain full temporary directories.
        with zipfile.ZipFile(
            io.BytesIO(ole.openstream("ProjectInformation").read())
        ) as archive:
            for member in archive.infolist()[:8]:
                if member.file_size > 2_000_000 or member.is_dir():
                    continue
                with archive.open(member) as f:
                    xml = f.read(2_000_001)
                if len(xml) > 2_000_000 or b"<!DOCTYPE" in xml.upper():
                    continue
                root = ET.fromstring(xml)
                stamp = root.findtext("{*}updated")
                if stamp:
                    result["file"]["Updated"] = stamp
                for group in root.findall(".//{*}feature/{*}group"):
                    for node in group:
                        key = node.tag.split("}")[-1]
                        if key == "title" or not node.text:
                            continue
                        name = node.get("displayName") or key.replace("_", " ")
                        result["information"][name] = node.text
    except (ValueError, RuntimeError, zipfile.BadZipFile, ET.ParseError, EOFError):
        pass
    return result


def strings(v, j, count):
    values = []
    for _ in range(count):
        val = read_text(v, j)
        if val is None:
            return []
        values.append(val)
        j += 4 + len(val.encode("utf-16le"))
    return values


def position(v):
    if len(v) < 120:
        return {}
    t = struct.unpack_from("<12d", v, len(v) - 112)
    a, b, _, c, d, _, _, _, z, x, y, h = t
    if not all(math.isfinite(q) for q in t) or not all(
        abs(q) < 1e-7
        for q in (a - d, b + c, z - 1, a * a + b * b - 1, t[2], t[5], t[6], t[7])
    ):
        return {}
    if max(abs(x), abs(y), abs(h)) > 1e8:
        return {}
    return {
        "East (mm)": round((-a * x - c * y) * 304.8, 6),
        "North (mm)": round((-b * x - d * y) * 304.8, 6),
        "Elevation (mm)": round(-h * 304.8, 6),
        "Rotation (deg)": round(math.degrees(math.atan2(b, a)), 9),
    }


def view_header(v):
    anchor = v.find(bytes.fromhex("ffffffffd10c"), 100, 2000)
    if anchor < 0:
        return
    title = read_text(v, anchor + 6)
    if title is None:
        return
    name_offset = anchor + 10 + len(title.encode("utf-16le"))
    name = read_text(v, name_offset)
    if name is None:
        return
    end = name_offset + 4 + len(name.encode("utf-16le"))
    if end + 142 > len(v) or v[end : end + 6] != bytes.fromhex("ffffffffd011"):
        return
    return anchor, title, name, end


def view(v, tag, key, header=None):
    header = header or view_header(v)
    if not header:
        return
    anchor, title, name, end = header
    if name == "???" and tag in ("7c04", "6f0d"):
        name = {"7c04": "Project View", "6f0d": "System Browser"}[tag]
    row = dict(id=key, name=name, kind=VIEWS[tag], record_kind=VIEWS[tag])
    if title:
        row["sheet_title"] = title
    if tag in ("8204", "6c04", "7704", "7e04") and end + 236 < len(v):
        row["is_template"] = v[end + 235] == 1
    ratio = struct.unpack_from("<d", v, end + 134)[0]
    if 1e-6 <= ratio <= 1 and abs(1 / ratio - round(1 / ratio)) < 1e-6:
        row["scale"] = round(1 / ratio)
    for offset, label in [(22, "type_id"), (54, "level_id")]:
        ref = struct.unpack_from("<q", v, end + offset)[0]
        if ref > 0:
            row[label] = ref
    for pid, label, fmt in [
        (-1012102, "phase_id", "q"),
        (-1012103, "phase_filter_id", "q"),
        (-1011002, "detail_level", "i"),
    ]:
        # Rendered ImageViews do not expose a model detail level.
        if tag == "7d04" and label == "detail_level":
            continue
        j = v.find(struct.pack("<q", pid), end)
        if j >= 0 and j + 16 <= len(v):
            value = struct.unpack_from("<" + fmt, v, j + 8)[0]
            if value >= 0:
                row[label] = value
    if tag in ("7804", "6504"):
        view_settings(v, anchor, end, row)
    if tag == "6e04":
        # Revision references and per-sheet overrides precede the title block fields.
        pos = end + 238
        for stride in (8, 12, 12):
            if pos + 4 > len(v):
                return row
            pos += 4 + stride * struct.unpack_from("<I", v, pos)[0]
        if pos > len(v):
            return row
        vals = strings(v, pos, 6)
        if vals and vals[0] and all(x.isprintable() or not x for x in vals):
            row.update(
                zip(
                    (
                        "number",
                        "issue_date",
                        "drawn_by",
                        "checked_by",
                        "designed_by",
                        "approved_by",
                    ),
                    vals,
                )
            )
    return row


def catalog_record(key, tag, v):
    if tag == "fe07":
        if len(v) < 127 or v[105:111] != bytes.fromhex("fffffffffc07"):
            return
        count = struct.unpack_from("<I", v, 119)[0]
        if (
            count > 1024
            or v[123 : 123 + 6 * count] != bytes.fromhex("fffffffffb07") * count
        ):
            return
        label, j = "Fill pattern", 123 + 6 * count
    else:
        label, j = CATALOG[tag]
    name = read_text(v, j)
    if not name or not name.isprintable():
        return
    entry = dict(id=key, kind=label, name=name)
    if tag == "020a":
        pos = j + 4 + len(name.encode("utf-16le"))
        if pos + 4 > len(v):
            return entry
        n = struct.unpack_from("<I", v, pos)[0]
        if n > 4096 or pos + 4 + 12 * n > len(v):
            return entry
        segments = []
        for i in range(n):
            length, kind = struct.unpack_from("<di", v, pos + 4 + i * 12)
            if not 0 <= length < 1e5 or kind not in (0, 1, 2):
                return entry
            segments.append(
                dict(
                    kind=("Dash", "Space", "Dot")[kind],
                    length_mm=round(length * 304.8, 7),
                )
            )
        entry["segments"] = segments
    return entry


def graphic(key, v):
    j = v.find(bytes.fromhex("ffffffffc808"), 80, 300)
    if j < 0 or j + 34 > len(v):
        return
    cat, _, mode, pattern = struct.unpack_from("<qqiq", v, j + 6)
    if mode not in (1, 2) or not cat:
        return
    return dict(
        id=key,
        category_id=cat,
        mode=("Projection", "Cut")[mode - 1],
        line_pattern_id=pattern,
    )


def material_catalog(builtins):
    materials = []
    for k, values in builtins.items():
        if -1140355 not in values:
            continue
        row = dict(id=k, name=values[-1140355])
        for pid, label in [
            (-1002551, "transparency"),
            (-1002552, "glow"),
            (-1019012, "export_to_ifc"),
            (-1001205, "cost"),
            (-1002553, "smoothness"),
            (-1002554, "shininess"),
        ]:
            if pid in values:
                row[label] = values[pid]
        if isinstance(values.get(-1002550), int) and 0 <= values[-1002550] <= 0xFFFFFF:
            row["color"] = "#" + values[-1002550].to_bytes(3, "little").hex()
        materials.append(row)
    return materials


def decode(data, records, items, builtins):
    library, graphics = [], []
    materials = material_catalog(builtins)
    from revit_records.decode.lifecycle import phase_catalog

    phases, phase_filters = phase_catalog(records)
    views, sheets, locations, revisions, ports, types = {}, {}, {}, {}, {}, {}
    levels = {r["id"]: r for r in items if r["kind"] == "Level" and not r.get("nested_datum")}
    for k, v in records.items():
        tag = v[:2].hex()
        if tag in CATALOG or tag == "fe07":
            entry = catalog_record(k, tag, v)
            if entry:
                library.append(entry)
        if tag == "1e11":
            units = project_units(v)
            if units:
                data["units"] = units
        if tag == "cc08":
            style = graphic(k, v)
            if style:
                graphics.append(style)
        if tag == "130d":
            data["project_id"] = k
            for pid, label in FIELDS.items():
                j = v.find(struct.pack("<q", pid), 80)
                if j >= 0:
                    val = read_text(v, j + 8)
                    if val is not None:
                        data["information"][label] = val
        elif tag == "180d":
            vals = strings(v, 105, 5)
            if vals:
                row = dict(id=k)
                row.update(
                    zip(
                        ("description", "issued_by", "issued_to", "date", "number"),
                        vals,
                    )
                )
                revisions[k] = row
        elif tag == "8604":
            name = read_text(v, 186)
            if name and name.isprintable():
                types[k] = name
        elif tag in VIEWS:
            # Embedded document and group-owned view records are outside
            # the project's View collector. Match the owner record as well.
            pos = v.find(struct.pack("<Iq", 1, k), 30, 80)
            if pos >= 0 and pos + 36 <= len(v):
                owner, group = struct.unpack_from("<qq", v, pos + 20)
                if (
                    records.get(owner, b"")[:2].hex() == "af07"
                    or records.get(group, b"")[:2].hex() == "de05"
                ):
                    continue
            row = view(v, tag, k)
            if row:
                (sheets if tag == "6e04" else views)[k] = row
        elif tag == "8d08" and len(v) >= 120:
            number = read_text(v, 105)
            if number is not None:
                ports[k] = dict(
                    id=k,
                    sheet_id=struct.unpack_from("<q", v, 70)[0],
                    view_id=struct.unpack_from("<q", v, len(v) - 25)[0],
                    detail_number=number,
                )
                j = 141 + len(number.encode("utf-16le"))
                if j + 16 <= len(v):
                    xy = struct.unpack_from("<2d", v, j)
                    if all(abs(x) < 1e5 for x in xy):
                        ports[k]["origin_mm"] = [round(x * 304.8, 6) for x in xy]
        elif tag == "e008" and len(v) >= 160:
            name = read_text(v, 117)
            site = struct.unpack_from("<q", v, len(v) - 16)[0]
            ref = records.get(site, b"")
            if not name or ref[:2] != b"\xe1\x08" or len(ref) < 151:
                continue
            row = dict(id=k, name=name, site_id=site, **position(v))
            lat, lon, tz = struct.unpack_from("<3d", ref, 127)
            if abs(lat) <= math.pi / 2 and abs(lon) <= math.pi and -14 <= tz <= 14:
                row.update(
                    {
                        "Latitude (deg)": round(math.degrees(lat), 9),
                        "Longitude (deg)": round(math.degrees(lon), 9),
                        "UTC offset (h)": tz,
                    }
                )
            locations[k] = row
    templates = {k: views.pop(k) for k in list(views) if views[k].get("is_template")}
    for row in [*views.values(), *templates.values()]:
        template = templates.get(row.get("template_id"))
        if template:
            row["template"] = template["name"]
            template.setdefault("applied_to", []).append(row["id"])
        level = levels.get(row.get("level_id"))
        if level:
            row["level"] = level.get("name")
        if row.get("type_id") in types:
            row["kind"] = types[row["type_id"]]
        if row.get("phase_id") in phases:
            row["phase"] = phases[row["phase_id"]]["name"]
        if row.get("phase_filter_id") in phase_filters:
            row["phase_filter"] = phase_filters[row["phase_filter_id"]]["name"]
    valid = []
    for row in ports.values():
        sheet = sheets.get(row["sheet_id"])
        plan = views.get(row["view_id"])
        if sheet and plan and plan["record_kind"] != "Schedule":
            valid.append(row)
            sheet.setdefault("views", []).append(plan["name"])
            plan.setdefault("sheets", []).append(sheet.get("number", sheet["name"]))
    data.update(
        library=library,
        graphics=graphics,
        materials=materials,
        phases=list(phases.values()),
        phase_filters=list(phase_filters.values()),
        revisions=list(revisions.values()),
        locations=list(locations.values()),
        levels=[
            {k: r[k] for k in ("id", "name", "elevation_mm") if k in r}
            for r in levels.values()
        ],
        grids=[
            {k: r[k] for k in ("id","name","start_mm","end_mm","mid_mm","length_mm","center_mm","radius_mm","sweep_rad") if k in r}
            for r in items if r["kind"]=="Grid"
        ],
        views=list(views.values()),
        templates=list(templates.values()),
        filters=definitions(records, items),
        sheets=list(sheets.values()),
        viewports=valid,
    )
    from revit_records.decode.schedules import attach

    attach(data, records, items)
    return data
