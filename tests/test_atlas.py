"""Synthetic analytical lines and void boundaries, independent of Revit."""

import struct
import unittest

from revit_records.geometry.analytical import structural
from revit_records.geometry.measure import area
from revit_records.geometry.mesh import make


def edge(x, y, dx, dy):
    return struct.pack("<4s8d", b"\x04\x02\x08\x01", 0, 1, x, y, 0, dx, dy, 0)


class AtlasTests(unittest.TestCase):
    def test_member_requires_category_and_complete_unit_vector(self):
        raw = b"\x31\x01" + edge(0, 0, 0, 1)
        self.assertEqual(structural(raw, -2009662)["end_mm"], [0, 304.8, 0])
        self.assertIsNone(structural(raw, -2009664))
        self.assertIsNone(structural(raw[:-1], -2009662))
        self.assertIsNone(structural(raw + edge(0, 1, 0, 1), -2009662))

    def test_panel_requires_closed_loop(self):
        raw = b"\x09\x01" + bytes(255) + struct.pack("<Iq", 1, 42)
        raw += edge(0, 0, 1, 0) + edge(1, 0, 0, 1) + edge(1, 1, -1, 0)
        self.assertIsNone(structural(raw, -2009664))
        panel = structural(raw + edge(0, 1, 0, -1), -2009664)
        self.assertEqual(panel["opening_ids"], [42])
        hole = [[100, 100, 0], [200, 100, 0], [200, 200, 0], [100, 200, 0]]
        panel["opening_boundaries_mm"] = [hole]
        self.assertAlmostEqual(sum(area(f) for f in make(panel, [])), 304.8**2 - 100**2)
        outline = make(dict(kind="AnalyticalOpening", boundary_mm=hole), [])
        self.assertEqual([len(s) for s in outline], [2] * 4)
