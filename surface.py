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
            if unit(extra[:3]) and 0 < extra[3] < 1000:
                cylinder = extra
        found[key] = (o, u, w, cylinder)
    return found


def unit(vec):
    return abs(math.hypot(*vec) - 1) < 1e-8


def project(frame, uv, cone=False):
    origin, u, w, cyl = frame
    x, y = uv
    if cyl:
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


def surface_mesh(v):
    planes = frames(v)
    if not planes:
        return []
    modes = {}
    paths = defaultdict(list)
    adjacent = defaultdict(set)
    for m in re.finditer(rb"[\x04\xe4]\x82\x08\x00", v):
        j = m.start()
        if j + 96 > len(v):
            continue
        a, b, _, _, _, _, n = struct.unpack_from("<7I", v, j + 4)
        if a not in planes or b not in planes or n > 4096 or j + 96 + 32 * n > len(v):
            continue
        points = [
            struct.unpack_from("<4d", v, j + 32 + 32 * k) for k in [n, *range(n), n + 1]
        ]
        if not all(abs(x) < 1e5 for t in points for x in t):
            continue

        # Decide the surface class by agreement on both sides of the
        # complete edge. Reuse that decision for every edge of this face.
        def options(key):
            if key in modes:
                return (modes[key],)
            cyl = planes[key][-1]
            return (False, True) if cyl and cyl[3] < math.pi / 2 else (False,)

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
        faces = component_mesh(planes, group, modes)
        if faces:
            components.append(faces)
    return components


def component_mesh(planes, paths, modes):
    result = []
    for key, edges in paths.items():
        frame = planes[key]
        faces = None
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
