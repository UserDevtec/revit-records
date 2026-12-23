"""Synthetic reference checks for family geometry and formula records."""

import math
import struct
import unittest
from family_structure import formulas, after_constraints
from relations import independent_operands
from surface import fit_tapers, project


class FamilyShapeTests(unittest.TestCase):
    def test_operands(self):
        cache = bytes(111) + struct.pack("<IqIqqIq", 1, 21, 2, 22, 23, 1, 23)
        self.assertEqual(independent_operands(cache), {23})
        self.assertFalse(independent_operands(cache[:-1]))
        self.assertFalse(independent_operands(cache[:-8] + struct.pack("<q", 99)))

    def test_constraints(self):
        term = struct.pack("<dqiB", 1.0, 100, -1, 0)
        row = struct.pack("<I", 2) + term * 2 + bytes(8)
        self.assertEqual(
            after_constraints(row + struct.pack("<q", 17), 0, {17: "P"}), len(row)
        )
        self.assertEqual(after_constraints(row[:-1], 0, {}), 0)

    def test_negated_reference(self):
        params = {5678: {"values": [0]}}
        root = bytes.fromhex("ffffffff1a11") + bytes(16) + struct.pack("<q", 5678)
        unary = bytes.fromhex("01000000ffffffff610c")
        formulas(
            root + unary * 2 + struct.pack("<qq", 1234, 1234),
            params,
            {1234: {"name": "Height"}},
        )
        self.assertEqual(params[5678]["formula"], "-Height")

    def test_chamfer(self):
        def plane(z):
            return ((0, 0, z), (1, 0, 0), (0, 1, 0), None)

        frames = {1: plane(0), 2: plane(0), 3: plane(0.8)}
        seams = []
        for y, key, r in [(0, 2, 1), (1, 3, 1.6)]:
            seams.append(
                (
                    1,
                    key,
                    [(a, y, r * math.cos(a), r * math.sin(a)) for a in (0, 1, 2)],
                    0,
                )
            )
        fit_tapers(frames, seams, {1: (0, 0, 1)})
        self.assertAlmostEqual(project(frames[1], (0, 0.5))[0], 1.3 * 304.8)
