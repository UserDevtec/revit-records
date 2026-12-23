"""Regression tests for joined mullions and analytical surface openings."""

import struct
import unittest
from unittest.mock import patch

from revit_records.geometry.analytical import faces, read_surface
from revit_records.geometry.measure import area
from revit_records.geometry.surface import surface_mesh


class CoverageTests(unittest.TestCase):
    def test_directed_cap(self):
        # Two coincident opposing faces sharing the same triangular rim.
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), None)
        points = [(0, 0), (1, 0), (0, 1)]

        def mesh(flags, mullion=True):
            cache = b"".join(
                struct.pack(
                    "<4s7I8d",
                    bytes([flag, 0x82, 8, 0]),
                    1,
                    2,
                    1,
                    1,
                    1,
                    1,
                    0,
                    *a,
                    *a,
                    *b,
                    *b
                )
                for flag, a, b in zip(flags, points, points[1:] + points[:1])
            )
            with patch("revit_records.geometry.surface.frames", return_value={1: frame, 2: frame}):
                return surface_mesh(cache, mullion=mullion)

        for flags, active, count in [
            ([228] * 3, True, 1),
            ([228, 4, 228], True, 2),
            ([228] * 3, False, 2),
        ]:
            groups = mesh(flags, active)
            self.assertEqual(len(groups), 1)
            self.assertEqual(len(groups[0]), count)

    def test_opening_references(self):
        label = struct.pack("<I", 1) + b"x\0"
        record = (
            b"\x27\x06"
            + bytes(111)
            + b"\xfc\x08"
            + label
            + struct.pack("<I9d", 3, 0, 0, 0, 1, 0, 0, 0, 1, 0)
            + label
            + struct.pack("<Iqq", 2, 123, 456)
        )
        self.assertEqual(read_surface(record)["opening_ids"], [123, 456])
        self.assertNotIn("opening_ids", read_surface(record[:-1]))

    def test_vertical_openings(self):
        def rect(x, y, w, h, z=3):
            return [(z, x, y), (z, x + w, y), (z, x + w, y + h), (z, x, y + h)]

        wall = rect(0, 0, 12, 10)
        cuts = [rect(1, 0, 2, 7), rect(6, 4, 3, 3)]
        self.assertAlmostEqual(sum(map(area, faces(wall, cuts))), 97)
        self.assertAlmostEqual(sum(map(area, faces(wall, [rect(1, 1, 3, 3, 4)]))), 120)
