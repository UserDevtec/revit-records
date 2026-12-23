"""Read open horizontal profiles embedded in assembled stair records."""

import math, re, struct
from revit_records.geometry.surface import wall_frames, rings, project
from revit_records.geometry.mesh import extrude
from revit_records.geometry.flights import read, length


def outlines(v):
    frames = wall_frames(v)
    edges = {}
    for m in re.finditer(rb"\x04\x02\x08\x00", v):
        j = m.start()
        if j + 96 > len(v):
            continue
        a, b, e, d, f, g, n = struct.unpack_from("<7I", v, j + 4)
        if b or n or not e or not f or a not in frames:
            continue
        origin, u, w, c = frames[a]
        if c or abs(u[2]) + abs(w[2]) > 1e-8:
            continue
        points = [struct.unpack_from("<2d", v, j + q) for q in (32, 64)]
        if all(abs(t) < 1e4 for p in points for t in p):
            edges.setdefault(a, []).append(points)
    result = []
    for k in sorted(edges):
        loops = rings(edges[k])
        if len(loops) == 1 and len(loops[0]) >= 3:
            result.append((frames[k], loops[0]))
    return result


def flight(v, t):
    paths = outlines(v)
    if len(paths) < 3:
        return
    steps = paths[:-1]
    origin, u, w, _ = steps[0][0]
    rise = (origin[2] - paths[-1][0][0][2]) * 304.8
    xs, ys = zip(*steps[0][1])
    width = (max(ys) - min(ys)) * 304.8
    depth = (max(xs) - min(xs)) * 304.8
    th, rh, lip = [length(t, j) for j in (143, 151, 159)]
    if not (
        0 < th < rise < 400
        and 0 < rh < depth < 1500
        and 0 < lip < depth
        and 100 < width < 30000
    ):
        return
    for j, (frame, loop) in enumerate(steps):
        if (
            len(loop) != 4
            or math.dist(
                frame[0],
                tuple(
                    a + j * (rise if k == 2 else -depth * b) / 304.8
                    for k, (a, b) in enumerate(zip(origin, u))
                ),
            )
            > 0.00001
        ):
            return
    slope = lip / rise
    proj = rh * math.hypot(1, slope)
    bevel = th * slope
    end = lip + proj + bevel
    fs = []

    def plate(loop):
        a, b = [
            [
                (
                    origin[0] * 304.8 - u[0] * (x - depth / 2) + w[0] * s,
                    origin[1] * 304.8 - u[1] * (x - depth / 2) + w[1] * s,
                    origin[2] * 304.8 + z,
                )
                for x, z in loop
            ]
            for s in (-width / 2, width / 2)
        ]
        fs.extend([a, b[::-1]])
        fs.extend([[a[k - 1], a[k], b[k], b[k - 1]] for k in range(len(a))])

    for j in range(len(steps) + 1):
        x = j * depth
        z = j * rise
        if j < len(steps):
            plate(
                [
                    (x, z),
                    (x + depth + end - bevel, z),
                    (x + depth + end, z - th),
                    (x + bevel, z - th),
                ]
            )
        plate(
            [
                (x + lip, z - rise),
                (x + lip + proj, z - rise),
                (x + bevel + proj, z - th),
                (x + bevel, z - th),
            ]
        )
    return dict(
        risers=len(steps) + 1,
        treads=len(steps),
        riser_height_mm=round(rise, 4),
        tread_depth_mm=round(depth, 4),
        width_mm=round(width, 4),
        tread_thickness_mm=th,
        riser_thickness_mm=rh,
        nosing_mm=lip,
        _faces=fs,
    )


def landing(v, t, rise):
    paths = outlines(v)
    if len(paths) != 1:
        return
    frame, loop = paths[0]
    th, rh, lip = [length(t, j) for j in (143, 151, 159)]
    if not 0 < th < 100 or not 0 < rh < 100 or not 0 < lip < 100:
        return
    if len(loop) != 8 or rise <= th:
        return
    # Two leading edges of a U landing meet the sloped risers.
    slope = lip / rise
    bevel = th * slope
    end = lip + rh * math.hypot(1, slope) + bevel

    def level(bottom):
        poly = []
        for j, (x, y) in enumerate(loop):
            if j in (0, 1, 4, 5):
                x -= (end - (bevel if bottom == (j in (4, 5)) else 0)) / 304.8
            a, b, z = project(frame, (x, y))
            poly.append((round(a, 5), round(b, 5), z - th * bottom))
        return poly

    top, base = level(False), level(True)
    faces = []
    for ring in [top, base]:
        faces.extend(extrude([[p[:2] for p in ring]], ring[0][2], ring[0][2]))
    faces.extend([[top[k - 1], top[k], base[k], base[k - 1]] for k in range(len(top))])
    return dict(thickness_mm=th, _faces=faces)


def resolve_profiles(records, items, headers):
    for i, v in records.items():
        if v[:2].hex() != "ac0f" or headers.get(i, {}).get("category_id") != -2000120:
            continue
        for j in range(190, min(len(v) - 12, 260)):
            typ = read(v, j)
            t = records.get(typ, b"")
            if t[:2].hex() != "e90f":
                continue
            base, top = read(v, j - 48), read(v, j - 16)
            n = read(v, j + 8, "i")
            rise, depth = length(v, j - 64), length(v, j - 56)
            if not (
                base in items
                and top in items
                and 1 < n < 1000
                and 0 < rise < 1000
                and 0 < depth < 2000
            ):
                continue
            items.setdefault(
                i,
                dict(
                    id=i,
                    kind="Stairs",
                    level=base,
                    top_level=top,
                    type_id=typ,
                    risers=n,
                    riser_height_mm=rise,
                    tread_depth_mm=depth,
                ),
            )
            pair = next(
                (
                    (read(t, k), read(t, k + 8))
                    for k in range(210, min(len(t) - 15, 290))
                    if records.get(read(t, k), b"")[:2].hex() == "d10f"
                ),
                None,
            )
            if not pair:
                break
            run_type, landing_type = pair
            run = records[run_type]
            for child, body in records.items():
                tag = body[:2].hex()
                if tag not in ("c70f", "b10f") or child in items:
                    continue
                if (
                    struct.pack("<q", child) not in v
                    or struct.pack("<q", i) not in body
                ):
                    continue
                is_run = tag == "c70f"
                info = flight(body, run) if is_run else landing(body, run, rise)
                if not info:
                    continue
                box = headers.get(child, {}).get("bounds_3d_mm")
                if not box or any(
                    not lo - 0.1 <= x <= hi + 0.1
                    for f in info["_faces"]
                    for p in f
                    for x, lo, hi in zip(p, *box)
                ):
                    continue
                items[child] = dict(
                    id=child,
                    host=i,
                    kind="StairsRun" if is_run else "StairsLanding",
                    type_id=run_type if is_run else landing_type,
                    geometry_source="embedded stair profile",
                    **info
                )
            break
