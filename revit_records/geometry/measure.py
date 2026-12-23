"""Shared mesh measurements in model units."""

import math


def area(points):
    """Fan triangulation for a triangle or convex strip in XYZ millimetres."""
    origin = points[0]
    vectors = [tuple(x - y for x, y in zip(p, origin)) for p in points[1:]]
    return sum(
        math.hypot(b * f - c * e, c * d - a * f, a * e - b * d) / 2
        for (a, b, c), (d, e, f) in zip(vectors, vectors[1:])
    )


def limits(points):
    return [op(axis) for axis in zip(*points) for op in (min, max)]
