"""Straight assembled stair records observed in metric Revit 2026 projects."""

import math
import struct
from revit_records.geometry.primitives import mm


def read(v, j, t="q"):
    if j < 0 or j + struct.calcsize("<" + t) > len(v):
        return -1
    return struct.unpack_from("<" + t, v, j)[0]


def length(v, j):
    x = read(v, j, "d")
    return mm(x) if abs(x) < 10000 else -1


def resolve_stairs(records, items, headers):
    runs = {}
    for i, v in records.items():
        if v[:2].hex() != "ac0f" or headers.get(i, {}).get("category_id") != -2000120:
            continue
        base, top, typ = read(v, 181), read(v, 213), read(v, 229)
        n = read(v, 237, "i")
        rise, depth = length(v, 165), length(v, 173)
        if not (
            base in items
            and top in items
            and 1 < n < 1000
            and 0 < rise < 1000
            and 0 < depth < 2000
        ):
            continue
        stair = dict(
            id=i,
            kind="Stairs",
            level=base,
            top_level=top,
            type_id=typ,
            risers=n,
            riser_height_mm=rise,
            tread_depth_mm=depth,
        )
        items[i] = stair
        for child in [read(v, 632), read(v, len(v) - 56)]:
            run = records.get(child, b"")
            if (
                run[:2].hex() == "c70f"
                and read(run, 115, "i") == n
                and abs(length(run, 135) - depth) < 0.01
            ):
                runs[child] = stair
    for i, stair in runs.items():
        box = headers.get(i, {}).get("bounds_3d_mm")
        if not box:
            continue
        typ = read(records.get(stair["type_id"], b""), 241)
        t = records.get(typ, b"")
        if t[:2].hex() != "d10f":
            continue
        th, rh = length(t, 143), length(t, 151)
        n = stair["risers"]
        a, b = box
        if not (
            0 < rh < stair["tread_depth_mm"]
            and 0 < th < stair["riser_height_mm"]
            and abs(b[0] - a[0] - rh - (n - 1) * stair["tread_depth_mm"]) < 0.1
            and abs(b[2] - a[2] - n * stair["riser_height_mm"]) < 0.5
        ):
            continue
        # The sampled straight flights ascend in positive X.
        if struct.pack("<q", stair["id"]) not in records[i]:
            continue
        items[i] = dict(
            stair,
            id=i,
            kind="StairsRun",
            type_id=typ,
            host=stair["id"],
            width_mm=round(b[1] - a[1], 3),
            treads=n - 1,
            tread_thickness_mm=th,
            riser_thickness_mm=rh,
            geometry_source="straight flight approximation",
        )
        stair["run_id"] = i
    for i, v in records.items():
        box = headers.get(i, {}).get("bounds_3d_mm")
        if not box:
            continue
        if v[:2].hex() == "da0f":
            run = items.get(read(v, 197), {})
            if run.get("kind") != "StairsRun":
                continue
            typ = read(v, 189)
            depth = length(records.get(typ, b""), 143)
            if 0 < depth < 2000:
                items[i] = dict(
                    id=i,
                    kind="StairsSupport",
                    host=run["id"],
                    level=run["level"],
                    type_id=typ,
                    depth_mm=depth,
                    slope=run["riser_height_mm"] / run["tread_depth_mm"],
                )
        if v[:2].hex() == "4302" and len(v) == 309:
            stair = items.get(read(v, 235), {})
            if not stair.get("run_id"):
                continue
            typ = read(v, 267)
            t = records.get(typ, b"")
            width, height = length(t, 310), length(t, 294)
            if not (t[:2].hex() == "c40f" and 0 < width < 500 and 0 < height < 500):
                continue
            items[i] = dict(
                id=i,
                kind="Railing",
                host=stair["id"],
                level=stair["level"],
                type_id=typ,
                offset_mm=length(v, 243),
                width_mm=width,
                section_height_mm=height,
                height_mm=length(t, 161),
                side=read(v, 275, "i"),
                slope=stair["riser_height_mm"] / stair["tread_depth_mm"],
            )


def stair_mesh(r):
    from revit_records.geometry.mesh import extrude

    a, b = r["bounds_3d_mm"]
    x, y, z = a
    end, far, top = b
    faces = []
    if r["kind"] == "StairsRun":
        rise = (top - z) / r["risers"]
        depth = r["tread_depth_mm"]
        th = r["tread_thickness_mm"]
        for j in range(r["risers"]):
            s = x + j * depth
            h = z + (j + 1) * rise
            bottom = z if not j else h - rise - th
            faces.extend(
                extrude(
                    [
                        [
                            (s, y),
                            (s + r["riser_thickness_mm"], y),
                            (s + r["riser_thickness_mm"], far),
                            (s, far),
                        ]
                    ],
                    bottom,
                    h - th,
                )
            )
            if j < r["treads"]:
                faces.extend(
                    extrude(
                        [[(s, y), (s + depth, y), (s + depth, far), (s, far)]],
                        h - th,
                        h,
                    )
                )
        return faces
    slope = r["slope"]
    left = top - (end - x) * slope
    if r["kind"] == "StairsSupport":
        vertical = r["depth_mm"] * math.hypot(1, slope)
        foot = x + (z + vertical - left) / slope
        if not x < foot < end:
            return []
        section = [(x, z), (foot, z), (end, top - vertical), (end, top), (x, left)]
    else:
        if r["side"]:
            y = far - r["width_mm"]
        else:
            far = y + r["width_mm"]
        section = [(x, z), (end, z + top - left), (end, top), (x, left)]
    return [[(u, -d, v) for u, v, d in face] for face in extrude([section], -far, -y)]
