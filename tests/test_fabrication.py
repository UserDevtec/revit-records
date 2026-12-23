"""Independent geometry and input rejection checks for the steel reader."""

import unittest
from revit_records.decode.fabrication import page, parts, decode
from revit_records.geometry.measure import limits


class FabricationTests(unittest.TestCase):
    def test_literal_and_overlap(self):
        data = bytes([1]) + b"abcd" + bytes([0x5C, 0, 17])
        self.assertEqual(page(data, 0), (b"abcdabcd", len(data)))
        with self.assertRaises(ValueError):
            page(bytes([0x40, 1, 17]), 0)

    def test_unsupported_drawing(self):
        for data in [b"", bytes(4) + b"AC1032", bytes(16)]:
            with self.assertRaises(ValueError):
                decode(data)

    def test_parts_use_grid_and_stack_dimensions(self):
        s = dict(
            length=510,
            width=360,
            lower=15,
            upper=13,
            dx=120,
            dy=110,
            nx=3,
            ny=2,
            hole=22,
            diameter=20,
            head_d=38,
            washer_d=42,
            head_h=12,
            nut_h=19,
            washer_h=4,
            grip=28,
            bolt_length=60,
            assembly="A",
            grade="B",
            standard="C",
        )
        lower, upper, bolts = parts(s)

        def box(item):
            return limits([v for face in item[0] for v in face])

        self.assertEqual(box(lower), [-255, 255, -180, 180, -15, 0])
        self.assertEqual(box(upper), [-255, 255, -180, 180, 0, 13])
        self.assertEqual(box(bolts), [-141, 141, -76, 76, -47, 25])
        self.assertEqual(bolts[1][0]["value"], 6)
        for part in [lower, upper]:
            self.assertTrue(
                any(x == 131 and y == 55 for face in part[0] for x, y, z in face)
            )
