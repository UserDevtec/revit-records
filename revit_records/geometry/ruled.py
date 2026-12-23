"""Reconstruct paired Hermite boundaries on ruled wall panels."""

from bisect import bisect_right
import math
import re
import struct


def boundary(points, knots, side, y):
    i = max(0, min(len(knots) - 2, bisect_right(knots, y) - 1))
    h = knots[i + 1] - knots[i]
    t = (y - knots[i]) / h
    a, b = points[2 * i + side], points[2 * i + side + 2]
    return [
        (
            a[d] * (1 - 3 * t * t + 2 * t**3)
            + b[d] * (3 * t * t - 2 * t**3)
            + h * (a[d + 6] * t * (1 - t) ** 2 - b[d + 6] * t * t * (1 - t))
        )
        * 304.8
        for d in range(3)
    ]


def ruled_panel(v, box):
    if not box:
        return []
    patches = {}
    for m in re.finditer(rb"\x01\x00\x00\x01", v):
        if m.start() < 179 or m.end() + 4 > len(v):
            continue
        key = struct.unpack_from("<I", v, m.start() - 179)[0]
        n = struct.unpack_from("<I", v, m.end())[0]
        j = m.end() + 4
        end = j + n * 96
        if not (key and 4 <= n <= 2048 and end + 24 <= len(v)):
            continue
        count, u0, u1, k = struct.unpack_from("<IddI", v, end)
        if count != 2 or 2 * k != n or end + 24 + 8 * k > len(v) or not u0 < u1:
            continue
        knots = struct.unpack_from(f"<{k}d", v, end + 24)
        if not all(-1e5 < a < b < 1e5 for a, b in zip(knots, knots[1:])):
            return []
        points = list(struct.iter_unpack("<12d", v[j:end]))
        if not all(abs(x) < 1e5 for point in points for x in point):
            return []
        patches[key] = (points, knots, u0, u1)
    if len(patches) != 2:
        return []
    left, right = patches.values()
    if left[1:] != right[1:]:
        return []
    knots, u0, u1 = left[1:]
    samples = set(knots)
    seams = set()
    for m in re.finditer(rb"\x04\x82\x08\x00", v):
        if m.start() + 32 > len(v):
            continue
        a, b, e, d, f, g, n = struct.unpack_from("<7I", v, m.end())
        if a not in patches or not (b and e and d and f and g and n) or n > 4096:
            continue
        start = m.start() + 32
        if start + 32 * (n + 2) > len(v):
            continue
        uv = [struct.unpack_from("<dd", v, start + 32 * q) for q in range(n + 2)]
        for side, u in enumerate((u0, u1)):
            if all(
                abs(x - u) < 0.0002 and knots[0] - 1e-6 <= y <= knots[-1] + 1e-6
                for x, y in uv
            ):
                seams.add((a, side))
                samples.update(y for x, y in uv)
    if len(seams) != 4:
        return []
    rings = []
    previous = -math.inf
    for y in sorted(samples):
        if y - previous < 1e-7:
            continue
        previous = y
        ring = [
            boundary(patch[0], knots, side, y)
            for patch, side in ((left, 0), (left, 1), (right, 1), (right, 0))
        ]
        if any(
            not low - 0.1 <= x <= high + 0.1
            for p in ring
            for x, low, high in zip(p, *box)
        ):
            return []
        rings.append(ring)
    if len(rings) < 2:
        return []
    return [rings[0][::-1], rings[-1]] + [
        [a[k - 1], a[k], b[k], b[k - 1]]
        for a, b in zip(rings, rings[1:])
        for k in range(4)
    ]
