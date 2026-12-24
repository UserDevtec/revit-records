"""Read paired face coordinates from a limited subset of cached type geometry."""

import math, re, struct
from collections import defaultdict
from revit_records.geometry.mesh import extrude


def frame_start(v, pos):
    # Face 1407 has the same low bytes as the optional class tag. A repeated
    # frame header at +61 confirms that these bytes belong to the ID.
    if v[pos : pos + 2] == b"\x7f\x05" and not v.startswith(
        b"\x04\x00\x08\x00\x7f\x05\x00\x00", pos + 61
    ):
        return pos + 2
    return pos


def frames(v, tapered=None):
    found = {}
    for m in re.finditer(rb"\x04\x00\x08\x00", v):
        j = m.start()
        if j + 158 > len(v):
            continue
        pos = frame_start(v, j + 8)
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
        if len(cyl) == 9:
            radial, height, rx, ry, zx, zy = cyl[3:]
            radius = radial + rx * math.cos(y) + ry * math.sin(y)
            axial = height + zx * math.cos(y) + zy * math.sin(y)
            return [
                (o + radius * (a * math.cos(x) + b * math.sin(x)) + c * axial) * 304.8
                for o, a, b, c in zip(origin, u, w, cyl)
            ]
        if len(cyl) == 1:
            return rail_point(cyl[0], x, y)
        if len(cyl) == 2:
            samples, shift = cyl
            pt = min(samples, key=lambda item: abs(item[0] - x))
            if abs(pt[0] - x) > 1e-6 or not -1e-6 <= y <= 1.000001:
                return [math.inf] * 3
            return [a + y * b for a, b in zip(pt[1], shift)]
        if len(cyl) == 3:
            return hermite_point(cyl, x, y)
        if len(cyl) == 8:
            low, high, a, b, _ = cyl[3:]
            h = high - low
            t = (y - low) / h

            def cubic(i):
                return (1 - t) ** 2 * (
                    (1 + 2 * t) * a[i] + t * h * a[i + 3]
                ) + t * t * ((3 - 2 * t) * b[i] + (t - 1) * h * b[i + 3])

            radius, axial = cubic(1), cubic(3)
            return [
                (o + radius * (i * math.cos(x) + j * math.sin(x)) + k * axial) * 304.8
                for o, i, j, k in zip(origin, u, w, cyl)
            ]
        if len(cyl) == 7:
            radius = cyl[3] + y * cyl[4]
            axial = cyl[5] + y * cyl[6]
            return [
                (o + radius * (a * math.cos(x) + b * math.sin(x)) + c * axial) * 304.8
                for o, a, b, c in zip(origin, u, w, cyl)
            ]
        if len(cyl) in (5, 6):
            if len(cyl) == 6:
                y += cyl[5]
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
        pos = frame_start(v, j + 8)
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


def face_finishes(data):
    """Map edge-loop references to material IDs in cached surface descriptors."""
    refs = {}
    for m in re.finditer(rb"....\x7f\x05\x00{4}", data, re.S):
        j = m.start()
        if j < 4 or data[j-2] != 8:
            continue
        if data[j+14:j+16] == b"\xa5\x08":
            pos = j + 20
        elif data[j+10:j+18] == bytes(8):
            pos = j + 18
        else:
            continue
        if pos + 8 <= len(data):
            refs[struct.unpack_from("<I", data, j)[0]] = struct.unpack_from("<q", data, pos)[0]
    return refs


def surface_mesh(
    v,
    wall=False,
    embedded=False,
    repair=False,
    mullion=False,
    plumbing=False,
    recover_tapers=False,
    family_symbol=False,
    trim_chords=False,
    direct_shape=False,
    extra_edges=False,
    shaft=False,
    symbol_details=False,
    finish_ids=None,
    freeform=False,
    patch_counts=None,
    active_faces=None,
):
    tapered = {} if recover_tapers and wall else None
    planes = wall_frames(v, tapered) if wall else frames(v)
    if recover_tapers and wall:
        planes.update(hermite_patches(v))
    if not planes:
        return []
    hidden_edges = defaultdict(int)
    modes = {}
    paths = defaultdict(list)
    adjacent = defaultdict(set)
    pattern = (
        rb"(?:[\x04\xe4]\x82|\x24\x83)\x08\x00" if wall else rb"[\x04\xe4]\x82\x08\x00"
    )
    if symbol_details:
        pattern = rb"[\x04\xe4][\x80\x82]\x08[\x00\x02]"
    if extra_edges:
        # Shape-edited slab facets and cylinder seams use additional edge flags.
        pattern = rb"(?:" + pattern + rb"|\x04\x83\x08\x00|\x04\x86\x08\x02)"
    if shaft:
        pattern = rb"[\x04\x24][\x82\x86]\x08[\x00\x40]"
    if direct_shape:
        pattern = rb"[\x04\xe4]\x80\x08\x00"
    if embedded:
        pattern = rb"[\x04\xe4]\x02\x08\x00"
    if freeform:
        # Split circular rims and longitudinal seams in imported family solids.
        pattern = rb"(?:[\x04\xe4\x24]\x82|\x24\x83|\x04[\xc2\x86])\x08[\x00\x02]"
    if repair:
        repair_frames(v, planes, pattern)
    if symbol_details or freeform:
        symbol_profiles(v, planes)
    elif family_symbol:
        symbol_meridians(v, planes)
    if family_symbol and len(v) < 1000000:
        symbol_rails(v, planes, pattern)
    if recover_tapers and wall:
        translated_rails(v, planes, pattern)
    seams = []
    refs = face_finishes(v) if finish_ids is not None else {}
    finishes = defaultdict(set)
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
        if refs:
            for key, link in ((a, e), (a, f), (b, d), (b, g)):
                if link in refs:
                    finishes[key].add(refs[link])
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
    if recover_tapers or family_symbol:
        fit_bends(planes, seams)
    if recover_tapers:
        fit_closed_rings(v, planes, seams)
    if tapered:
        fit_tapers(planes, seams, tapered)
    fitted = fit_rims(planes, seams) if plumbing else set()
    if freeform:
        if patch_counts is not None:
            patch_counts.update(decoded_frames=len(planes), rendered_patches=0)
        # An angle also looks like a cylinder radius. Resolve the mode
        # against a known profile before comparing two ambiguous surfaces.
        seams.sort(
            key=lambda e: (
                sum(len(planes[k][-1] or ()) == 4 for k in e[:2]),
                planes[e[0]][-1] == planes[e[1]][-1],
            )
        )
    elif symbol_details:
        # Resolve ambiguous cone seams against a planar end cap first.
        seams.sort(key=lambda e: bool(planes[e[0]][-1]) and bool(planes[e[1]][-1]))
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

        def agrees(ca, cb):
            # A trim on two interpolated surfaces can deviate between
            # knots. Require both physical endpoints to agree independently.
            spline = freeform and any(len(planes[k][-1] or ()) == 3 for k in (a, b))
            tolerance = 0.25 if freeform and (ca or cb) else 0.05
            if active_faces is not None and (a in active_faces and b in active_faces):
                kinds = {len(planes[k][-1] or ()) for k in (a,b)}
                if 0 in kinds and kinds.intersection({6,7}):
                    tolerance = 0.1
            for i, q in enumerate(points):
                error = math.dist(
                    project(planes[a], q[:2], ca), project(planes[b], q[2:], cb)
                )
                limit = 1.25 if spline and 0 < i < len(points) - 1 else tolerance
                if not error <= limit:
                    return False
            return True

        match = next(
            ((ca, cb) for ca in options(a) for cb in options(b) if agrees(ca, cb)), None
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
    tube = (
        freeform
        and len(planes) == 4
        and sorted(len(f[-1] or ()) for f in planes.values()) == [0, 0, 6, 6]
    )
    if freeform and patch_counts is not None:
        if tube or b"\x04\x86\x08\x00" in v:
            # A rotated round part may store the extent of its sampled
            # trims, before the intermediate surface points are evaluated.
            from revit_records.geometry.measure import limits

            patch_counts["_trim_limits"] = limits(
                project(planes[k], uv, modes[k])
                for k in paths
                for edge in paths[k]
                for uv in edge
            )
    # A single type may cache alternate solids. Preserve connected components
    # so the instance bounds can reject an entire incompatible solid.
    components = []
    hidden = hidden_faces(v) if family_symbol else set()
    remaining = (
        set(paths) if active_faces is None else set(paths).intersection(active_faces)
    )
    while remaining:
        seed = min(remaining)
        stack, group = [seed], {}
        while stack:
            key = stack.pop()
            if key in remaining:
                remaining.remove(key)
                group[key] = paths[key]
                stack.extend(sorted(adjacent[key]))
        if group.keys() <= hidden:
            continue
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
        if freeform:
            # A missing trim must not discard all neighbouring closed patches.
            patches = []
            for key, edges in group.items():
                grid = planes[key][-1]
                if active_faces is not None and (not grid or len(grid) == 4):
                    edges = join_trim_ends(edges, planes[key], modes[key])
                patch = []
                if grid and len(grid) == 6:
                    if family_symbol and len(planes) == 2:
                        patch = spherical_half(planes[key], edges)
                    if len(edges) == 5:
                        patch = clipped_bend(planes[key], edges)
                    if not patch:
                        patch = refined_bend(planes[key], edges, tube=tube)
                if not patch:
                    patch = component_mesh(
                        planes, {key: edges}, modes, True, False, True
                    )
                if not patch and grid and len(grid) == 3:
                    patch = trimmed_grid(grid, edges)
                elif not patch and grid and len(grid) in (5, 6):
                    patch = trimmed_revolution(planes[key], edges)
                elif not patch and grid and len(grid) == 7:
                    patch = apex_fan(planes[key], edges)
                if patch and patch_counts is not None:
                    patch_counts["rendered_patches"] += 1
                patches.extend(patch)
            if patches:
                components.append(patches)
            continue
        owners = [] if finish_ids is not None else None
        faces = component_mesh(
            planes, group, modes, recover_tapers, trim_chords, symbol_details, owners
        )
        if faces:
            components.append(faces)
            if owners is not None:
                for key in owners:
                    ids = finishes[key]
                    finish_ids.append(next(iter(ids)) if len(ids) == 1 else None)
    return components


def join_trim_ends(edges, frame, mode):
    """Close unique sub-0.05 mm gaps, without merging separate UV seams."""
    points = [p for edge in edges for p in (edge[0], edge[-1])]
    if len(points) > 256:
        return edges
    loose = [p for p in points if sum(math.dist(p, q) < 1e-6 for q in points) == 1]
    if not loose:
        return edges
    result = [list(edge) for edge in edges]
    while loose:
        p = loose.pop()

        def nearby(q):
            return (
                math.dist(p, q) * 304.8 <= 0.05
                and math.dist(project(frame, p, mode), project(frame, q, mode)) <= 0.05
            )

        hits = [q for q in loose if nearby(q)]
        if len(hits) != 1:
            return edges
        q = hits[0]
        loose.remove(q)
        if any(math.dist(q, r) * 304.8 <= 0.05 for r in loose):
            return edges
        for edge in result:
            if edge[0] == q:
                edge[0] = p
            if edge[-1] == q:
                edge[-1] = p
    return result


def split_cylinder_loops(edges):
    """Reconnect split bores only when both sides identify the same two rims.

    A cached seam can stop 0.1 mm short of its circular trim. Keep the rim
    samples and require a unique match at each end of every axial edge.
    """
    arcs = [edge for edge in edges if len(edge) > 2]
    seams = [edge for edge in edges if len(edge) == 2]
    if len(arcs) != 4 or len(seams) != 4:
        return []
    if any(abs(y - arc[0][1]) > 1e-8 for arc in arcs for x, y in arc):
        return []
    ends = [(idx, pt) for idx, arc in enumerate(arcs) for pt in (arc[0], arc[-1])]
    pairs = defaultdict(list)
    for seam in seams:
        if abs(seam[0][0] - seam[1][0]) > 1e-8:
            return []
        linked = []
        for u, v in seam:
            hits = [
                (idx, pt)
                for idx, pt in ends
                if abs(pt[0] - u) < 1e-8 and abs(pt[1] - v) * 304.8 <= 0.100001
            ]
            if len(hits) != 1:
                return []
            linked.append(hits[0])
            ends.remove(hits[0])
        (a, start), (b, end) = linked
        if a == b:
            return []
        pairs[tuple(sorted((a, b)))].append([start, end])
    if len(pairs) != 2 or any(len(sides) != 2 for sides in pairs.values()):
        return []
    return rings(
        [list(arc) for arc in arcs] + [e for sides in pairs.values() for e in sides]
    )


def component_mesh(
    planes,
    paths,
    modes,
    family_form=False,
    trim_chords=False,
    symbol_details=False,
    owners=None,
):
    result = []
    closed_ring = (
        family_form and len(planes) == 4
        and all(len(f[-1] or ()) == 6 for f in planes.values())
        and len(paths) == 4
    )
    previous = None
    for key, edges in paths.items():
        if owners is not None:
            owners.extend([previous] * (len(result) - len(owners)))
            previous = key
        frame = planes[key]
        faces = None
        if (
            symbol_details
            and len(edges) > 4
            and frame[-1]
            and len(frame[-1]) in (1, 5, 6, 8)
        ):
            patch = curved_patch(frame, edges)
            if not patch:
                return []
            result.extend(patch)
            continue
        if frame[-1] and len(frame[-1]) == 1:
            if len(edges) != 4 or not rings([list(e) for e in edges]):
                return []
            rails = frame[-1][0]
            low, high = sorted(rails)
            xs = sorted({x for row in rails.values() for x, _ in row})
            for a, b in zip(xs, xs[1:]):
                result.append(
                    [
                        project(frame, pt)
                        for pt in ((a, low), (b, low), (b, high), (a, high))
                    ]
                )
            continue
        if frame[-1] and len(frame[-1]) == 2:
            if len(edges) != 4 or not rings([list(e) for e in edges]):
                return []
            xs = [x for x, _ in frame[-1][0]]
            for a, b in zip(xs, xs[1:]):
                result.append(
                    [project(frame, p) for p in ((a, 0), (b, 0), (b, 1), (a, 1))]
                )
            continue
        if frame[-1] and len(frame[-1]) == 3:
            patch = grid_faces(frame[-1], edges, loft=family_form and len(planes) <= 6)
            if not patch:
                return []
            result.extend(patch)
            continue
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
            if (family_form and len(rail) != len(opposite)
                and all(abs(e[0][1] - pt[1]) < 1e-7 for e in (rail, opposite) for pt in e)):
                result.extend(taper_strip(frame,rail,opposite))
                continue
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
        if frame[-1] and len(frame[-1]) in (5, 6, 8, 9):
            if closed_ring:
                bend = refined_bend(frame, edges, closed=True)
                if bend:
                    result.extend(bend)
                    continue
            if (
                family_form
                and not trim_chords
                and len(planes) == 4
                and len(frame[-1]) == 6
                and sum(f[-1] is None for f in planes.values()) == 2
            ):
                bend = refined_bend(frame, edges, tube=True)
                if bend:
                    result.extend(bend)
                    continue
            pole = False
            if symbol_details and len(edges) == 2:
                p, q = edges
                joins = [[p[0], q[-1]], [p[-1], q[0]]]
                if all(
                    math.dist(project(frame, a), project(frame, c)) < 0.001
                    for a, b in joins
                    for c in (b, [(u + v) / 2 for u, v in zip(a, b)])
                ):
                    edges = edges + joins
            if len(edges) == 3:
                ends = [pt for edge in edges for pt in (edge[0], edge[-1])]
                loose = [
                    pt for pt in ends if sum(math.dist(pt, q) < 1e-6 for q in ends) == 1
                ]
                if len(loose) == 2 and abs(loose[0][1] - loose[1][1]) < 1e-6:
                    # At a sphere pole the UV closing edge has zero XYZ length.
                    a, b = loose
                    mid = ((a[0] + b[0]) / 2, a[1])
                    if all(
                        math.dist(project(frame, a), project(frame, p)) < 0.001
                        for p in (mid, b)
                    ):
                        edges = edges + [[a, b]]
                        pole = True
            loops = rings([list(e) for e in edges])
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
            if symbol_details and not pole:
                rail = max(
                    (e for e in edges if abs(e[0][1] - e[-1][1]) < 1e-8),
                    key=len,
                    default=[],
                )
                if (
                    len(rail) > 3
                    and abs(abs(rail[0][0] - rail[-1][0]) - (max(xs) - min(xs))) < 1e-6
                ):
                    xx = sorted(set(x for x, y in rail))
                if len(frame[-1]) == 6:
                    # An interior bulge needs a finer grid than its boundary circles.
                    major, minor, phase = frame[-1][3:]

                    def radius(t):
                        return abs(major + minor * math.cos(t + phase))

                    if radius((low + high) / 2) > 1.05 * max(radius(low), radius(high)):
                        xx = samples(xs)
                if len(frame[-1]) == 8:
                    yy = sorted(set(ys))
            if pole:
                # A pole is a single point. Use a central fan, with a second
                # fan across the last latitude, for sparse cap boundaries.
                xx = sorted(
                    set(
                        x
                        for x, y in loops[0]
                        if abs(y - high) < 1e-6 or abs(y - low) < 1e-6
                    )
                )
                yy = sorted(set(y for x, y in loops[0] if abs(x - min(xs)) < 1e-6))
                if len(xx) == len(yy) == 4 and abs(a[1] - low) < 1e-6:
                    left, right = xx[0], xx[-1]
                    middle = (left + right) / 2
                    center = (middle, (high + low) / 2)
                    tip = (middle, low)
                    cap = (middle, (low + yy[1]) / 2)
                    outline = [(x, high) for x in xx] + [
                        (right, yy[2]),
                        (right, yy[1]),
                        (left, yy[1]),
                        (left, yy[2]),
                    ]
                    for start, end in zip(outline, outline[1:] + outline[:1]):
                        if start[1] == end[1] == yy[1]:
                            fan = [start, tip, end, center, start]
                            for u, v in zip(fan, fan[1:]):
                                result.append(
                                    [project(frame, point) for point in (cap, u, v)]
                                )
                        else:
                            result.append(
                                [
                                    project(frame, point)
                                    for point in (center, start, end)
                                ]
                            )
                    continue
            # Retain the stored trim tessellation for long tube bends.
            if family_form and max(xs) - min(xs) >= 2 and high - low > 3:
                rails = [
                    sorted(set(x for x, y in loops[0] if abs(y - level) < 1e-6))
                    for level in (low, high)
                ]
                ends = sorted(set(y for x, y in loops[0] if abs(x - min(xs)) < 1e-6))
                if min(map(len, rails)) >= 5 and len(ends) >= 5:
                    outer = max(rails, key=len)
                    # Preserve the regular grid for half-turns whose outer
                    # rail already passes through the central extremum.
                    if abs(max(xs) - min(xs) - math.pi) > 1e-6 or len(outer) % 2 == 0:
                        xx, yy = outer, ends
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
            split = (
                len(edges) == 8
                and len(frame[-1] or ()) == 4
                and not modes[key]
            )
            loops = rings([list(edge) for edge in edges] if split else edges)
            if not loops and split:
                loops = split_cylinder_loops(edges)
            if not loops:
                return []
            # Shared endpoints can differ by a few floating point bits.
            loops = [[(round(x, 10), round(y, 10)) for x, y in loop] for loop in loops]
            faces = extrude(loops, 0, 0)
            if trim_chords and frame[-1] and len(frame[-1]) == 4:
                result.extend(chord_strips(frame, loops, faces, modes[key]))
                continue
        for face in faces:
            result.append([project(frame, point[:2], modes[key]) for point in face])
    if owners is not None:
        owners.extend([previous] * (len(result) - len(owners)))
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


def double_meshes(data):
    """RFA mesh blocks store float normals and double XYZ vertices."""
    for hit in re.finditer(rb"(?=\x00{16}..\x00\x00)", data, re.S):
        j = hit.start() + 16
        count = struct.unpack_from("<I", data, j)[0]
        pos = j + 4 + 12 * count
        end = pos + 4 + 24 * count
        if (
            count < 3
            or end + 4 > len(data)
            or struct.unpack_from("<I", data, pos)[0] != count
        ):
            continue
        n = struct.unpack_from("<I", data, end)[0]
        tail = end + 4 + 6 * n
        if (
            not n
            or tail + 4 + 2 * n > len(data)
            or struct.unpack_from("<I", data, tail)[0] != n
        ):
            continue
        normals = struct.iter_unpack("<3f", data[j + 4 : pos])
        if not all(abs(math.hypot(*p) - 1) < 1e-5 for p in normals):
            continue
        points = [
            [304.8 * x for x in pt]
            for pt in struct.iter_unpack("<3d", data[pos + 4 : end])
        ]
        if not all(abs(x) < 1e7 for p in points for x in p):
            continue
        triangles = list(struct.iter_unpack("<3H", data[end + 4 : tail]))
        if max(map(max, triangles)) < count:
            yield [[points[k] for k in tri] for tri in triangles]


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
            if (
                k not in tapered
                or neighbor in tapered
                or len(planes[neighbor][-1] or ()) not in (0, 4)
            ):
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
            if (
                not c
                or len(c) != 5
                or c[3]
                or len(planes[neighbor][-1] or ()) not in (0, 4)
                or len(points) < 5
            ):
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
        # Some elbows start on the axial rather than the radial meridian.
        for phase in (0, math.pi / 2):
            samples = rows[0]
            lo = min(samples, key=lambda q: math.cos(q[1] + phase))
            hi = max(samples, key=lambda q: math.cos(q[1] + phase))
            a, b = math.cos(lo[1] + phase), math.cos(hi[1] + phase)
            if b - a < 1e-6:
                continue
            minor = (hi[2] - lo[2]) / (b - a)
            major = lo[2] - minor * a
            shift = sum(
                (val / 304.8 - origin) * axis for val, origin, axis in zip(lo[3], o, c)
            ) - minor * math.sin(lo[1] + phase)
            center = tuple(v + shift * axis for v, axis in zip(o, c))
            trial = center, u, w, (*c[:3], major, minor, phase)
            if major > abs(minor) > 1e-6 and all(
                math.dist(project(trial, (x, y)), pt) < 0.05
                for row in rows
                for x, y, _, pt in row
            ):
                planes[k] = trial
                break


def chord_strips(frame, loops, faces, cone):
    """Keep tessellated trim edges straight when a UV strip splits them."""
    positions = {pt: project(frame, pt, cone) for ring in loops for pt in ring}
    edges = [
        (a, b)
        for ring in loops
        for a, b in zip(ring, ring[1:] + ring[:1])
        if a[0] != b[0]
    ]

    def vertex(x, y, _):
        if (x, y) not in positions:
            for a, b in edges:
                t = (x - a[0]) / (b[0] - a[0])
                if 0 <= t <= 1 and abs(a[1] + t * (b[1] - a[1]) - y) < 1e-9:
                    positions[x, y] = [
                        u + t * (v - u) for u, v in zip(positions[a], positions[b])
                    ]
                    break
            else:
                return project(frame, (x, y), cone)
        return positions[x, y]

    return [[vertex(*pt) for pt in face] for face in faces]


def hermite_patches(v):
    """Read rectangular Hermite grids. Each knot has P, Pu, Pv and Puv."""
    result = {}
    for hit in re.finditer(rb"\x01\x00\x00\x01", v):
        j = hit.end() + 4
        if hit.start() < 179 or j > len(v):
            continue
        key = struct.unpack_from("<I", v, hit.start() - 179)[0]
        n = struct.unpack_from("<I", v, j - 4)[0]
        end = j + 96 * n
        if not (0 < key < 100000 and 4 <= n <= 16384 and end + 40 <= len(v)):
            continue
        a = struct.unpack_from("<I", v, end)[0]
        if not 2 <= a <= n // 2 or end + 8 + 8 * a > len(v):
            continue
        b = struct.unpack_from("<I", v, end + 4 + 8 * a)[0]
        if a * b != n or end + 8 + 8 * (a + b) > len(v):
            continue
        u = struct.unpack_from(f"<{a}d", v, end + 4)
        w = struct.unpack_from(f"<{b}d", v, end + 8 + 8 * a)
        if not all(
            -1e5 < l < r < 1e5 for knots in (u, w) for l, r in zip(knots, knots[1:])
        ):
            continue
        points = list(struct.iter_unpack("<12d", v[j:end]))
        if all(abs(x) < 1e7 for row in points for x in row):
            result[key] = (None, None, None, (u, w, points))
    return result


def hermite_point(grid, x, y):
    from bisect import bisect_right

    def basis(knots, value):
        k = max(0, min(len(knots) - 2, bisect_right(knots, value) - 1))
        h = knots[k + 1] - knots[k]
        t = min(1.0, max(0.0, (value - knots[k]) / h))
        return k, (
            (1 - 3 * t * t + 2 * t**3, h * t * (1 - t) ** 2),
            (3 * t * t - 2 * t**3, h * t * t * (t - 1)),
        )

    u, v, points = grid
    i, us = basis(u, x)
    j, vs = basis(v, y)
    p = [0.0, 0.0, 0.0]
    for dy, (b, db) in enumerate(vs):
        for dx, (a, da) in enumerate(us):
            row = points[(j + dy) * len(u) + i + dx]
            for d in range(3):
                p[d] += (
                    a * b * row[d]
                    + da * b * row[d + 3]
                    + a * db * row[d + 6]
                    + da * db * row[d + 9]
                )
    return [304.8 * r for r in p]


def grid_faces(grid, edges, loft=False):
    u, v, _ = grid
    if len(edges) != 4 or len(rings([list(e) for e in edges])) != 1:
        return []
    for edge in edges:
        if not any(
            all(abs(pt[axis] - side) < 1e-6 for pt in edge)
            for axis, knots in enumerate((u, v))
            for side in (knots[0], knots[-1])
        ):
            return []

    def samples(knots, axis):
        start, end = knots[0], knots[-1]
        rails = [
            sorted(pt[axis] for pt in e)
            for e in edges
            if abs(e[0][axis] - e[-1][axis]) > 1e-7
        ]
        if len(rails) != 2 or any(
            abs(r[0] - start) > 1e-6 or abs(r[-1] - end) > 1e-6 for r in rails
        ):
            return []
        values = set(rails[0] + rails[1])
        if len(knots) > 2 and len(values) < 3:
            values.add((start + end) / 2)
        return sorted(values)

    xs, ys = samples(u, 0), samples(v, 1)
    if not xs or not ys or len(xs) * len(ys) > 16384:
        return []
    # Sparse longitudinal trims can omit the crown of the loft. Sample
    # halfway between them, leaving both side chords on the shared edges.
    spans = math.ceil(1.5 * (len(u) - 1))
    if (
        loft
        and len(ys) in (3, 4)
        and len(xs) - 1 >= 2 * spans
        and spans >= 4
        and all(len(e) in (len(xs), len(ys)) for e in edges)
        and all(
            0 < b - a <= 1.01 * (u[-1] - u[0]) / (len(u) - 1) for a, b in zip(u, u[1:])
        )
    ):
        return loft_strips(grid, xs, ys, spans)
    rows = [[hermite_point(grid, x, y) for x in xs] for y in ys]
    return [
        [a[i], a[i + 1], b[i + 1], b[i]]
        for a, b in zip(rows, rows[1:])
        for i in range(len(xs) - 1)
    ]


def symbol_solids(data):
    """Counted face lists for active solids and other cached variants."""
    for hit in re.finditer(rb"[\xe4\x04][\xc0\x80\xc2]\x08\x00", data):
        j = hit.end()
        if j + 4 > len(data):
            continue
        n = struct.unpack_from("<I", data, j)[0]
        if not 0 < n <= 65536 or j + 4 + 6 * n > len(data):
            continue
        rows = list(struct.iter_unpack("<IH", data[j + 4 : j + 4 + n * 6]))
        if all(key and tag == 0x6EF for key, tag in rows):
            yield hit.group()[:2], {key for key, _ in rows}


def hidden_faces(data):
    """IDs of faces in explicitly hidden family symbol solids."""
    hidden, visible = set(), set()
    for tag, keys in symbol_solids(data):
        if tag == b"\xe4\xc0":
            hidden.update(keys)
        elif tag == b"\x04\xc0":
            visible.update(keys)
    return hidden - visible


def recover_symbol(data, groups):
    """Retry incomplete family caches using the visible solid face lists."""
    solids = list(symbol_solids(data))
    has_shells = any(tag == b"\x04\xc2" for tag, ids in solids)
    meshes = list(double_meshes(data)) if has_shells else []
    tag_active = b"\x04\xc2" if meshes else b"\x04\xc0"
    active = [ids for tag, ids in solids if tag == tag_active]
    variants = any(tag == b"\x04\x80" for tag, ids in solids)
    if not active or (not meshes and not variants and len(groups) >= len(active)):
        return
    keys = set().union(*active)
    counts = {}
    retry = surface_mesh(
        data,
        wall=True,
        repair=True,
        recover_tapers=True,
        family_symbol=True,
        freeform=True,
        patch_counts=counts,
        active_faces=keys,
    )
    if retry and (meshes or counts["rendered_patches"] >= 0.9 * len(keys)):
        return retry + meshes, len(keys), counts["rendered_patches"]


def fit_closed_rings(data, planes, seams):
    """Recover a ring from repeated meridian records and check every seam."""
    keys = {
        k
        for k, frame in planes.items()
        if len(frame[-1] or ()) == 5 and not frame[-1][3]
    }
    if len(keys) < 4 or len(keys) != len(planes):
        return
    radii = []
    for hit in re.finditer(rb"\x04\x00\x08\x01", data):
        if hit.end() + 80 > len(data):
            continue
        row = struct.unpack_from("<10d", data, hit.end())
        if (
            unit(row[2:5])
            and unit(row[5:8])
            and 0 < row[8] < row[9] < 1e5
            and abs(row[1] - row[0] - math.pi) < 1e-6
        ):
            radii.append(row[8:])
    if len(radii) != len(keys) or len(set(radii)) != 1:
        return
    minor, major = radii[0]
    trial = {
        key: (o, u, w, (*c[:3], major, minor)) for key, (o, u, w, c) in planes.items()
    }
    # Seam agreement alone does not determine the starting meridian of a
    # closed ring. Prefer the phase of the referenced profile arcs.
    referenced = trial.copy()
    symbol_profiles(data, referenced)
    if all(
        len(f[-1] or ()) == 6 and math.dist(f[-1][3:5], (major, minor)) < 1e-7
        for f in referenced.values()
    ):
        trial = referenced
    degree = defaultdict(int)
    for a, b, points, _ in seams:
        degree[a] += 1
        degree[b] += 1
        if any(
            math.dist(project(trial[a], q[:2]), project(trial[b], q[2:])) > 0.05
            for q in points
        ):
            return
    if all(degree[k] == 4 for k in keys):
        planes.update(trial)


def translated_rails(v, planes, pattern):
    """Recognize translated ruled patches between planar end caps."""
    keys = set()
    for hit in re.finditer(rb"\x04\x00\x08\x00", v):
        j = hit.start()
        if (
            j + 201 <= len(v)
            and v[j + 192 : j + 194] == v[j + 198 : j + 200] == b"\x7d\x08"
        ):
            keys.add(struct.unpack_from("<I", v, j + 8)[0])
    keys.difference_update(planes)
    if not keys:
        return
    rails = defaultdict(list)
    for hit in re.finditer(pattern, v):
        j = hit.start()
        if j + 96 > len(v):
            continue
        a, b, e, d, f, g, n = struct.unpack_from("<7I", v, j + 4)
        if not (e and d and f and g and 1 <= n <= 4096 and j + 96 + 32 * n <= len(v)):
            continue
        for key, cap, idx in ((a, b, 0), (b, a, 2)):
            if key not in keys or cap not in planes or planes[cap][-1]:
                continue
            pts = []
            for t in (n, *range(n), n + 1):
                q = struct.unpack_from("<4d", v, j + 32 + 32 * t)
                if not all(abs(x) < 1e5 for x in q):
                    break
                pts.append(
                    (q[idx], q[idx + 1], project(planes[cap], q[2 - idx : 4 - idx]))
                )
            if len(pts) == n + 2:
                rails[key].append(sorted(pts))
    for k, pair in rails.items():
        if len(pair) != 2:
            continue
        lo, hi = sorted(pair, key=lambda row: row[0][1])
        if len(lo) != len(hi) or abs(lo[0][0]) > 1e-6 or abs(lo[-1][0] - 1) > 1e-6:
            continue
        shift = [b - a for a, b in zip(lo[0][2], hi[0][2])]
        if all(
            abs(x - t) < 1e-6
            and abs(y) < 1e-6
            and abs(z - 1) < 1e-6
            and math.dist([a + d for a, d in zip(pt, shift)], dest) < 0.05
            for (x, y, pt), (t, z, dest) in zip(lo, hi)
        ):
            planes[k] = (None, None, None, ([(x, pt) for x, y, pt in lo], shift))


def rail_point(rails, x, y):
    low, high = sorted(rails)

    def sample(row):
        for (u, p), (v, q) in zip(row, row[1:]):
            if u - 1e-7 <= x <= v + 1e-7:
                t = (x - u) / (v - u)
                return [a + (b - a) * t for a, b in zip(p, q)]
        return [math.inf] * 3

    a, b = sample(rails[low]), sample(rails[high])
    return [l + (r - l) * (y - low) / (high - low) for l, r in zip(a, b)]


def symbol_rails(data, planes, pattern):
    """Fill rectangular ruled faces only when all four neighbors agree."""
    sides = defaultdict(list)
    for hit in re.finditer(pattern, data):
        j = hit.start()
        if j + 96 > len(data):
            continue
        a, b, e, d, f, g, n = struct.unpack_from("<7I", data, j + 4)
        if not (e and d and f and g and n <= 256 and j + 96 + 32 * n <= len(data)):
            continue
        for key, cap, idx in ((a, b, 0), (b, a, 2)):
            if key in planes or cap not in planes or planes[cap][-1]:
                continue
            pts = []
            for t in (n, *range(n), n + 1):
                q = struct.unpack_from("<4d", data, j + 32 + 32 * t)
                if not all(abs(x) < 1e5 for x in q):
                    break
                pts.append(
                    (q[idx], q[idx + 1], project(planes[cap], q[2 - idx : 4 - idx]))
                )
            if len(pts) == n + 2:
                sides[key].append(pts)
    for key, edges in sides.items():
        if len(edges) != 4:
            continue
        rails = {}
        for edge in edges:
            y = edge[0][1]
            if all(abs(t - y) < 1e-7 for _, t, _ in edge):
                row = sorted((x, pt) for x, t, pt in edge)
                if (
                    abs(row[0][0]) < 1e-7
                    and abs(row[-1][0] - 1) < 1e-7
                    and all(a[0] < b[0] for a, b in zip(row, row[1:]))
                ):
                    rails[y] = row
        if len(rails) != 2 or max(rails) - min(rails) < 1e-6:
            continue
        if all(
            math.dist(rail_point(rails, x, y), pt) < 0.05
            for edge in edges
            for x, y, pt in edge
        ):
            planes[key] = (None, None, None, (rails,))


def profile_references(v):
    refs = {}
    for hit in re.finditer(rb"\x04\x00\x08\x00", v):
        j = hit.start()
        pos = frame_start(v, j + 8)
        if pos + 158 > len(v):
            continue
        k = struct.unpack_from("<I", v, pos)[0]
        for offset in (pos + 78, pos + 180, pos + 182, pos + 304):
            tag = v[offset + 100 : offset + 102].hex()
            if tag in ("8b07", "7d08", "ab08", "a108") and unit(
                struct.unpack_from("<3d", v, offset + 72)
            ):
                refs[struct.unpack_from("<I", v, offset + 96)[0]] = (k, tag, offset)
    return refs


def ellipse(data, j):
    """Center, orthogonal directions and two semiaxes in a counted A1 08 curve."""
    if j + 104 > len(data):
        return
    lo, hi, *p = struct.unpack_from("<13d", data, j)
    if (
        -1e5 < lo < hi < 1e5
        and all(abs(x) < 1e5 for x in p)
        and unit(p[3:6])
        and unit(p[6:9])
        and min(p[9:]) > 0
        and abs(sum(a * b for a, b in zip(p[3:6], p[6:9]))) < 1e-7
    ):
        return lo, hi, p[:3], [x * p[9] for x in p[3:6]], [x * p[10] for x in p[6:9]]


def symbol_profiles(data, planes):
    """Resolve line, arc and cubic profiles in the symbol curve table by reference order."""
    refs = profile_references(data)
    doubles = {}
    elliptical = set()
    for h in re.finditer(rb"\x04\x00\x08\x00", data):
        at = frame_start(data, h.start() + 8)
        for delta in (78, 180, 182, 304):
            start = at + delta
            tag = data[start + 4 : start + 6]
            if (
                tag in (b"\x7d\x08", b"\xa1\x08")
                and tag == data[start + 10 : start + 12]
            ):
                k = struct.unpack_from("<I", data, at)[0]
                a, _, b = struct.unpack_from("<IHI", data, start)
                doubles[k] = a, b
                if tag == b"\xa1\x08":
                    elliptical.add(k)
                break
    if not refs and not doubles:
        return
    markers = [m.end() for m in re.finditer(rb"\x04\x00[\x00\x08]\x01", data)]
    ids = sorted(set(refs) | {n for pair in doubles.values() for n in pair})
    if len(markers) < len(ids):
        return
    lookup = dict(zip(ids, markers[-len(ids) :]))
    for key, pair in doubles.items():
        rails = {}
        # A ruled face has two arc references instead of a planar frame.
        for y, k in enumerate(pair):
            j = lookup[k]
            if key in elliptical:
                el = ellipse(data, j)
                if not el:
                    break
                lo, hi, center, u, w = el
                rails[y] = []
                for n in range(81):
                    angle = lo + (hi - lo) * n / 80
                    point = [
                        304.8 * (c + a * math.cos(angle) + b * math.sin(angle))
                        for c, a, b in zip(center, u, w)
                    ]
                    rails[y].append((n / 80, point))
                continue
            if j + 96 > len(data):
                break
            l, h, *p = struct.unpack_from("<12d", data, j)
            if not (
                -1e5 < l < h < 1e5
                and unit(p[:3])
                and unit(p[3:6])
                and 0 < p[6] < 1e5
                and all(abs(x) < 1e5 for x in p[7:])
            ):
                break

            def curve(x):
                t = l + (h - l) * x
                return [
                    304.8
                    * (p[d + 7] + p[6] * (p[d] * math.cos(t) + p[d + 3] * math.sin(t)))
                    for d in range(3)
                ]

            rails[y] = [(n / 80, curve(n / 80)) for n in range(81)]
        if len(rails) == 2:
            planes[key] = (None, None, None, (rails,))
    for ref in sorted(refs):
        j = lookup[ref]
        key, tag, off = refs[ref]
        if j + 64 > len(data) or key not in planes or planes[key][0] is None:
            continue
        axis = struct.unpack_from("<3d", data, off + 72)
        low, high, r, _, z, dr, _, dz = struct.unpack_from("<8d", data, j)
        if not -1e5 < low < high < 1e5:
            continue
        o, u, w, c = planes[key]
        if tag=="a108":
            el=ellipse(data,j)
            if el:
                _,_,center,a,b=el
                planes[key]=(o,u,w,(*axis,center[0],center[2],a[0],b[0],a[2],b[2]))
        elif tag == "ab08" and j + 133 <= len(data):
            flag, count, *values = struct.unpack_from("<BI14d", data, j + 16)
            if flag or count != 2 or not all(abs(x) < 1e5 for x in values):
                continue
            if values[0] != low or values[7] != high or high - low < 1e-10:
                continue
            planes[key] = (
                o,
                u,
                w,
                (*axis, low, high, values[:7], values[7:], "hermite"),
            )
        elif tag == "8b07" and unit((dr, dz)) and abs(r) < 1e5 and abs(z) < 1e5:
            planes[key] = (o, u, w, (*axis, r, dr, z, dz))
        elif (
            tag == "7d08"
            and j + 96 <= len(data)
            and unit((r, z))
            and abs(r * dr + z * dz) < 1e-8
            and unit((dr, dz))
        ):
            minor, major, _, shift = struct.unpack_from("<4d", data, j + 64)
            if 0 < minor < 1e5 and abs(major) < 1e5 and abs(shift) < 1e5:
                center = tuple(v + shift * a for v, a in zip(o, axis))
                planes[key] = (
                    center,
                    u,
                    w,
                    (
                        *(axis if r * dz - z * dr > 0 else [-x for x in axis]),
                        major,
                        minor,
                        math.atan2(-dr, r),
                    ),
                )


def curved_patch(frame, edges):
    loops = rings([list(p) for p in edges])
    if not loops:
        return []
    ff = []
    for q in extrude(
        [[(round(x, 9), round(y, 9)) for x, y in ring] for ring in loops], 0, 0
    ):
        a, b, c, d = q
        if any(abs(x) > 10000 for pt in q for x in pt):
            return []
        nx = max(1, math.ceil((b[0] - a[0]) * 6))
        ny = max(1, math.ceil(max(d[1] - a[1], c[1] - b[1]) * 6))
        if len(ff) + nx * ny > 10000:
            return []
        if len(frame[-1]) == 6 and abs(frame[-1][4]) < 0.04:
            ny = max(1, math.ceil(max(d[1] - a[1], c[1] - b[1]) * 2))

        def sample(i, j):
            t = i / nx
            u = j / ny
            # Follow the adjacent face chord at a sampled trim, avoiding cracks.
            if j in (0, ny):
                x = (1 - t) * a[0] + t * b[0]
                y = (1 - t) * a[1] + t * b[1] if j == 0 else (1 - t) * d[1] + t * c[1]
                for e in edges:
                    if (
                        abs(e[0][1] - y) < 1e-8
                        and abs(e[-1][1] - y) < 1e-8
                        and len(e) > 2
                    ):
                        for p, q in zip(e, e[1:]):
                            if (
                                min(p[0], q[0]) <= x <= max(p[0], q[0])
                                and abs(q[0] - p[0]) > 1e-9
                            ):
                                w = (x - p[0]) / (q[0] - p[0])
                                return [
                                    (1 - w) * l + w * r
                                    for l, r in zip(
                                        project(frame, p), project(frame, q)
                                    )
                                ]
            return project(
                frame,
                (
                    (1 - t) * a[0] + t * b[0],
                    (1 - u) * ((1 - t) * a[1] + t * b[1])
                    + u * ((1 - t) * d[1] + t * c[1]),
                ),
            )

        for i in range(nx):
            for j in range(ny):
                ff.append(
                    [
                        sample(i, j),
                        sample(i + 1, j),
                        sample(i + 1, j + 1),
                        sample(i, j + 1),
                    ]
                )
    return ff


def symbol_meridians(data, planes):
    """Match ordered surface references to trailing line and arc records."""
    refs = {}
    for hit in re.finditer(rb"\x04\x00\x08\x00", data):
        pos = frame_start(data, hit.start() + 8)
        if pos + 4 > len(data):
            continue
        key = struct.unpack_from("<I", data, pos)[0]
        if key not in planes:
            continue
        for offset in (pos + 78, pos + 180, pos + 182, pos + 304):
            tag = data[offset + 100 : offset + 102]
            if tag not in (b"\x8b\x07", b"\x7d\x08"):
                continue
            axis = struct.unpack_from("<3d", data, offset + 72)
            if not unit(axis):
                continue
            ref = struct.unpack_from("<I", data, offset + 96)[0]
            refs[ref] = (key, axis, tag)
    if not refs:
        return
    markers = [m.end() for m in re.finditer(rb"\x04\x00\x08\x01", data)]
    if len(refs) != len(markers):
        return
    for j, (key, axis, tag) in zip(markers, [refs[n] for n in sorted(refs)]):
        if j + 64 > len(data):
            continue
        low, high, r, _, z, dr, _, dz = struct.unpack_from("<8d", data, j)
        if not -1e5 < low < high < 1e5:
            continue
        o, u, w, c = planes[key]
        if tag == b"\x8b\x07" and unit((dr, dz)) and abs(r) < 1e5 and abs(z) < 1e5:
            planes[key] = (o, u, w, (*axis, r, dr, z, dz))
        elif (
            tag == b"\x7d\x08"
            and j + 96 <= len(data)
            and abs(abs(r) - 1) < 1e-8
            and abs(r - dz) < 1e-8
        ):
            minor, major, _, shift = struct.unpack_from("<4d", data, j + 64)
            if 0 < minor < 1e5 and 0 < major < 1e5 and abs(shift) < 1e5:
                center = tuple(v + shift * a for v, a in zip(o, axis))
                planes[key] = (center, u, w, (*axis, major, r * minor))


def filled_region(v):
    """Decode single-sided planar region edges in the sketch frame."""
    planes = wall_frames(v)
    paths = []
    frame = None
    for m in re.finditer(rb"\x04\x86\x08\x00", v):
        j = m.start()
        if j + 96 > len(v) or len(paths) > 2048:
            return []
        key, other, _, _, _, _, n = struct.unpack_from("<7I", v, j + 4)
        if (
            other
            or key not in planes
            or planes[key][3]
            or n > 2048
            or j + 96 + 32 * n > len(v)
            or frame not in (None, key)
        ):
            return []
        frame = key
        # The n tessellation points precede the two edge endpoints.
        offsets = [32 + 32 * n] + [32 + 32 * i for i in range(n)] + [64 + 32 * n]
        points = [struct.unpack_from("<2d", v, j + d) for d in offsets]
        if not all(abs(a) < 1e5 for pt in points for a in pt):
            return []
        paths.append(points)
    loops = rings(paths)
    if not loops or any(len(r) < 3 for r in loops):
        return []
    return [
        [project(planes[frame], (x, y)) for x, y, _ in f] for f in extrude(loops, 0, 0)
    ]


def strip_triangles(prev, row):
    """Advance the closer parameter across two ordered rows of UV points."""
    a = b = 0
    while a + 1 < len(prev) or b + 1 < len(row):
        tri = [prev[a], row[b]]
        if b + 1 == len(row) or (
            a + 1 < len(prev)
            and abs(prev[a + 1][0] - row[b][0]) <= abs(prev[a][0] - row[b + 1][0])
        ):
            a += 1
            tri.append(prev[a])
        else:
            b += 1
            tri.append(row[b])
        yield tri


def loft_strips(grid, xs, ys, spans):
    us = [xs[0] + (xs[-1] - xs[0]) * i / spans for i in range(spans + 1)]
    us[-1] = xs[-1]
    prev = [(x, ys[0]) for x in xs]
    points = {}
    faces = []
    for lo, hi in zip(ys, ys[1:]):
        mid = (lo + hi) / 2
        for x in (xs[0], xs[-1]):
            points[x, mid] = [
                (a + b) / 2
                for a, b in zip(hermite_point(grid, x, lo), hermite_point(grid, x, hi))
            ]
        for y in (mid, hi):
            row = [(x, y) for x in (xs if y == ys[-1] else us)]
            for tri in strip_triangles(prev, row):
                for uv in tri:
                    if uv not in points:
                        points[uv] = hermite_point(grid, *uv)
                faces.append([points[uv] for uv in tri])
            prev = row
    return faces


def clipped_bend(frame, edges):
    """Join a split start profile to a complete semicircular end profile."""
    rims = sorted((sorted(e) for e in edges if e and
                   all(abs(y - e[0][1]) < 1e-7 for _, y in e)), key=lambda e: e[0][1])
    if len(edges) != 5 or len(rims) != 2 or min(map(len, rims)) < 3:
        return []
    first, last = rims
    low, high = first[0][1], last[0][1]
    start = min(first[0][0], last[0][0])
    end = first[-1][0]
    span = end - start
    if (
        abs(high - low - math.pi) > 1e-6
        or not 0 < span <= math.tau
        or abs(last[-1][0] - end) > 1e-7
    ):
        return []
    right, split = [], []
    for e in edges:
        if not e:
            return []
        if all(abs(y - e[0][1]) < 1e-7 for _, y in e):
            continue
        if all(abs(x - end) < 1e-7 for x, _ in e):
            right.extend(e)
        elif all(abs(x - start) < span / 100 for x, _ in e):
            split.append(e)
    if len(split) != 2 or len(right) < 4:
        return []
    left = []
    for p in sorted(split[0] + split[1], key=lambda pt: pt[1]):
        if not left or math.dist(left[-1], p) > 1e-7:
            left.append(p)
    right.sort(key=lambda pt: pt[1])
    if (
        not len(right) <= len(left) <= 2 * len(right) - 1
        or len(left) != sum(map(len, split)) - 1
        or len(right) * max(map(len, rims)) > 4096
        or any(
            math.dist(a, b) > 1e-7
            for a, b in zip(
                (left[0], left[-1], right[0], right[-1]),
                (first[0], last[0], first[-1], last[-1]),
            )
        )
    ):
        return []
    faces = []
    prev, index = first, 0
    steps = len(right) - 1
    for j in range(1, steps + 1):
        k = round(j * (len(left) - 1) / steps)
        row = last
        if j < steps:
            n = round(((len(first) - 1) * (steps - j) + (len(last) - 1) * j) / steps)
            shift = 0.5 if j % 2 else 0
            row = [left[k]]
            for i in range(0 if shift else 1, n):
                t = (i + shift) / n
                row.append((start + span * t, (1 - t) * left[k][1] + t * right[j][1]))
            row.append(right[j])
            if row[1][0] <= row[0][0]:
                return []
        for tri in strip_triangles(prev, row):
            parts = [tri]
            if k - index == 2 and tri[:2] == [prev[0], row[0]]:
                mid = left[index + 1]
                parts = [[tri[0], mid, tri[2]], [mid, tri[1], tri[2]]]
            for part in parts:
                faces.append([project(frame, p) for p in part])
        prev, index = row, k
    return faces


def spherical_half(frame, edges):
    """Triangulate a coarse half-sphere between two pole-to-pole trims."""
    if len(edges) != 2 or any(len(e) != 5 for e in edges):
        return []
    major, radius, phase = frame[-1][3:]
    if radius <= 0 or abs(major) > radius * 1e-8:
        return []
    left, right = sorted(sorted(e, key=lambda p: p[1]) for e in edges)
    lo, hi = left[0][0], right[0][0]
    start = left[0][1]
    if abs(hi - lo - math.pi) > 1e-7 or abs(math.cos(start + phase)) > 1e-7:
        return []
    for angle, side in ((lo, left), (hi, right)):
        if any(
            abs(u - angle) > 1e-7 or abs(v - start - i * math.pi / 4) > 1e-7
            for i, (u, v) in enumerate(side)
        ):
            return []
    # The collapsed polar edges have no area. Use a pair of interior
    # samples midway between the equator and its adjacent parallels.
    mid = (lo + hi) / 2
    lower, upper = [project(frame, (mid, start + t * math.pi)) for t in (3 / 8, 5 / 8)]
    faces = []
    for edge in (left, right):
        a, b, c, d, e = [project(frame, p) for p in edge]
        for tri in (
            [a, b, lower],
            [b, c, lower],
            [c, upper, lower],
            [c, d, upper],
            [d, e, upper],
        ):
            faces.append(tri if edge is left else tri[::-1])
    # Reflected frames and reversed meridians can flip the winding.
    center = [v * 304.8 for v in frame[0]]
    a, b, c = [[x - y for x, y in zip(point, center)] for point in faces[0]]
    if sum(a[i] * (b[i - 2] * c[i - 1] - b[i - 1] * c[i - 2]) for i in range(3)) < 0:
        faces = [f[::-1] for f in faces]
    return faces


def refined_bend(frame, edges, tube=False, closed=False):
    """Keep both trim polygons and resolve the fillet between them."""
    rims = [sorted(e) for e in edges if all(abs(e[0][1] - pt[1]) < 1e-7 for pt in e)]
    if len(edges) != 4 or len(rims) != 2 or min(map(len, rims)) < 3:
        return []
    rims.sort(key=lambda e: e[0][1])
    first, last = rims
    low, high = first[0][1], last[0][1]
    if abs(first[0][0] - last[0][0]) > 1e-7 or abs(first[-1][0] - last[-1][0]) > 1e-7:
        return []
    minor = abs(frame[-1][4]) * 304.8
    major = abs(frame[-1][3]) * 304.8
    if minor <= 0 or high - low < 1e-5 or high - low > math.pi + 1e-5 or major <= minor:
        return []
    sides = [
        sorted(y for x, y in edge)
        for edge in edges
        if all(abs(edge[0][0] - pt[0]) < 1e-7 for pt in edge)
    ]
    if (
        len(sides) != 2
        or len(sides[0]) < 3
        or len(sides[0]) != len(sides[1])
        or any(abs(x - y) > 1e-6 for x, y in zip(*sides))
    ):
        return []
    if (
        abs(sides[0][0] - low) > 1e-6
        or abs(sides[0][-1] - high) > 1e-6
        or not rings([list(e) for e in edges])
    ):
        return []
    ny = len(sides[0]) - 1
    # Limit interior chord sag to about one eighth of the minor radius.
    if major / minor > 1e8 or first[-1][0] - first[0][0] > math.tau + 1e-6:
        return []
    nx = max(
        len(first) - 1,
        len(last) - 1,
        math.ceil((first[-1][0] - first[0][0]) * math.sqrt(major / minor)),
    )
    if max(nx, len(first), len(last)) * ny > 4096:
        return []
    # On a tube the two semicircles share exactly the stored end profiles.
    # Stagger the interior rows to avoid continuous longitudinal ridges.
    span = first[-1][0] - first[0][0]
    if closed:
        # A complete thin ring has four half-turn patches. Use three
        # equal strips per half-section, retaining every trim sample.
        if (
            major / minor < 10
            or abs(span - math.pi) > 1e-6
            or abs(high - low - math.pi) > 1e-6
            or ny < 6
            or ny % 3
            or len(first) != len(last)
        ):
            return []
        nx = len(first) - 1
    coarse = False
    reverse = False
    if tube and len(frame[-1]) != 6:
        return []
    if tube:
        if abs(high - low - math.pi) > 1e-6 or ny % 2 or ny < 4:
            return []
        sag = major / minor * (span / max(len(first) - 1, len(last) - 1)) ** 2
        coarse = sag > 1
        if coarse and (sag > 2 or ny % 6 or ny < 12):
            return []
        # Keep a sample at the outermost point of a symmetric U-bend.
        crown = math.cos((low + high) / 2 + frame[-1][5]) * frame[-1][4]
        if abs(span - math.pi) < 1e-6 and crown > 0.99 * abs(frame[-1][4]):
            reverse = (round((len(first) + len(last) - 2) / 2) % 2) != (ny // 2 % 2)
    # On thin fillets subdivide the original polygon chords in XYZ, not
    # along a circle. The adjacent caps must retain their straight edges.
    thin = (
        not tube
        and not closed
        and major / minor >= 20
        and len(first) == len(last)
        and ny == 4
        and len(first) >= 9
    )
    chord = {}
    # Long chords on coarse bends amplify area errors if densely staggered.
    # Use aligned strips and keep the full end profiles at both caps.
    stride = ny // 3 if closed else 3 if coarse else 1
    if thin:
        nx = 2 * (len(first) - 1)
        if high - low <= math.pi / 2 + 1e-6:
            stride = 2
        for rim in (first, last):
            for a, b in zip(rim[:-1], rim[1:]):
                mid = tuple((u + v) / 2 for u, v in zip(a, b))
                chord[mid] = [
                    (x + y) / 2 for x, y in zip(project(frame, a), project(frame, b))
                ]
                rim.append(mid)
            rim.sort()
    prev = first
    faces = []
    for j in range(stride, ny + 1, stride):
        if j == ny:
            row = last
        else:
            if tube:
                nx = round(((len(first) - 1) * (ny - j) + (len(last) - 1) * j) / ny)
            shift = 0.5 if closed or (tube and (bool(j % 2) != reverse)) else 0
            y = sides[0][j]
            if tube:
                radial = math.cos(y + frame[-1][5]) * frame[-1][4] * 304.8
                if coarse:
                    shift = 0
                elif radial < 0 and abs(math.cos(low + frame[-1][5])) < 1e-6:
                    nx = max(2, round(nx * (1 + radial / major)))
                elif radial > minor * 0.999 and span < math.pi / 2:
                    shift = 0.25
                elif (
                    radial > minor * 0.95
                    and j in (1, ny - 1)
                    and abs(span - math.pi) > 1e-6
                ):
                    # Bias samples toward the outside seam. Even grids
                    # already sample the middle, so taper off near caps.
                    rim = low if j == 1 else high
                    y += (rim - y) / 4
            elif (
                not closed
                and not thin
                and ny >= 6
                and j in (1, ny - 1)
                and len(frame[-1]) == 6
                and abs(span - math.pi) < 1e-6
                and abs(len(first) - len(last)) >= 2
            ):
                # The outer rail can have more samples than the inner
                # rail, yet still omit its central extremum on an odd grid.
                edge = first if j == 1 else last
                phase = edge[0][1] + frame[-1][5]
                if len(edge) % 2 == 0 and math.cos(phase) * frame[-1][4] > 0.999 * abs(frame[-1][4]):
                    nx = len(edge) - 1
                    shift = 0.5
                    y += (edge[0][1] - y) / 4
            row = [(first[0][0], sides[0][j])]
            row.extend(
                (first[0][0] + span * (i + shift) / nx,
                 y if nx % 2 or nx / 4 < i + shift < 3 * nx / 4 else sides[0][j])
                for i in range(0 if shift else 1, nx)
            )
            if coarse and nx % 2 and radial > minor * 0.999:
                # Split the central interval symmetrically at the crown.
                row.extend((first[0][0] + span * (0.5 + u / nx), y) for u in (-0.25, 0.25))
                row.sort()
            row.append((first[-1][0], sides[0][j]))
        for tri in strip_triangles(prev, row):
            parts = [tri]
            # Restore the skipped meridian sample on both bounding seams.
            # The right seam is the closing edge of the final triangle.
            if stride > 1:
                for i in range(3):
                    a, b, c = tri[i:] + tri[:i]
                    if any(
                        abs(a[0] - x) < 1e-7 and abs(b[0] - x) < 1e-7
                        for x in (first[0][0], first[-1][0])
                    ):
                        seam = [(a[0], sides[0][j - k]) for k in range(1, stride)]
                        edge = sorted([a, b, *seam], reverse=a > b)
                        parts = [[u, w, c] for u, w in zip(edge, edge[1:])]
                        break
            for part in parts:
                faces.append([chord.get(p) or project(frame, p) for p in part])
        prev = row
    return faces


def taper_strip(frame, lower, upper):
    """Refine unequal profile chords in XYZ, keeping the planar rim unchanged."""

    def refine(edge):
        row = []
        for p, q in zip(edge, edge[1:]):
            a, b = project(frame, p), project(frame, q)
            n = 1
            while abs(q[0] - p[0]) > n * math.pi / 8 + 1e-7 and n < 16:
                n *= 2
            row.extend([[x + (y - x) * j / n for x, y in zip(a, b)] for j in range(n)])
        return row + [project(frame, edge[-1])]

    left, right = refine(lower), refine(upper)
    i = j = 0
    while i + 1 < len(left) or j + 1 < len(right):
        triangle = [left[i], right[j]]
        if j + 1 == len(right) or (
            i + 1 < len(left)
            and math.dist(left[i + 1], right[j]) <= math.dist(left[i], right[j + 1])
        ):
            i += 1
            triangle.append(left[i])
        else:
            j += 1
            triangle.append(right[j])
        yield triangle


def trimmed_revolution(frame, edges):
    """Recover non-rectangular trims, including cutouts on a spherical cap."""
    if len(edges) > 128:
        return []
    ends = [p for edge in edges for p in (edge[0], edge[-1])]
    loose = [p for p in ends if sum(math.dist(p, q) < 1e-6 for q in ends) == 1]
    if len(loose) == 2:
        a, b = loose
        # A pole has no physical edge. Test the interior too, since the
        # endpoints of an ordinary complete circle also coincide in XYZ.
        mid = ((a[0] + b[0]) / 2, a[1])
        if abs(a[1] - b[1]) > 1e-6 or abs(a[0] - b[0]) > math.tau + 1e-6:
            return []
        if any(
            math.dist(project(frame, a), project(frame, p)) > 0.001 for p in (b, mid)
        ):
            return []
        edges = edges + [[a, b]]
    return curved_patch(frame, edges)


def apex_fan(frame, edges):
    """Two generator lines meet at a cone apex in XYZ, but not in UV."""
    if len(edges) != 3:
        return []
    arcs = [e for e in edges if abs(e[0][0] - e[-1][0]) > 1e-7]
    if len(arcs) != 1 or len(arcs[0]) < 3:
        return []
    arc = arcs[0]
    tips = []
    bases = []
    for edge in edges:
        if edge is arc:
            continue
        if len(edge) != 2:
            return []
        a, b = sorted(
            edge, key=lambda p: min(math.dist(p, q) for q in (arc[0], arc[-1]))
        )
        if min(math.dist(a, q) for q in (arc[0], arc[-1])) > 1e-6:
            return []
        bases.append(a)
        tips.append(b)
    if math.dist(*bases) < 1e-6 or any(
        abs(base[0] - tip[0]) > 1e-6 for base, tip in zip(bases, tips)
    ):
        return []
    if abs(tips[0][0] - tips[1][0]) < 1e-6:
        return []
    apex = project(frame, tips[0])
    if math.dist(apex, project(frame, tips[1])) > 0.001:
        return []
    return [[apex, project(frame, a), project(frame, b)] for a, b in zip(arc, arc[1:])]


def trimmed_grid(grid, edges):
    """Join near-coincident trim endpoints in physical space on a Hermite patch."""
    if not 3 <= len(edges) <= 128:
        return []
    paths = [list(edge) for edge in edges]
    ends = []
    for path in paths:
        for i in (0, -1):
            uv = path[i]
            if any(
                not axis[0] - 1e-4 <= x <= axis[-1] + 1e-4
                for x, axis in zip(uv, grid[:2])
            ):
                return []
            xyz = hermite_point(grid, *uv)
            for other, point in ends:
                if math.dist(other, uv) < 1e-4 and math.dist(point, xyz) < 0.01:
                    path[i] = other
                    break
            else:
                ends.append((uv, xyz))
    # A degenerate boundary can be absent at a pole. Only close it if
    # every knot and interval midpoint maps to the same physical point.
    loose = [p for p in ends if sum(p[0] == e[i] for e in paths for i in (0, -1)) == 1]
    if len(loose) == 2:
        (a, origin), (b, end) = loose
        if abs(a[0] - b[0]) < 1e-7 and math.dist(origin, end) < 0.001:
            knots = grid[1]
            samples = list(knots) + [(x + y) / 2 for x, y in zip(knots, knots[1:])]
            if all(
                math.dist(origin, hermite_point(grid, a[0], t)) < 0.001 for t in samples
            ):
                paths.append([a, b])
    loops = rings(paths)
    if not loops:
        return []
    # Subdivide along knot lines to preserve curvature between trim samples.
    faces = []
    for quad in extrude(loops, 0, 0):
        a, b, c, d = quad
        xs = [a[0], *(x for x in grid[0] if a[0] < x < b[0]), b[0]]
        for x, xx in zip(xs, xs[1:]):
            rails = []
            for t in (x, xx):
                f = (t - a[0]) / (b[0] - a[0])
                low = a[1] + f * (b[1] - a[1])
                high = d[1] + f * (c[1] - d[1])
                rails.append((t, low, high))
            n = min(len(grid[1]), 32)
            if len(faces) + n > 16384:
                return []
            rows = [
                [hermite_point(grid, t, lo + (hi - lo) * j / n) for t, lo, hi in rails]
                for j in range(n + 1)
            ]
            faces.extend([l, r, rr, ll] for (l, r), (ll, rr) in zip(rows, rows[1:]))
    return faces


def recover_freeform(cache, faces, box, patch_counts=None):
    """Retry a collapsed import only when profile records can fill its missing spans."""

    def error(mesh):
        if not mesh:
            return float("inf")
        axes = ([point[i] for face in mesh for point in face] for i in range(3))
        return max(
            max(abs(min(axis) - lo), abs(max(axis) - hi)) / max(hi - lo, 1)
            for axis, lo, hi in zip(axes, *box)
        )

    before = error(faces)
    if before < 0.1:
        return []
    if patch_counts is None:
        patch_counts = {}
    groups = surface_mesh(
        cache,
        wall=True,
        repair=True,
        recover_tapers=True,
        freeform=True,
        patch_counts=patch_counts,
    )
    trims = patch_counts.pop("_trim_limits", [])
    candidate = [face for group in groups for face in group]
    if error(candidate) >= min(before, 0.1):
        return []
    if not all(
        lo - 0.1 <= x <= hi + 0.1
        for face in candidate
        for point in face
        for x, lo, hi in zip(point, *box)
    ):
        if not (
            len(trims) == 6
            and patch_counts["decoded_frames"] == patch_counts["rendered_patches"]
            and all(
                abs(x - y) <= 0.1
                for x, y in zip(trims, [t for pair in zip(*box) for t in pair])
            )
            and error(candidate) <= 0.02
            and all(
                lo - 2 <= x <= hi + 2
                for face in candidate
                for point in face
                for x, lo, hi in zip(point, *box)
            )
        ):
            return []
        patch_counts["bounds_source"] = "Sampled trim edges"
    return candidate
