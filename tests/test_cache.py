"""Synthetic indexed geometry and circular profile checks."""

import math
import struct
import unittest
from revit_records.geometry.surface import indexed_mesh, fit_rims


class MeshCacheTests(unittest.TestCase):
    def test_triangle(self):
        record = struct.pack(
            "<16sI3fI9fI3H",
            bytes([2]),
            1,
            0,
            0,
            1,
            3,
            0,
            0,
            0,
            1,
            0,
            0,
            0,
            1,
            0,
            1,
            0,
            1,
            2,
        )
        self.assertEqual(
            indexed_mesh(record), [[[0, 0, 0], [304.8, 0, 0], [0, 304.8, 0]]]
        )
        self.assertFalse(indexed_mesh(record[:-1]))
        self.assertFalse(indexed_mesh(record[:-2] + bytes([3, 0])))
        self.assertFalse(indexed_mesh(record[:-10] + bytes(4) + record[-6:]))

    def test_two_rims(self):
        u, w = (1, 0, 0), (0, 1, 0)
        planes = {1: ((0, 0, 0), u, w, (0, 0, 1, 0, 0))}
        seams = []
        for k, y in [(2, 0), (3, math.pi / 2)]:
            planes[k] = ((0, 0, 1 + math.sin(y)), u, w, None)
            r = 3 + math.cos(y)
            seams.append(
                (1, k, [(x, y, r * math.cos(x), r * math.sin(x)) for x in (0, 1, 2)], 0)
            )
        self.assertFalse(fit_rims(planes, seams[:1]))
        self.assertEqual(fit_rims(planes, seams), {1})
        self.assertAlmostEqual(math.dist(planes[1][-1], (0, 0, 1, 3, 1)), 0)
