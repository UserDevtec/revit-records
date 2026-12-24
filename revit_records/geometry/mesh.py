"""Build approximate display meshes in millimetres, independent of the Revit API."""

import math
from collections import defaultdict


def pairs(points):
    return zip(points, points[1:] + points[:1])


def extrude(loops, low, high):
    # Vertical strips implement even-odd fill, including interior rings.
    edges = [(a, b) for ring in loops for a, b in pairs(ring)]
    xs = sorted({a[0] for a, b in edges})
    if len(xs) * len(edges) > 2_000_000:
        return []

    def y(edge, x):
        (u, v), (s, t) = edge
        return v + (t - v) * (x - u) / (s - u)

    faces = []
    for left, right in zip(xs, xs[1:]):
        mid = (left + right) / 2
        cross = sorted(
            [e for e in edges if min(e[0][0], e[1][0]) < mid < max(e[0][0], e[1][0])],
            key=lambda e: y(e, mid),
        )
        if len(cross) % 2:
            return []
        for lower, upper in zip(cross[::2], cross[1::2]):
            strip = [
                (left, y(lower, left)),
                (right, y(lower, right)),
                (right, y(upper, right)),
                (left, y(upper, left)),
            ]
            faces.append([(x, b, high) for x, b in strip])
            if low != high:
                faces.append([(x, b, low) for x, b in reversed(strip)])
    if low != high:
        for i, ring in enumerate(loops):
            signed = sum(a[0] * b[1] - a[1] * b[0] for a, b in pairs(ring))
            for a, b in pairs(ring):
                if (signed < 0) != (i > 0):
                    a, b = b, a
                faces.append([(*a, low), (*b, low), (*b, high), (*a, high)])
    return faces


def profile(r, low, high):
    return extrude([r["outline_mm"]] + r.get("holes_mm", []), low, high)


def wall(r, cuts):
    if not r.get("width_mm"):
        return []
    x, y, z = r["start_mm"]
    z += r.get("base_offset_mm") or 0
    h = r["height_mm"]
    w = r["width_mm"] / 2
    length = r["length_mm"]
    if "radius_mm" in r:
        a, b, _ = r["center_mm"]
        start = math.atan2(y - b, x - a)
        n = max(8, math.ceil(abs(r["sweep_rad"]) * 36))
        angles = [start + r["sweep_rad"] * i / n for i in range(n + 1)]
        ring = [
            (a + rad * math.cos(t), b + rad * math.sin(t))
            for rad, seq in [
                (r["radius_mm"] + w, angles),
                (r["radius_mm"] - w, reversed(angles)),
            ]
            for t in seq
        ]
        return extrude([ring], z, z + h)
    if length <= 0:
        return []
    u, v, _ = r["end_mm"]
    dx, dy = (u - x) / length, (v - y) / length
    lo, hi = r.get("joined_span_mm", [0, length])
    loops = [[(lo, 0), (hi, 0), (hi, h), (lo, h)]]
    for cut in cuts:
        (x1, y1, z1), (x2, y2, z2) = cut["corners_mm"]
        lo, hi = sorted([(x1 - x) * dx + (y1 - y) * dy, (x2 - x) * dx + (y2 - y) * dy])
        if lo >= 0 and hi <= length and z <= z1 < z2 <= z + h:
            loops.append([(lo, z1 - z), (hi, z1 - z), (hi, z2 - z), (lo, z2 - z)])
    # Split the lower edge around doorways so no sill spans the opening.
    ground = sorted((ring[0][0], ring[1][0]) for ring in loops[1:] if ring[0][1] == 0)
    faces = extrude(loops, -w, w)
    if ground:
        faces = [face for face in faces if not all(pt[1] == 0 for pt in face)]
        cursor = loops[0][0][0]
        for left, right in ground + [(loops[0][1][0], loops[0][1][0])]:
            if left > cursor:
                faces.append(
                    [(cursor, 0, -w), (left, 0, -w), (left, 0, w), (cursor, 0, w)]
                )
            cursor = right
    return [
        [(x + t * dx + d * dy, y + t * dy - d * dx, z + e) for t, e, d in face]
        for face in faces
    ]


def run_mesh(r):
    start, end = r["start_mm"], r["end_mm"]
    d = [(b - a) / r["length_mm"] for a, b in zip(start, end)]
    scale = math.hypot(*d[:2])
    u = (-d[1] / scale, d[0] / scale, 0) if scale else (1, 0, 0)
    v = (
        d[1] * u[2] - d[2] * u[1],
        d[2] * u[0] - d[0] * u[2],
        d[0] * u[1] - d[1] * u[0],
    )
    diameter = r.get("diameter_mm") or r.get("outside_diameter_mm")
    if diameter:
        cross = [
            (
                diameter / 2 * math.cos(i * math.tau / 32),
                diameter / 2 * math.sin(i * math.tau / 32),
            )
            for i in range(32)
        ]
    else:
        w, h = r["width_mm"] / 2, r["height_mm"] / 2
        cross = [(-w, -h), (w, -h), (w, h), (-w, h)]
    rings = [
        [[p + a * x + b * y for p, a, b in zip(pt, u, v)] for x, y in cross]
        for pt in (start, end)
    ]
    return [rings[0][::-1], rings[1]] + [
        [a, b, e, c] for (a, b), (c, e) in zip(*map(pairs, rings))
    ]


def detail_solids(components, category):
    """Skip a coarse alternative only if it shares the detailed body's footprint or taper."""

    def vertices(part):
        return [v for f in part for v in f]

    def bounds(points):
        return [(min(axis), max(axis)) for axis in zip(*points)]

    first, *rest = components
    main = vertices(first)
    span = bounds(main)
    result = [first]
    for part in rest:
        pts = vertices(part)
        other = bounds(pts)
        if category == "Plumbing Equipment" and len(first) > 6 and len(part) == 6:
            # Simplified box sharing the base and four sides of a detailed body.
            if (
                all(
                    abs(a - b) < 0.01
                    for a, b in zip(sum(span, ())[:5], sum(other, ())[:5])
                )
                and other[2][1] <= span[2][1] + 0.01
            ):
                if all(
                    min(abs(x - a), abs(x - b)) < 0.01
                    for v in pts
                    for x, (a, b) in zip(v, other)
                ):
                    continue
        if category == "Site" and len(first) > 20 and len(part) > 20:
            # A second representation can terminate at grade on the same cone.
            z0, z1 = span[2]
            if z0 < other[2][0] < z1 and abs(other[2][1] - z1) < 0.01:
                base = span[0][1]
                top = max(x for x, y, z in main if abs(z - z1) < 0.01)
                if 0 < top < base and all(
                    abs(
                        (x * x + y * y) ** 0.5
                        - (base + (top - base) * (z - z0) / (z1 - z0))
                    )
                    < 0.02
                    for x, y, z in main + pts
                ):
                    continue
        result.append(part)
    return result


def family_mesh(r):
    # Definition members are in the group's local coordinate system. Placed
    # instances have their own records, including for array groups.
    if "group_definition_id" in r:
        return []
    result = []
    cache = r.get("_faces")
    components = cache or [
        [face for form in r.get("local_extrusions", []) for face in make(form, [])]
    ]
    if (
        cache
        and len(components) > 1
        and r.get("category") in ("Site", "Plumbing Equipment")
    ):
        components = detail_solids(components, r["category"])
    if cache and r.get("category") == "Doors" and len(components) > 2:
        switches = {p["name"]: p["value"] for p in r.get("instance_parameters", [])}
        modes = (switches.get("Masonry Frame"), switches.get("Dry Wall Frame"))
        if modes in ((1, 0), (0, 1)):
            # A glazed leaf can precede both alternative frames. The
            # first solid then fits strictly inside the frame in height.
            heights = [
                max(pt[2] for f in g for pt in f) - min(pt[2] for f in g for pt in f)
                for g in components[:3]
            ]
            start = int(
                heights[0] < heights[2]
                and heights[0] < heights[1]
                and heights[1] > heights[2]
            )
            components = (
                components[:start]
                + [components[start + modes[0]]]
                + components[start + 2 :]
            )
            r["geometry_variant"] = "Masonry Frame" if modes[0] else "Dry Wall Frame"
    box = r.get("bounds_3d_mm")
    margin = 5 if any(f.get("circles") for f in r.get("local_extrusions", [])) else 0.1
    if r.get("symbol_faces"):
        # A sampled cylinder can overshoot its stored chord envelope.
        margin = 1.5
    skipped = False
    compatible = []
    for local in components:
        placed = [
            [
                [
                    s + sum(a * b for a, b in zip(axis, p))
                    for s, axis in zip(r["origin_mm"], r["basis_rows"])
                ]
                for p in face
            ]
            for face in local
        ]
        if box and any(
            not a - margin <= x <= b + margin
            for f in placed
            for point in f
            for a, b, x in zip(*box, point)
        ):
            skipped = True
            continue
        compatible.append(placed)
        result.extend(placed)
    if (
        compatible
        and r.get("category") == "Generic Models"
        and any(
            p["storage"] == "Integer"
            and p["name"] in ("Picture Frame", "Sill")
            and p["value"] == 1
            for p in r.get("type_parameters", [])
        )
        and len(components) > 1
    ):
        # A labelled visibility switch may select one of several trim solids.
        switches = [p for p in r["type_parameters"] if p["storage"] == "Integer"]
        if (
            {p["name"] for p in switches} == {"Picture Frame", "Sill"}
            and len(switches) == 2
            and sum(p["value"] for p in switches) == 1
            and len(components) == 4
        ):
            if (
                next((p["value"] for p in switches if p["name"] == "Picture Frame"), 0)
                == 1
            ):
                result = compatible[0]
            else:
                result = [f for c in compatible[1:] for f in c]
            if result:
                r["geometry_source"] = "cached trim variant"
                return result
    if result and box and cache:
        # Some types cache alternative representations, with the same
        # footprint and thickness. Prefer the first representation when
        # all remaining components have coincident extrema.
        def extents(faces):
            return [
                (min(axis), max(axis))
                for axis in zip(*(p for face in faces for p in face))
            ]

        spans = [extents(faces) for faces in compatible]
        if (
            len(spans) > 1
            and not r.get("_profile_bodies")
            and all(
                abs(x - y) <= 0.01
                for span in spans[1:]
                for ends, ref in zip(span, spans[0])
                for x, y in zip(ends, ref)
            )
        ):
            result = compatible[0]
            r["geometry_variant"] = "first of coincident alternatives"
        elif skipped and any(
            abs(x - y) > margin
            for ends, ref in zip(extents(result), zip(*box))
            for x, y in zip(ends, ref)
        ):
            if r.get("category") != "Plumbing Fixtures":
                return []
            # Keep independent in-bounds faucet and basin components when
            # an optional drain assembly extends outside the instance.
            r["partial_geometry"] = True
    if result and "cut_length_mm" not in r:
        r["geometry_source"] = "cached surfaces" if cache else "embedded profile"
    return result


def make(r, cuts):
    kind = r["kind"]
    if kind != "FamilyInstance" and r.get("_faces"):
        return r["_faces"]
    if kind in ("StairsRun", "StairsSupport", "Railing"):
        from revit_records.geometry.flights import stair_mesh

        return stair_mesh(r)
    if kind == "AnalyticalOpening":
        return list(pairs(r["boundary_mm"]))
    if kind in ("EnergyAnalysisSurface", "EnergyAnalysisOpening", "AnalyticalPanel"):
        from revit_records.geometry.analytical import faces

        return faces(r["boundary_mm"], r.get("opening_boundaries_mm", ()))
    if kind == "Wall":
        return r.get("_faces") or wall(r, cuts)
    if kind == "Floor" and "thickness_mm" in r and not r.get("profile_unresolved"):
        return profile(r, r["top_mm"] - r["thickness_mm"], r["top_mm"])
    if kind in ("Ceiling", "FootPrintRoof") and "bounds_3d_mm" in r:
        a, b = r["bounds_3d_mm"]
        return profile(r, a[2], b[2])
    if kind == "Extrusion" and None not in (r["start_offset_mm"], r["end_offset_mm"]):
        z = r["elevation_mm"]
        return profile(r, z + r["start_offset_mm"], z + r["end_offset_mm"])
    if kind == "FamilyInstance":
        return family_mesh(r)
    if kind in ("Pipe", "Duct", "CableTray", "Conduit") and r["length_mm"] > 0:
        return run_mesh(r)
    if kind == "Grid" and "radius_mm" in r:
        x,y,z = r["center_mm"]
        a = math.atan2(r["start_mm"][1]-y, r["start_mm"][0]-x)
        n = max(16, math.ceil(abs(r["sweep_rad"])*36))
        points = [[x+r["radius_mm"]*math.cos(t), y+r["radius_mm"]*math.sin(t), z]
                  for t in (a+r["sweep_rad"]*i/n for i in range(n+1))]
        return [[a,b] for a,b in zip(points,points[1:])]
    if kind in ("Grid", "ModelLine", "AnalyticalMember"):
        return [[r["start_mm"], r["end_mm"]]]
    return []


def export(out, items):
    joins = defaultdict(list)
    for wall_row in items:
        if (
            wall_row["kind"] == "Wall"
            and wall_row.get("width_mm")
            and wall_row.get("bounds_3d_mm")
            and not wall_row.get("radius_mm")
        ):
            for j, key in enumerate(("start_mm", "end_mm")):
                joins[tuple(wall_row[key])].append((wall_row, j))
    for point, pair in joins.items():
        if len(pair) != 2:
            continue
        for (r, j), (other, k) in [pair, pair[::-1]]:
            a, b = r["start_mm"], r["end_mm"]
            axis = 0 if a[1] == b[1] else 1 if a[0] == b[0] else None
            if axis is None or other["start_mm"][axis] != other["end_mm"][axis]:
                continue
            sign = 1 if b[axis] > a[axis] else -1
            side = j if sign > 0 else 1 - j
            diff = abs(r["bounds_3d_mm"][side][axis] - point[axis])
            half = other["width_mm"] / 2
            if min(diff, abs(diff - half)) > 0.01:
                continue
            span = r.setdefault("joined_span_mm", [0, r["length_mm"]])
            span[j] += (1 if j else -1) * (half if diff > 0.01 else -half)
    cuts = defaultdict(list)
    for r in items:
        if r["kind"] == "Opening":
            cuts[r["host"]].append(r)
        if (
            r.get("host")
            and r.get("category") in ("Doors", "Windows")
            and all(r.get(k) != None for k in ("sill_mm", "width_mm", "height_mm"))
        ):
            x, y, z = r["origin_mm"]
            u, v, _ = [axis[0] for axis in r["basis_rows"]]
            half = r["width_mm"] / 2
            z += r["sill_mm"]
            cuts[r["host"]].append(
                dict(
                    corners_mm=[
                        [x - u * half, y - v * half, z],
                        [x + u * half, y + v * half, z + r["height_mm"]],
                    ]
                )
            )
    meshes = {}
    with (out / "geometry.obj").open("w", encoding="ascii") as f:
        f.write("# Offline geometry, millimetres, experimental. No bounding proxies.\n")
        count = 0
        for r in items:
            faces = make(r, cuts[r["id"]])
            light = r.pop("_photometric", None)
            if light:
                extra = family_mesh(dict(r, _faces=[light]))
                if extra:
                    r["photometric_start"] = len(faces)
                    faces = faces + extra
            if not faces:
                continue
            vertices = {}
            elements = []
            finishes = r.pop("_finish_ids", [])
            mapped = []
            for index, face in enumerate(faces):
                if index == r.get("photometric_start"):
                    r["photometric_start_index"] = len(elements)
                ids = []
                for pt in face:
                    key = tuple(round(x, 4) for x in pt)
                    idx = vertices.setdefault(key, len(vertices))
                    if idx not in ids:
                        ids.append(idx)
                if len(ids) >= 3 or len(ids) == len(face) == 2:
                    elements.append(ids)
                    if index < len(finishes):
                        mapped.append(finishes[index])
            if not elements:
                continue
            meshes[r["id"]] = [list(vertices), elements]
            if len(mapped) == len(elements) and any(mapped):
                r["face_material_ids"] = mapped
            f.write(f"o {r['kind']}_{r['id']}\n")
            for x, y, z in vertices:
                f.write(f"v {x} {y} {z}\n")
            for ids in elements:
                f.write(
                    ("l " if len(ids) == 2 else "f ")
                    + " ".join(str(count + 1 + i) for i in ids)
                    + "\n"
                )
            count += len(vertices)
    return meshes


def wall_quantities(row):
    """Estimate net area and volume only for parallel, equally sized sides."""
    from revit_records.geometry.measure import area

    if row.get("radius_mm") or not row.get("_faces") or not row.get("width_mm"):
        return
    a, b = row["start_mm"], row["end_mm"]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if not length:
        return
    flat = []
    for face in row["_faces"]:
        distances = [(x * dy - y * dx) / length for x, y, z in face]
        if max(distances) - min(distances) < 0.001:
            flat.append((sum(distances) / len(distances), area(face)))
    if not flat:
        return
    lo = min(t[0] for t in flat)
    hi = max(t[0] for t in flat)
    if abs(hi - lo - row["width_mm"]) > 0.01:
        return
    left, right = [sum(s for d, s in flat if abs(d - k) < 0.001) for k in (lo, hi)]
    if not left or abs(left - right) > 0.01:
        return
    row["estimated_net_area_ft2"] = left / 304.8**2
    row["estimated_volume_ft3"] = left * (hi - lo) / 304.8**3
