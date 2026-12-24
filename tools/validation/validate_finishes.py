"""Cross-check decoded finishes against native Extractor.Write JSONL."""

import json, collections, sys
from pathlib import Path
from tools.gallery.build_atlas import read


def bounds(pts):
    return tuple(op(p[i] for p in pts) for i in range(3) for op in [min, max])


def validate(path, reference):
    data = read(path)
    meta = read(path, "info")
    rows = {r["id"]: r for r in data["candidates"]}
    mats = {m["id"]: m for m in (meta["project"] or meta)["materials"]}
    coarse = {r["type_id"]: r for r in rows.values() if r.get("coarse_color")}
    views = {
        v["id"]: v
        for v in (meta.get("project") or {}).get("views", [])
        if v.get("detail_level")
    }
    counts = collections.Counter()
    failed = []

    def check(key, ident, ok):
        counts[key] += 1
        if not ok:
            failed.append((key, ident))

    with reference.open(encoding="utf-8-sig") as file:
        for ref in map(json.loads, file):
            ident = ref["id"]
            if ident in coarse:
                vals = {p["id"]: p["value"] for p in ref["parameters"]}
                fill = coarse[ident]
                check(
                    "coarse_fill",
                    ident,
                    vals.get(-1002106) == fill["coarse_pattern_id"]
                    and vals.get(-1002110)
                    == int.from_bytes(
                        bytes.fromhex(fill["coarse_color"][1:]), "little"
                    ),
                )
            if ident in views:
                vals = {p["id"]: p["value"] for p in ref["parameters"]}
                check(
                    "detail", ident, views[ident]["detail_level"] == vals.get(-1011002)
                )
            if ident in mats:
                m = mats[ident]
                vals = {p["id"]: p["value"] for p in ref["parameters"]}
                check(
                    "material",
                    ident,
                    m["name"] == ref["name"]
                    and int.from_bytes(bytes.fromhex(m["color"][1:]), "little")
                    == vals.get(-1002550)
                    and m["transparency"] == vals.get(-1002551),
                )
            r = rows.get(ident)
            if not r:
                continue
            if "detail_levels" in r:
                vals = {p["id"]: p["value"] for p in ref["parameters"]}
                check(
                    "family_visibility",
                    ident,
                    vals[-1002107] == r.get("material_id", -1)
                    and vals[-1001808] & 0xE000
                    == sum(1 << (12 + d) for d in r["detail_levels"]),
                )
            if not r.get("face_material_ids"):
                continue
            pts, faces = data["meshes"][str(ident)]
            geo = [
                (bounds(f["vertices_mm"]), f["material"])
                for f in ref["geometry"]
                if f.get("vertices_mm")
            ]
            for face, mid in zip(faces, r["face_material_ids"]):
                if not mid:
                    continue
                b = bounds([pts[j] for j in face])
                axes = [i for i in [0, 2, 4] if b[i + 1] - b[i] < 0.01]
                if len(axes) != 1:
                    continue
                i = axes[0]
                candidates = {
                    k
                    for a, k in geo
                    if abs(a[i] - b[i]) < 0.1
                    and abs(a[i + 1] - b[i]) < 0.1
                    and all(
                        a[j] - 0.1 <= b[j] and a[j + 1] + 0.1 >= b[j + 1]
                        for j in [0, 2, 4]
                    )
                }
                if len(candidates) == 1:
                    check(r["kind"], ident, mid in candidates)
    print(dict(counts))
    if failed or not counts:
        raise ValueError(failed[:10] or "No comparable records")


if __name__ == "__main__":
    validate(Path(sys.argv[1]) / "webgl.html", Path(sys.argv[2]))
