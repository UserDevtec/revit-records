"""Read planar energy-analysis polygons independently of physical elements."""

import math, struct
from revit_records.decode.semantics import read_text
from revit_records.geometry.mesh import extrude


def read_surface(v):
    opening = v[:2].hex() == "1a06"
    pos = 113
    if not opening:
        if v[pos : pos + 2] != bytes.fromhex("fc08"):
            return
        name = read_text(v, pos + 2)
        if not name:
            return
        pos += 6 + len(name.encode("utf-16le"))
    if pos + 4 > len(v):
        return
    n = struct.unpack_from("<I", v, pos)[0]
    pos += 4
    if not 3 <= n <= 1200 or pos + n * 24 > len(v):
        return
    if opening:
        name = read_text(v, pos + n * 24)
    coords = list(struct.iter_unpack("<3d", v[pos : pos + n * 24]))
    if not all(abs(x) < 1e6 for p in coords for x in p):
        return
    links = {}
    if not opening:
        # A counted UTF-16 label precedes the list of opening element IDs.
        end = pos + n * 24
        if end + 4 <= len(v):
            end += 4 + 2 * struct.unpack_from("<I", v, end)[0]
            if end + 4 <= len(v):
                count = struct.unpack_from("<I", v, end)[0]
                if 0 < count <= 4096 and end + 4 + count * 8 <= len(v):
                    links["opening_ids"] = list(
                        struct.unpack_from(f"<{count}q", v, end + 4)
                    )
    return dict(
        **links,
        kind="EnergyAnalysisOpening" if opening else "EnergyAnalysisSurface",
        name=name,
        boundary_mm=[[round(x * 304.8, 6) for x in p] for p in coords],
    )


def faces(loop, holes=()):
    # Project to the dominant coordinate plane, fill concave strips and lift back.
    normal = [
        sum(
            a[(j + 1) % 3] * b[(j + 2) % 3] - b[(j + 1) % 3] * a[(j + 2) % 3]
            for a, b in zip(loop, loop[1:] + loop[:1])
        )
        for j in range(3)
    ]
    k = max(range(3), key=lambda j: abs(normal[j]))
    if abs(normal[k]) < 1e-6:
        return []
    u, w = (k + 1) % 3, (k + 2) % 3
    d = sum(a * b for a, b in zip(normal, loop[0]))

    def lift(x, y):
        pt = [0.0, 0.0, 0.0]
        pt[u], pt[w] = x, y
        pt[k] = (d - normal[u] * x - normal[w] * y) / normal[k]
        return pt

    ring = [(p[u], p[w]) for p in loop]
    if any(math.dist(lift(*q), p) > 0.05 for q, p in zip(ring, loop)):
        return []
    rings = [ring]
    for hole in holes:
        if any(math.dist(lift(p[u], p[w]), p) > 0.05 for p in hole):
            return faces(loop)
        rings.append([(p[u], p[w]) for p in hole])
    return [[lift(x, y) for x, y, z in face] for face in extrude(rings, 0, 0)]


def structural(v, category):
    """Straight structural members and closed straight-edge analytical boundaries."""
    from revit_records.geometry.primitives import line
    import re

    kind = {
        ("3101", -2009662): "AnalyticalMember",
        ("0901", -2009664): "AnalyticalPanel",
        ("5b01", -2009665): "AnalyticalOpening",
    }.get((v[:2].hex(), category))
    if not kind:
        return
    positions = [m.start() for m in re.finditer(rb"\x04\x02\x08\x01", v)]
    if not positions or len(positions) > 1200 or positions[-1] + 68 > len(v):
        return
    edges = [line(v, j) for j in positions]
    if not all(edges):
        return
    if kind == "AnalyticalMember":
        if len(edges) == 1:
            return dict(kind=kind, **edges[0])
        return
    if len(edges) < 3 or any(
        math.dist(a["end_mm"], b["start_mm"]) > 0.01
        for a, b in zip(edges, edges[1:] + edges[:1])
    ):
        return
    obj = dict(kind=kind, boundary_mm=[e["start_mm"] for e in edges])
    if kind == "AnalyticalPanel":
        if len(v) < 261:
            return
        n = struct.unpack_from("<I", v, 257)[0]
        if n > 1000 or 261 + 8 * n > len(v):
            return
        obj["opening_ids"] = list(struct.unpack_from(f"<{n}q", v, 261))
    return obj
