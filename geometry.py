"""Common geometry primitives observed in Revit 2026 payloads, with checks."""

import math
import re
import struct

MARKER = bytes.fromhex("04000801")
FEET = 304.8


def mm(x):
    return round(x * FEET, 3)


def xyz(coords):
    return [mm(t) for t in coords]


def markers(v):
    return [m.start() for m in re.finditer(MARKER, v) if 8 <= m.start() <= len(v) - 68]


def segment(v, pos):
    lo, hi, x, y, z, a, b, c = struct.unpack_from("<8d", v, pos + 4)
    if not (
        all(abs(t) < 1e6 for t in (lo, hi, x, y, z))
        and abs(math.hypot(a, b, c) - 1) < 1e-8
        and 1e-7 < hi - lo < 1e6
    ):
        return None
    return tuple(
        tuple(u + s * t for u, t in zip((x, y, z), (a, b, c))) for s in (lo, hi)
    )


def line(v, pos):
    ends = segment(v, pos)
    if not ends:
        return
    a, b = ends
    return dict(start_mm=xyz(a), end_mm=xyz(b), length_mm=mm(math.dist(a, b)))


def wall_path(v, arc):
    for pos in markers(v):
        if struct.unpack_from("<q", v, pos - 8)[0] != int(arc):
            continue
        if not arc:
            return line(v, pos)
        if pos + 100 > len(v):
            continue
        lo, hi, ax, ay, az, bx, by, bz, r, x, y, z = struct.unpack_from(
            "<12d", v, pos + 4
        )
        if not (
            0 < hi - lo <= math.tau
            and abs(lo) < 100
            and 0 < r < 1e5
            and all(abs(t) < 1e6 for t in (x, y, z))
            and az == bz == 0
            and abs(math.hypot(ax, ay) - 1) < 1e-8
            and abs(math.hypot(bx, by) - 1) < 1e-8
            and abs(ax * bx + ay * by) < 1e-8
        ):
            continue

        def at(t):
            return xyz(
                (
                    x + r * (ax * math.cos(t) + bx * math.sin(t)),
                    y + r * (ay * math.cos(t) + by * math.sin(t)),
                    z,
                )
            )

        return dict(
            start_mm=at(lo),
            end_mm=at(hi),
            mid_mm=at((lo + hi) / 2),
            center_mm=xyz((x, y, z)),
            radius_mm=mm(r),
            length_mm=mm((hi - lo) * r),
            sweep_rad=round((hi - lo) * (ax * by - ay * bx), 12),
        )


def circles(v, positions):
    if len(positions) % 2 or any(
        b - a != 117 for a, b in zip(positions, positions[1:])
    ):
        return
    loops = []
    for first, second in zip(positions[::2], positions[1::2]):
        records = []
        for pos in (first, second):
            if pos + 100 > len(v):
                return
            lo, hi, ax, ay, az, bx, by, bz, r, x, y, z = struct.unpack_from(
                "<12d", v, pos + 4
            )
            if not (
                abs(hi - lo - math.pi) < 1e-8
                and abs(lo) < 10
                and 0 < r < 1e5
                and all(abs(t) < 1e6 for t in (x, y, z))
                and az == bz == 0
                and abs(math.hypot(ax, ay) - 1) < 1e-8
                and abs(math.hypot(bx, by) - 1) < 1e-8
                and abs(ax * bx + ay * by) < 1e-8
            ):
                return
            records.append(
                (
                    x,
                    y,
                    z,
                    r,
                    ax * math.cos(lo) + bx * math.sin(lo),
                    ay * math.cos(lo) + by * math.sin(lo),
                )
            )
        if (
            math.dist(records[0][:4], records[1][:4]) > 1e-7
            or math.dist(records[0][4:], [-t for t in records[1][4:]]) > 1e-7
        ):
            return
        loops.append((x, y, z, r))
    x, y, z, r = loops[0]
    for i, (u, w, h, t) in enumerate(loops[1:], 1):
        if abs(h - z) > 1e-7 or math.hypot(x - u, y - w) + t >= r:
            return
        if any(math.hypot(u - a, w - b) <= c + t for a, b, _, c in loops[1:i]):
            return

    def ring(x, y, z, r):
        return [
            xyz(
                (
                    x + r * math.cos(j * math.tau / 96),
                    y + r * math.sin(j * math.tau / 96),
                )
            )
            for j in range(96)
        ]

    return dict(
        circles=[dict(center_mm=xyz(c[:3]), radius_mm=mm(c[3])) for c in loops],
        outline_mm=ring(*loops[0]),
        holes_mm=[ring(*q) for q in loops[1:]],
        bounds_mm=[mm(2 * r)] * 2,
        area_m2=round(
            math.pi * (r * r - sum(q[3] ** 2 for q in loops[1:])) * 0.3048**2, 6
        ),
        elevation_mm=mm(z),
        perimeter_mm=mm(math.tau * sum(q[3] for q in loops)),
    )


def profiles(v):
    """Read the consecutive indexed edge array. Outer edges can run backwards."""
    positions = markers(v)
    if len(positions) >= 2 and positions[1] - positions[0] == 117:
        return circles(v, positions)
    if len(positions) < 3 or any(q - p != 84 for p, q in zip(positions, positions[1:])):
        return
    edges = {}
    traced = []
    for pos in positions:
        key = struct.unpack_from("<q", v, pos - 8)[0]
        ends = segment(v, pos)
        if not ends or not 0 <= key < len(positions) or key in edges:
            return
        a, b = ends
        if abs(a[2] - b[2]) > 1e-6:
            return
        lo, hi = struct.unpack_from("<dd", v, pos + 4)
        traced.append((a, b))
        if abs(lo) < 1e-7:
            edges[key] = (a, b)
        elif abs(hi) < 1e-7:
            edges[key] = (b, a)
        else:
            edges[key] = (a, b)
    # Trimmed Revit sketch curves can use arbitrary parameter intervals.
    # Their storage order may be continuous even if the numeric IDs are not.
    if all(
        math.dist(x[1], y[0]) < 1e-6 for x, y in zip(traced, traced[1:] + traced[:1])
    ):
        edges = dict(enumerate(traced))
    loops = []
    ring = []
    z = edges[0][0][2]
    for i in range(len(edges)):
        a, b = edges[i]
        if abs(a[2] - z) > 1e-6 or (ring and math.dist(a, edges[i - 1][1]) > 1e-6):
            return
        ring.append(a)
        if math.dist(b, ring[0]) < 1e-6:
            if len(ring) < 3:
                return
            loops.append([xyz(pt[:2]) for pt in ring])
            ring = []
    if ring or not loops:
        return

    def pairs(loop):
        return zip(loop, loop[1:] + loop[:1])

    def area(loop):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in pairs(loop))) / 2e6

    outer = loops[0]
    net = area(outer) - sum(area(loop) for loop in loops[1:])
    if net <= 0:
        return
    # Reject separate islands instead of treating them as holes.
    for loop in loops[1:]:
        for x, y in loop:
            if (
                sum(
                    (a[1] > y) != (b[1] > y)
                    and x < a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1])
                    for a, b in pairs(outer)
                )
                % 2
                != 1
            ):
                return
    spans = [round(max(q) - min(q), 3) for q in zip(*outer)]
    result = dict(
        outline_mm=outer,
        bounds_mm=spans,
        elevation_mm=mm(z),
        area_m2=round(net, 6),
        perimeter_mm=round(
            sum(math.dist(a, b) for loop in loops for a, b in pairs(loop)), 3
        ),
    )
    if len(loops) > 1:
        result["holes_mm"] = loops[1:]
    elif len(outer) == 4 and abs(net - spans[0] * spans[1] / 1e6) < 1e-6:
        result["rectangle_m2"] = result["area_m2"]
    return result


def transform_marker(v):
    marker = v.find(bytes.fromhex("ffffffffca07"))
    if marker >= 0 and v[marker + 6 : marker + 12] == bytes.fromhex("ffffffff400d"):
        marker += 6
    return marker


def transform(v):
    marker = transform_marker(v)
    if marker < 0 or marker + 102 > len(v):
        return
    t = struct.unpack_from("<12d", v, marker + 6)
    if not all(abs(c) < 1e6 for c in t):
        return
    axes = [t[:3], t[3:6], t[6:9]]
    if any(
        abs(sum(x * y for x, y in zip(a, b)) - int(i == j)) > 1e-7
        for i, a in enumerate(axes)
        for j, b in enumerate(axes)
    ):
        return
    return dict(origin_mm=xyz(t[9:]), basis_rows=axes)
