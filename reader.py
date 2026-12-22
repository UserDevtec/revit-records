"""Read-only probe for Revit 2026 files. Local trusted files only."""

from pathlib import Path
from model import interpret, report, read_text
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


def run(source, out):
    out.mkdir(exist_ok=False, parents=True)

    def table(name, fields, rows):
        with (out / (name + ".csv")).open(
            "w", newline="", encoding="utf-8-sig"
        ) as file:
            w = csv.writer(file)
            w.writerow(fields.split())
            w.writerows(rows)

    types = {}
    items = []
    streams = []
    blocks = []
    recs = []
    pieces = []
    index = {}
    groups = defaultdict(set)
    layout = bytearray(source.read_bytes()[:512])
    with olefile.OleFileIO(str(source)) as f:
        if f.exists("PartAtom"):
            xml = f.openstream("PartAtom").read()
            (out / "PartAtom.xml").write_bytes(xml)
            root = ET.fromstring(xml)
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
                    (out / (re.sub("[^a-zA-Z0-9_-]", "_", name) + ".bin")).write_bytes(
                        data
                    )
                    if name == "Global/ElemTable":
                        count = struct.unpack_from("<I", data, 2)[0]
                        check(len(data) == 6 + 40 * count + 24, "table length")
                        rows = list(struct.iter_unpack("<qiiiq qi", data[6:-24]))
                        index = {r[0]: r for r in rows}
                        check(len(index) == count, "duplicate ID")
                        table("elements", "id a b c id2 ref flags", rows)
                        layout.extend(data)
                continue
            if not path[1].isdigit():
                continue
            part = int(path[1])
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
                    if (
                        t == 102
                        and seq == 0
                        and ident in index
                        and source.suffix.lower() == ".rvt"
                    ):
                        payload = buf[pos : pos + n]
                        off = {"5b02": 316, "4108": 153}.get(payload[:2].hex())
                        if off is not None:
                            label = read_text(payload, off)
                            if label:
                                types[ident] = label
                        candidate = interpret(payload, ident)
                        if candidate:
                            items.append(dict(id=ident, partition=part, **candidate))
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
                (out / f"p{part}_{seq}_{t}.bin").write_bytes(buf)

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
    (out / "layout.bin").write_bytes(layout)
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
    for item in items:
        if item.get("type_id") in types:
            item["type_name"] = types[item["type_id"]]
    if items:
        table(
            "properties",
            "id kind property value",
            (
                (item["id"], item["kind"], k, v)
                for item in items
                for k, v in item.items()
                if k not in ("id", "kind", "partition")
            ),
        )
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
    )
    print(
        f"{len(found.intersection(index))}/{len(index)} table IDs matched. {len(items)} candidates. Open {out/'index.html'}"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="A new directory")
    args = parser.parse_args()
    run(args.source, args.output)
