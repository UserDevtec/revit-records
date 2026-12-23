"""Read paired face coordinates from a limited subset of cached type geometry."""

import math, re, struct
from collections import defaultdict
from mesh import extrude


def frames(v, tapered=None):
    found = {}
    for m in re.finditer(rb"\x04\x00\x08\x00", v):
        j = m.start()
        if j + 158 > len(v):
            continue
        pos = j + 8 + (2 if v[j + 8 : j + 10] == b"\x7f\x05" else 0)
        key = struct.unpack_from("<I", v, pos)[0]
        if not 0 < key < 100000:
            continue
        # Older samples include a repeated frame header 69 bytes later.
        offset = pos + 78
        if v[pos + 61 : pos + 65] == b"\x04\x00\x08\x00":
            offset += 102
        elif v[pos + 61 : pos + 65] == bytes.fromhex("04060808"):
            offset += 104
        elif v[pos + 61 : pos + 65] == bytes.fromhex("04800800"):
            # Extended face header found on the inside faces of frames.
            offset += 226
        if offset + 72 > len(v) or v[offset - 1] != 1:
            continue
        data = struct.unpack_from("<9d", v, offset)
        o, u, w = data[:3], data[3:6], data[6:]
        if not (
            all(abs(t) < 1e5 for t in o)
            and unit(u)
            and unit(w)
            and abs(sum(a * b for a, b in zip(u, w))) < 1e-8
        ):
            continue
        cylinder = None
        if offset + 104 <= len(v):
            extra = struct.unpack_from("<4d", v, offset + 72)
            if unit(extra[:3]) and v[offset + 100 : offset + 102] == bytes.fromhex(
                "7d08"
            ):
                cylinder = (*extra[:3], 0.0, 0.0)
            elif unit(extra[:3]) and 0 < extra[3] < 1000:
                cylinder = extra
        if (
            tapered is not None
            and cylinder is None
            and offset + 104 <= len(v)
            and v[offset + 100 : offset + 102] == bytes.fromhex("8b07")
            and unit(extra[:3])
        ):
            tapered[key] = extra[:3]
        found[key] = (o, u, w, cylinder)
    return found


def unit(vec):
    return abs(math.hypot(*vec) - 1) < 1e-8


def project(frame, uv, cone=False):
    origin, u, w, cyl = frame
    x, y = uv
    if cyl:
        if len(cyl) == 7:
            radius = cyl[3] + y * cyl[4]
            axial = cyl[5] + y * cyl[6]
            return [
                (o + radius * (a * math.cos(x) + b * math.sin(x)) + c * axial) * 304.8
                for o, a, b, c in zip(origin, u, w, cyl)
            ]
        if len(cyl) == 5:
            radius = cyl[3] + cyl[4] * math.cos(y)
            axial = cyl[4] * math.sin(y)
            return [
                (o + radius * (a * math.cos(x) + b * math.sin(x)) + c * axial) * 304.8
                for o, a, b, c in zip(origin, u, w, cyl)
            ]
        # A cone uses the same frame but stores the half-angle instead of
        # radius. Its second UV coordinate measures distance from the apex.
        radius = y * math.sin(cyl[3]) if cone else cyl[3]
        axial = y * math.cos(cyl[3]) if cone else y
        return [
            (o + radius * (a * math.cos(x) + b * math.sin(x)) + c * axial) * 304.8
            for o, a, b, c in zip(origin, u, w, cyl)
        ]
    return [(o + a * x + b * y) * 304.8 for o, a, b in zip(origin, u, w)]


def rings(paths):
    result = []
    while paths:
        ring = paths.pop()
        while math.dist(ring[0], ring[-1]) > 1e-6:
            for i, path in enumerate(paths):
                if math.dist(ring[-1], path[0]) < 1e-6:
                    ring.extend(path[1:])
                elif math.dist(ring[-1], path[-1]) < 1e-6:
                    ring.extend(path[-2::-1])
                else:
                    continue
                paths.pop(i)
                break
            else:
                return []
        result.append(ring[:-1])
    return result


def wall_frames(v, tapered=None):
    """Wall endpoints may share a record with adjacent planar frames."""
    p = frames(v, tapered)
    for m in re.finditer(rb"\x04\x00\x08\x00", v):
        j = m.start()
        pos = j + 8 + 2 * (v[j + 8 : j + 10] == b"\x7f\x05")
        if pos + 150 > len(v):
            continue
        key = struct.unpack_from("<I", v, pos)[0]
        if not 0 < key < 100000:
            continue
        for delta in [78, 180, 182, 82, 184, 186, 256, 294, 304, 333, 171, 315]:
            offset = pos + delta
            for k in range(64):
                if offset + 72 > len(v) or v[offset - 1] != 1:
                    break
                data = struct.unpack_from("<9d", v, offset)
                o, u, w = data[:3], data[3:6], data[6:]
                if not (
                    all(abs(t) < 1e5 for t in o)
                    and unit(u)
                    and unit(w)
                    and abs(sum(a * b for a, b in zip(u, w))) < 1e-8
                ):
                    break
                if k:
                    p[key + k - 1] = (*p[key + k - 1][:3], None)
                p.setdefault(key + k, (o, u, w, None))
                offset += 105
            if offset > pos + delta:
                break
    return p


def repair_frames(v, planes, pattern):
    """Match unlabelled planar frames by checking both sides of shared edges."""
    links = []
    valid = set()
    for m in re.finditer(pattern, v):
        j = m.start()
        if j + 96 > len(v):
            continue
        a, b, e, d, f, g, n = struct.unpack_from("<7I", v, j + 4)
        if not (
            a and b and e and d and f and g and n <= 4096 and j + 96 + 32 * n <= len(v)
        ):
            continue
        points = [struct.unpack_from("<4d", v, j + 32 + 32 * k) for k in (n, n + 1)]
        if not all(abs(x) < 1e5 for q in points for x in q):
            continue
        if (
            a in planes
            and b in planes
            and all(
                math.dist(project(planes[a], q[:2]), project(planes[b], q[2:])) < 0.05
                for q in points
            )
        ):
            valid.update((a, b))
        links.append((a, b, points))
    unknown = {i for a, b, _ in links for i in (a, b)} - valid
    if not unknown:
        return
    options = []
    for m in re.finditer(b"\x01", v):
        j = m.end()
        if j + 72 > len(v):
            break
        x = struct.unpack_from("<9d", v, j)
        if (
            unit(x[3:6])
            and unit(x[6:])
            and abs(sum(a * b for a, b in zip(x[3:6], x[6:]))) < 1e-8
            and all(abs(t) < 1e5 for t in x[:3])
        ):
            options.append((x[:3], x[3:6], x[6:], None))
    if len(options) * len(unknown) > 250000:
        return
    while unknown:
        samples = defaultdict(list)
        for a, b, points in links:
            for i, k, pos in ((a, b, 0), (b, a, 2)):
                if i in unknown and k in valid:
                    samples[i].extend(
                        (q[pos : pos + 2], project(planes[k], q[2 - pos : 4 - pos]))
                        for q in points
                    )
        found = set()
        for i, pairs in samples.items():
            if len(pairs) < 4:
                continue
            for frame in options:
                if all(math.dist(project(frame, uv), pt) < 0.05 for uv, pt in pairs):
                    planes[i] = frame
                    found.add(i)
                    break
        if not found:
            break
        unknown -= found
        valid.update(found)


def surface_mesh(
    v,
    wall=False,
    embedded=False,
    repair=False,
    mullion=False,
    plumbing=False,
    recover_tapers=False,
):
    tapered = {} if recover_tapers and wall else None
    planes = wall_frames(v, tapered) if wall else frames(v)
    if not planes:
        return []
    hidden_edges = defaultdict(int)
    modes = {}
    paths = defaultdict(list)
    adjacent = defaultdict(set)
    pattern = (
        rb"(?:[\x04\xe4]\x82|\x24\x83)\x08\x00" if wall else rb"[\x04\xe4]\x82\x08\x00"
    )
    if embedded:
        pattern = rb"[\x04\xe4]\x02\x08\x00"
    if repair:
        repair_frames(v, planes, pattern)
    seams = []
    for m in re.finditer(pattern, v):
        j = m.start()
        if j + 96 > len(v):
            continue
        a, b, e, d, f, g, n = struct.unpack_from("<7I", v, j + 4)
        # Discard obsolete unlinked construction edges in wall caches.
        if wall and not (e and d and f and g):
            continue
        if a not in planes or b not in planes or n > 4096 or j + 96 + 32 * n > len(v):
            continue
        points = [
            struct.unpack_from("<4d", v, j + 32 + 32 * k) for k in [n, *range(n), n + 1]
        ]
        if not all(abs(x) < 1e5 for t in points for x in t):
            continue

        seams.append((a, b, points, j))
        # Infer the signed minor radius of a toroidal bend from a shared
        # circular edge on a cylinder. Validate the entire seam before use.
        for first, second, idx in ((a, b, 0), (b, a, 2)):
            origin, u, w, extra = planes[first]
            other = planes[second][-1]
            if not (
                extra
                and len(extra) == 5
                and extra[3] == 0
                and other
                and len(other) == 4
            ):
                continue
            for sign in (-1, 1):
                minor = sign * other[3]
                q = points[0]
                x, y = q[idx : idx + 2]
                adj = project(planes[second], q[2 - idx : 4 - idx])
                major = sum(
                    (val / 304.8 - o) * (aa * math.cos(x) + bb * math.sin(x))
                    for val, o, aa, bb in zip(adj, origin, u, w)
                ) - minor * math.cos(y)
                axial = sum(
                    (val / 304.8 - o) * c for val, o, c in zip(adj, origin, extra)
                ) - minor * math.sin(y)
                center = (
                    origin
                    if plumbing
                    else tuple(o + axial * c for o, c in zip(origin, extra))
                )
                trial = center, u, w, (*extra[:3], major, minor)
                if major > abs(minor) and all(
                    math.dist(
                        project(trial, q[idx : idx + 2]),
                        project(planes[second], q[2 - idx : 4 - idx]),
                    )
                    < 0.05
                    for q in points
                ):
                    planes[first] = trial
                    break
    if recover_tapers:
        fit_bends(planes, seams)
    if tapered:
        fit_tapers(planes, seams, tapered)
    fitted = fit_rims(planes, seams) if plumbing else set()
    for a, b, points, j in seams:
        if any(
            planes[k][-1] and len(planes[k][-1]) == 5 and not planes[k][-1][3]
            for k in (a, b)
        ):
            continue

        # Decide the surface class by agreement on both sides of the
        # complete edge. Reuse that decision for every edge of this face.
        def options(key):
            if key in modes:
                return (modes[key],)
            cyl = planes[key][-1]
            return (
                (False, True)
                if cyl and len(cyl) == 4 and cyl[3] < math.pi / 2
                else (False,)
            )

        match = next(
            (
                (ca, cb)
                for ca in options(a)
                for cb in options(b)
                if all(
                    math.dist(
                        project(planes[a], q[:2], ca), project(planes[b], q[2:], cb)
                    )
                    <= 0.05
                    for q in points
                )
            ),
            None,
        )
        if match is None:
            continue
        if mullion and v[j] == 0xE4:
            hidden_edges[a] += 1
            # Direction matters. On trimmed members the second face
            # can be a visible replacement cut, even on a fully marked loop.
        modes[a], modes[b] = match
        adjacent[a].add(b)
        adjacent[b].add(a)
        paths[a].append([q[:2] for q in points])
        paths[b].append([q[2:] for q in points])
    # A single type may cache alternate solids. Preserve connected components
    # so the instance bounds can reject an entire incompatible solid.
    components = []
    remaining = set(paths)
    while remaining:
        seed = min(remaining)
        stack, group = [seed], {}
        while stack:
            key = stack.pop()
            if key in remaining:
                remaining.remove(key)
                group[key] = paths[key]
                stack.extend(sorted(adjacent[key]))
        # Keep seam edges for adjoining faces, omit only fully flagged end caps.
        if mullion:
            group = {
                k: edges
                for k, edges in group.items()
                if not (
                    len(edges) >= 3
                    and hidden_edges[k] == len(edges)
                    and planes[k][-1] is None
                    and abs(planes[k][1][2]) < 1e-8
                    and abs(planes[k][2][2]) < 1e-8
                )
            }
        if fitted.intersection(group):
            # A neighbouring spline may be unsupported. Keep only faces
            # with closed boundaries, never bridge the missing spline.
            group = {
                k: edges
                for k, edges in group.items()
                if rings([list(e) for e in edges])
            }
        faces = component_mesh(planes, group, modes)
        if faces:
            components.append(faces)
    return components


def component_mesh(planes, paths, modes):
    result = []
    for key, edges in paths.items():
        frame = planes[key]
        faces = None
        if frame[-1] and len(frame[-1]) == 7:
            # Join the two sampled rails directly. Interpolating a trim
            # in UV would bulge past a planar wrench flat.
            rails = [
                sorted(edge) for edge in edges if abs(edge[0][0] - edge[-1][0]) > 1e-7
            ]
            if len(rails) < 2:
                return []
            rail = max(rails, key=lambda r: r[-1][0] - r[0][0])
            rails.remove(rail)
            other = sorted(rails, key=lambda r: r[0][0])
            if any(math.dist(a[-1], b[0]) > 1e-6 for a, b in zip(other, other[1:])):
                return []
            opposite = other[0] + [q for edge in other[1:] for q in edge[1:]]
            if any(abs(rail[i][0] - opposite[i][0]) > 1e-6 for i in [0, -1]):
                return []
            a = b = 0
            while a + 1 < len(rail) or b + 1 < len(opposite):
                tri = [rail[a], opposite[b]]
                if b + 1 == len(opposite) or (
                    a + 1 < len(rail) and rail[a + 1][0] < opposite[b + 1][0]
                ):
                    a += 1
                    tri.append(rail[a])
                else:
                    b += 1
                    tri.append(opposite[b])
                result.append([project(frame, point) for point in tri])
            continue
        if frame[-1] and len(frame[-1]) == 5:
            loops = rings(edges)
            if len(loops) != 1:
                return []
            xs, ys = zip(*loops[0])
            if (
                max(xs) - min(xs) > math.tau + 0.01
                or max(ys) - min(ys) > math.tau + 0.01
            ):
                return []
            # Use stored trim samples on both sides of a bent tube.
            low, high = min(ys), max(ys)
            if max(xs) - min(xs) < 2 and high - low > 3:
                left, right = [], []
                for x, y in loops[0]:
                    if abs(x - min(xs)) < 1e-6:
                        left.append((y, x))
                    elif abs(x - max(xs)) < 0.04:
                        right.append((y, x))
                left.sort()
                right.sort()
                if (
                    len(left) >= 3
                    and len(right) >= 3
                    and all(
                        abs(side[0][0] - low) < 1e-6 and abs(side[-1][0] - high) < 1e-6
                        for side in [left, right]
                    )
                ):
                    import bisect

                    def edge_at(side, y):
                        i = max(1, min(len(side) - 1, bisect.bisect_left(side, (y,))))
                        (a, b), (c, d) = side[i - 1 : i + 1]
                        return b + (d - b) * (y - a) / (c - a) if c > a else b

                    def sample(t, y):
                        return project(
                            frame,
                            ((1 - t) * edge_at(left, y) + t * edge_at(right, y), y),
                        )

                    yy = sorted({y for y, x in left + right} | {(low + high) / 2})
                    for lo, hi in zip(yy, yy[1:]):
                        for j in range(5):
                            result.append(
                                [
                                    sample(j / 5, lo),
                                    sample((j + 1) / 5, lo),
                                    sample((j + 1) / 5, hi),
                                    sample(j / 5, hi),
                                ]
                            )
                    continue
            if not all(
                min(
                    abs(x - min(xs)),
                    abs(x - max(xs)),
                    abs(y - min(ys)),
                    abs(y - max(ys)),
                )
                < 1e-6
                for x, y in loops[0]
            ):
                return []

            def samples(vals):
                n = max(1, math.ceil((max(vals) - min(vals)) * 10 / math.pi))
                return [
                    min(vals) + j * (max(vals) - min(vals)) / n for j in range(n + 1)
                ]

            xx, yy = samples(xs), samples(ys)
            for x1, x2 in zip(xx, xx[1:]):
                for y1, y2 in zip(yy, yy[1:]):
                    result.append(
                        [
                            project(frame, point)
                            for point in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
                        ]
                    )
            continue
        arcs = [edge for edge in edges if len(edge) > 2]
        if (
            frame[-1]
            and len(edges) == 4
            and len(arcs) == 2
            and len(arcs[0]) == len(arcs[1])
        ):
            a, b = arcs
            if abs(a[0][0] - b[-1][0]) < abs(a[0][0] - b[0][0]):
                b = b[::-1]
            if all(abs(u[0] - w[0]) <= 1e-6 for u, w in zip(a, b)):
                faces = [[a[i], a[i + 1], b[i + 1], b[i]] for i in range(len(a) - 1)]
        if faces is None:
            loops = rings(edges)
            if not loops:
                return []
            # Shared endpoints can differ by a few floating point bits.
            loops = [[(round(x, 10), round(y, 10)) for x, y in loop] for loop in loops]
            faces = extrude(loops, 0, 0)
        for face in faces:
            result.append([project(frame, point[:2], modes[key]) for point in face])
    return result


def indexed_mesh(v):
    """Read the indexed light distribution from a cached mesh record."""
    result = []
    for match in re.finditer(rb"\x02\x00{15}", v):
        pos = match.end()
        if pos + 4 > len(v):
            continue
        count = struct.unpack_from("<I", v, pos)[0]
        offset = pos + 4 + 12 * count
        if not 1 <= count <= 100000 or offset + 4 > len(v):
            continue
        n = struct.unpack_from("<I", v, offset)[0]
        end = offset + 4 + n * 12
        if (
            not 3 <= n <= 65536
            or end + 4 + count * 6 > len(v)
            or struct.unpack_from("<I", v, end)[0] != count
        ):
            continue
        points = [
            [x * 304.8 for x in pt]
            for pt in struct.iter_unpack("<3f", v[offset + 4 : end])
        ]
        if not all(abs(x) < 1e7 for p in points for x in p):
            continue
        indices = list(struct.iter_unpack("<3H", v[end + 4 : end + 4 + count * 6]))
        if max(map(max, indices)) < n:
            result.extend([points[j] for j in tri] for tri in indices)
    return result


def fit_rims(planes, seams):
    # Recover a circular profile from two parallel section rings. Each ring
    # supplies a radius and an axial height from the neighbouring surface.
    fitted = set()
    sections = defaultdict(list)
    for a, b, points, _ in seams:
        for key, other, i in ((a, b, 0), (b, a, 2)):
            o, u, w, c = planes[key]
            side = planes[other][-1]
            if not c or len(c) != 5 or (side and len(side) != 4):
                continue
            if len(points) < 3 or any(
                abs(q[i + 1] - points[0][i + 1]) > 1e-6 for q in points
            ):
                continue
            samples = []
            for q in points:
                x, y = q[i : i + 2]
                adj = project(planes[other], q[2 - i : 4 - i])
                delta = [val / 304.8 - origin for val, origin in zip(adj, o)]
                radius = sum(
                    d * (a1 * math.cos(x) + a2 * math.sin(x))
                    for d, a1, a2 in zip(delta, u, w)
                )
                z = sum(d * t for d, t in zip(delta, c))
                samples.append((x, y, radius, z, adj))
            sections[key].append(samples)
    for key, rows in sections.items():
        if len(rows) != 2:
            continue
        o, u, w, c = planes[key]
        (_, a, r, z, _), (_, b, s, h, _) = rows[0][0], rows[1][0]
        if abs(math.cos(a) - math.cos(b)) < 1e-5:
            continue
        minor = (r - s) / (math.cos(a) - math.cos(b))
        major = r - minor * math.cos(a)
        shift = z - minor * math.sin(a)
        center = tuple(v + shift * t for v, t in zip(o, c))
        trial = center, u, w, (*c[:3], major, minor)
        if (
            abs(minor) < 100
            and abs(major) > 1e-6
            and all(
                math.dist(project(trial, (x, y)), adj) < 0.05
                for row in rows
                for x, y, _, _, adj in row
            )
        ):
            planes[key] = trial
            fitted.add(key)
    return fitted


def fit_tapers(planes, seams, tapered):
    # Meridian distance is affine in both radius and height. Project
    # adjacent planar edges onto the local radial and axial directions.
    samples = defaultdict(list)
    for a, b, points, _ in seams:
        for k, neighbor, j in ((a, b, 0), (b, a, 2)):
            if k not in tapered or neighbor in tapered or planes[neighbor][-1]:
                continue
            o, u, w, _ = planes[k]
            for q in points:
                x, y = q[j : j + 2]
                pt = project(planes[neighbor], q[2 - j : 4 - j])
                delta = [val / 304.8 - origin for val, origin in zip(pt, o)]
                r = sum(
                    d * (ax * math.cos(x) + bx * math.sin(x))
                    for d, ax, bx in zip(delta, u, w)
                )
                z = sum(d * c for d, c in zip(delta, tapered[k]))
                samples[k].append((y, r, z, x, pt))
    for k, row in samples.items():
        if len(row) < 6:
            continue
        y, r, z, _, _ = min(row)
        t, s, h, _, _ = max(row)
        if t - y < 1e-6:
            continue
        dr, dz = (s - r) / (t - y), (h - z) / (t - y)
        if not unit((dr, dz)):
            continue
        trial = (*planes[k][:3], (*tapered[k], r - y * dr, dr, z - y * dz, dz))
        if all(math.dist(project(trial, (x, b)), pt) < 0.05 for b, _, _, x, pt in row):
            planes[k] = trial


def fit_bends(planes, seams):
    # A bent round bar can terminate in two planar caps. Recover both
    # radii from a complete sampled semicircle and verify its opposite end.
    rims = defaultdict(list)
    for a, b, points, _ in seams:
        for k, neighbor, j in ((a, b, 0), (b, a, 2)):
            o, u, w, c = planes[k]
            if not c or len(c) != 5 or c[3] or planes[neighbor][-1] or len(points) < 5:
                continue
            if abs(abs(points[0][j + 1] - points[-1][j + 1]) - math.pi) > 1e-5:
                continue
            samples = []
            for q in points:
                x, y = q[j : j + 2]
                pt = project(planes[neighbor], q[2 - j : 4 - j])
                radial = sum(
                    (val / 304.8 - origin) * (a1 * math.cos(x) + a2 * math.sin(x))
                    for val, origin, a1, a2 in zip(pt, o, u, w)
                )
                samples.append((x, y, radial, pt))
            rims[k].append(samples)
    for k, rows in rims.items():
        if len(rows) != 2:
            continue
        o, u, w, c = planes[k]
        _, a, r, _ = rows[0][0]
        _, b, s, _ = rows[0][-1]
        if abs(math.cos(a) - math.cos(b)) < 1e-6:
            continue
        minor = (r - s) / (math.cos(a) - math.cos(b))
        major = r - minor * math.cos(a)
        trial = o, u, w, (*c[:3], major, minor)
        if major > abs(minor) > 1e-6 and all(
            math.dist(project(trial, (x, y)), pt) < 0.05
            for row in rows
            for x, y, _, pt in row
        ):
            planes[k] = trial
