"""Read paired face coordinates from a limited subset of cached type geometry."""

import math, re, struct
from collections import defaultdict
from mesh import extrude


def frames(v):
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
        found[key] = (o, u, w, cylinder)
    return found


def unit(vec):
    return abs(math.hypot(*vec) - 1) < 1e-8


def project(frame, uv, cone=False):
    origin, u, w, cyl = frame
    x, y = uv
    if cyl:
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


def wall_frames(v):
    """Wall endpoints may share a record with adjacent planar frames."""
    p = frames(v)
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


def surface_mesh(v, wall=False, embedded=False, repair=False, mullion=False):
    planes = wall_frames(v) if wall else frames(v)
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
                trial = origin, u, w, (*extra[:3], major, minor)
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
        faces = component_mesh(planes, group, modes)
        if faces:
            components.append(faces)
    return components


def component_mesh(planes, paths, modes):
    result = []
    for key, edges in paths.items():
        frame = planes[key]
        faces = None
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
