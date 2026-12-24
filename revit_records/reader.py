"""Read-only probe for Revit 2026 files. Local trusted files only."""

from pathlib import Path
from revit_records.reports.model import report
from revit_records.decode.relations import Document
from revit_records.raw_archive import RawDumps
from zipfile import BadZipFile
import csv, hashlib, re, struct, zlib, olefile
import xml.etree.ElementTree as ET
from collections import defaultdict


def check(ok, context):
    if not ok:
        raise ValueError(context)


def inflate(data):
    d = zlib.decompressobj(31)
    result = d.decompress(data)
    check(d.eof, "truncated gzip")
    return result, len(data) - len(d.unused_data)


def run(source, out, display_name=None, *, archive_raw=False, backup=None):
    if out.exists():
        raise FileExistsError(out)
    try:
        dumps = _decode(source, out, display_name, backup)
    except ValueError as exc:
        if (
            str(exc) != "table length"
            or source.suffix.lower() != ".rfa"
            or not (out / "parameters.csv").exists()
        ):
            raise
        from revit_records.reports.webgl import catalog_page

        if not catalog_page(out, display_name or source.name):
            raise
        print("Unsupported table layout. Showing family catalog only.")
        return
    if archive_raw and dumps is not None:
        try:
            dumps.archive()
        except (OSError, ValueError, BadZipFile, zlib.error) as exc:
            print(f"Raw cleanup stopped. Check the report directory. {exc}")


def _decode(source, out, display_name=None, backup=None):
    out.mkdir(exist_ok=False, parents=True)
    dumps = RawDumps(out)

    def table(name, fields, rows):
        with (out / (name + ".csv")).open(
            "w", newline="", encoding="utf-8-sig"
        ) as file:
            w = csv.writer(file)
            w.writerow(fields.split())
            w.writerows(rows)

    document = Document(project=source.suffix.lower() == ".rvt")
    project_records = {}
    if source.suffix.lower() == ".rvt":
        from revit_records.decode import project_info
    increments = history = partition_table = b""
    chosen = {}
    duplicates = []
    streams = []
    blocks = []
    recs = []
    pieces = []
    index = {}
    groups = defaultdict(set)
    family_category = None
    layout = bytearray(source.read_bytes()[:512])
    with olefile.OleFileIO(str(source)) as f:
        if source.suffix.lower() == ".rvt":
            project = project_info.file_info(f)
        if f.exists("PartAtom"):
            xml = f.openstream("PartAtom").read()
            (out / "PartAtom.xml").write_bytes(xml)
            root = ET.fromstring(xml)
            for category in root.findall("{*}category"):
                if category.findtext("{*}scheme") == "adsk:revit:grouping":
                    family_category = category.findtext("{*}term")
                    break
            table(
                "parameters",
                "type parameter value unit datatype",
                (
                    (
                        part.findtext("{*}title"),
                        e.tag.split("}")[-1],
                        e.text,
                        e.get("units"),
                        e.get("typeOfParameter"),
                    )
                    for part in root.findall(".//{*}part")
                    for e in part
                    if not e.tag.endswith("}title")
                ),
            )
        if f.exists("RevitPreview4.0"):
            preview = f.openstream("RevitPreview4.0").read()
            start = preview.index(b"\x89PNG\r\n\x1a\n")
            (out / "preview.png").write_bytes(
                preview[start : preview.index(b"IEND\xaeB\x60\x82", start) + 8]
            )
        for path in sorted(f.listdir(), key=lambda p: p != ["Global", "ElemTable"]):
            name = "/".join(path)
            raw = f.openstream(path).read()
            x = b"".join(raw[i : i + 64896] for i in range(0, len(raw), 65249))
            streams.append((name, len(raw), len(x), hashlib.sha256(raw).hexdigest()))
            if path[0] != "Partitions":
                if path[0] in ("Formats", "Global", "Contents"):
                    if b"\x1f\x8b\x08" not in x:
                        continue
                    data, _ = inflate(x[x.index(b"\x1f\x8b\x08") :])
                    dumps.write(re.sub("[^a-zA-Z0-9_-]", "_", name) + ".bin", data)
                    if name == "Global/PartitionTable":
                        partition_table = data
                    if name == "Global/History":
                        history = data
                    if name == "Global/DocumentIncrementTable":
                        increments = data
                    if name == "Global/ElemTable":
                        count = struct.unpack_from("<I", data, 2)[0]
                        end_rows = 6 + 40 * count
                        check(
                            len(data) >= end_rows + 24
                            and len(data)
                            == end_rows
                            + 24
                            + 32 * struct.unpack_from("<I", data, end_rows)[0],
                            "table length",
                        )
                        rows = list(
                            struct.iter_unpack("<qiiiq qi", data[6 : 6 + 40 * count])
                        )
                        # The fifth field is the current element ID. Original IDs may repeat after a merge.
                        index = {r[4]: r for r in rows}
                        check(len(index) == count, "duplicate ID")
                        table("elements", "id a b c id2 ref flags", rows)
                        layout.extend(data)
                continue
            if not path[1].isdigit():
                continue
            part = int(path[1])
            # Known incremental saves record logical generation, save number,
            # object count and partition. Retain the original bytes for auditing.
            revisions = set()
            for match in re.finditer(
                re.escape(struct.pack("<I", part + 1))
                + b"...."
                + re.escape(struct.pack("<II", part, part)),
                increments,
                re.S,
            ):
                if match.start() >= 16:
                    rev, nxt, zero, _time, _save, num = struct.unpack_from(
                        "<6I", increments, match.start() - 16
                    )
                    if rev + 1 == nxt and zero == 0 and num > 0:
                        revisions.add(rev)
            base = len(layout)
            layout.extend(x)
            seq = -1
            prev = None
            buf = bytearray()
            end = 0

            def decode(t, seq):
                j = 0
                while j < len(buf):
                    ident = struct.unpack_from("<q", buf, j)[0]
                    if ident == -1:
                        check(
                            j + (16 if t == 101 else 20) == len(buf),
                            ("sentinel", part, seq, t, j, len(buf)),
                        )
                        break
                    pos = j + (12 if t == 101 else 16)
                    n = struct.unpack_from("<I", buf, pos - 4)[0]
                    check(
                        buf[pos + n : pos + n + 4] == struct.pack("<I", n),
                        ("record", part, seq, t, j, n),
                    )
                    groups[part, seq, t].add(ident)
                    if t in (101, 102, 103) and (seq or ident in index or ident > 0):
                        rank = (
                            not seq
                            and ident in index
                            and revisions == {index[ident][2]},
                            part,
                        )
                        prior = chosen.get((ident, t))
                        if prior and not seq:
                            duplicates.append(
                                (
                                    ident,
                                    t,
                                    prior[1],
                                    part,
                                    max(rank, prior)[1],
                                    int(max(rank, prior)[0]),
                                )
                            )
                        if seq or not prior or rank > prior:
                            document.add(part, seq, t, ident, buf[pos : pos + n])
                            if (
                                source.suffix.lower() == ".rvt"
                                and t == 102
                                and not seq
                                and ident in index
                                and buf[pos : pos + 2].hex() in project_info.TAGS
                            ):
                                project_records[ident] = bytes(buf[pos : pos + n])
                            if not seq:
                                chosen[ident, t] = rank
                    recs.append(
                        (
                            part,
                            seq,
                            t,
                            ident,
                            int(ident in index),
                            pos,
                            n,
                            buf[pos : pos + 2].hex(),
                        )
                    )
                    j = pos + n + 4
                dumps.write(f"p{part}_{seq}_{t}.bin", buf)

            for m in re.finditer(
                rb"\x28\x0f[\x04-\x07]\x00\x00\x00.{12}[efg]\x00{7}\x1f\x8b\x08",
                x,
                re.S,
            ):
                h = m.start()
                i = h + 26
                a, l, u, t = struct.unpack_from("<IIIQ", x, h + 6)
                data, size = inflate(x[i : i + l - 8])
                check(
                    size == l - 8
                    and x[i + size : i + size + 6] == struct.pack("<HI", 0xF21, l),
                    ("block", part, h),
                )
                if prev != t or h != end:
                    if prev is not None:
                        decode(prev, seq)
                    if t == 101:
                        seq += 1
                        if seq and h >= 16:
                            document.groups[part, seq] = x[h - 16 : h]
                    buf = bytearray()
                blocks.append(
                    (part, seq, t, h, base + h, x[h + 2], a, l, u, len(buf), len(data))
                )
                buf.extend(data)
                prev = t
                end = i + size + 6
            if prev is not None:
                decode(prev, seq)
            pieces.append((part, base, len(x)))
    table("streams", "name bytes normalized sha256", streams)
    table(
        "blocks",
        "partition group kind offset ghidra flags starts length field_u decoded_offset decoded_size",
        blocks,
    )
    table("layout", "partition address size", pieces)
    table(
        "records",
        "partition group kind id in_table payload_offset size first_bytes",
        recs,
    )
    dumps.write("layout.bin", layout)
    found = set()
    for (p, g, t), ids in list(groups.items()):
        if t == 101:
            found.update(ids)
            if ids != groups[p, g, 102] or ids != groups[p, g, 103]:
                print(
                    "different sets",
                    p,
                    g,
                    len(ids),
                    len(groups[p, g, 102]),
                    len(groups[p, g, 103]),
                )
    if duplicates:
        table(
            "revisions",
            "id kind previous candidate selected generation_match",
            duplicates,
        )
    items = document.resolve(
        family_document=source.suffix.lower() == ".rfa", current_ids=index
    )
    record_parameters = None
    if family_category and source.suffix.lower() == ".rfa":
        for item in items:
            if item.get("kind") in (
                "FreeFormElement",
                "Extrusion",
                "GeomCombination",
            ) and not item.get("category_id"):
                item["family_category"] = family_category
    if source.suffix.lower() == ".rvt":
        import json

        from revit_records.decode.systems import extend
        from revit_records.decode.fabrication import attach

        from revit_records.decode.drafting import decode as drafting_views

        drawings = drafting_views(project_records, document.headers)
        if drawings:
            from revit_records.reports.drafting import write

            write(out, drawings)
        extend(document, project_records, items)
        attach(out, items, document)
        from revit_records.decode import project_parameters

        record_parameters = project_parameters.attach(document, items, index, table)
        details = project_info.decode(
            project, project_records, items, document.builtins
        )
        from revit_records.decode.lifecycle import assignments

        assignments(document, details, index, partition_table, items, table, project_records, backup)
        for material in details["materials"]:
            material.update(document.appearances.get(material["id"], {}))
        (out / "project_info.json").write_text(
            json.dumps(details, indent=2, ensure_ascii=False, allow_nan=False),
            encoding="utf-8",
        )
    import uuid

    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"

    def identity(ident):
        if ident in index and 0 < ident < 2**32 and len(history) >= 22:
            generation = index[ident][1]
            pos = len(history) - 21 - 17 * generation
            if 0 <= generation < struct.unpack_from("<I", history, 14)[0] and pos >= 22:
                guid = uuid.UUID(bytes_le=history[pos : pos + 16])
                uid = f"{guid}-{ident:08x}"
                value = guid.int ^ ident
                return uid, "".join(
                    alphabet[value >> n & 63] for n in range(126, -1, -6)
                )
        return None, None

    for row in items:
        uid, ifc = identity(row["id"])
        if uid:
            row.update(unique_id=uid, ifc_guid=ifc)
        if row["id"] not in index:
            row["outside_element_table"] = True
    if source.suffix.lower() == ".rfa":
        from revit_records.decode.builtin_fields import fields, LABELS
        from revit_records.decode.project_info import material_catalog
        import json

        materials = material_catalog(document.builtins)
        for material in materials:
            material.update(document.appearances.get(material["id"], {}))
        (out / "materials.json").write_text(json.dumps(materials), encoding="utf8")

        indexed = {r["id"]: r for r in items}

        def builtins():
            for ident, header in document.headers.items():
                if ident not in index:
                    continue
                row = indexed.get(ident, {})
                values = fields(
                    header,
                    document.builtins.get(ident, {}),
                    row,
                    document.record_tags.get(ident),
                )
                if document.record_tags.get(ident) in ("a30a", "c507", "e607"):
                    _, ifc = identity(ident)
                    if ifc:
                        values[
                            (
                                -1019001
                                if document.record_tags[ident] == "e607"
                                else -1019000
                            )
                        ] = ifc
                if row:
                    if row.get("kind") == "FreeFormElement":
                        mask = values.get(-1001808, 0)
                        if mask & 0xE000:
                            row["detail_levels"] = [
                                level for level in (1, 2, 3) if mask & (1 << (12 + level))
                            ]
                        if values.get(-1002107, -1) > 0:
                            row["material_id"] = values[-1002107]
                    row["builtin_parameters"] = [
                        dict(id=k, name=LABELS[k], value=v) for k, v in values.items()
                    ]
                for k, v in values.items():
                    yield ident, k, LABELS[k], v

        table("builtin_values", "owner_id parameter_id name value_internal", builtins())
    table(
        "metadata",
        "id category_id parameter_keys bounds_3d_mm",
        (
            (key, m.get("category_id"), m.get("parameter_keys"), m.get("bounds_3d_mm"))
            for key, m in document.headers.items()
        ),
    )
    if document.definitions:
        table(
            "parameter_definitions",
            "id name storage group spec",
            (
                (k, v["name"], v["storage"], v["group"], v.get("spec"))
                for k, v in document.definitions.items()
            ),
        )
        table(
            "family_values",
            "scope owner_id parameter_id name storage value_internal value_mm",
            (
                (
                    scope,
                    owner,
                    val["id"],
                    val["name"],
                    val["storage"],
                    val["value"],
                    val.get("value_mm"),
                )
                for scope, rows in [
                    ("type", document.symbol_rows),
                    (
                        "instance",
                        {i["id"]: i.get("instance_parameters", []) for i in items},
                    ),
                ]
                for owner, values in rows.items()
                for val in values
            ),
        )
    if items:
        table(
            "properties",
            "id kind property value",
            (
                (item["id"], item["kind"], k, v)
                for item in items
                for k, v in item.items()
                if k
                not in (
                    "id",
                    "kind",
                    "partition",
                    "type_parameters",
                    "instance_parameters",
                    "builtin_parameters",
                    "type_builtin_parameters",
                    "local_extrusions",
                    "_faces",
                    "_finish_ids",
                )
            ),
        )
    if source.suffix.lower() == ".rfa":
        from revit_records.decode.family_structure import write

        write(out, document.symbol_rows, document.cached)
    if (
        not recs
        and source.suffix.lower() == ".rfa"
        and (out / "parameters.csv").exists()
    ):
        from revit_records.reports.webgl import catalog_page

        if catalog_page(out, display_name or source.name):
            print("No decoded records. Showing family catalog only.")
            return
    report(
        out,
        items,
        dict(
            streams=len(streams),
            blocks=len(blocks),
            records=len(recs),
            table_ids=len(index),
            matched_ids=len(found.intersection(index)),
        ),
        source_name=display_name or source.name,
        record_parameters=record_parameters,
    )
    print(
        f"{len(found.intersection(index))}/{len(index)} table IDs matched. {len(items)} candidates. Open {out/'webgl.html'}"
    )
    return dumps


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="A new directory")
    parser.add_argument("--keep-raw", action="store_true",
                        help="Keep loose binary dumps instead of archiving them")
    parser.add_argument("--ownership", type=Path, help="Local Revit backup folder containing users.dat and worksetperms.dat. Includes owner names in the report.")
    args = parser.parse_args()
    run(args.source, args.output, archive_raw=not args.keep_raw, backup=args.ownership)


if __name__ == "__main__":
    main()
