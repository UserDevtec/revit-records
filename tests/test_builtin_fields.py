"""Record-level tests with synthetic data only."""

import math
import struct
import unittest
from revit_records.decode.builtin_fields import material, stored, fields
from revit_records.geometry.surface import (
    chord_strips,
    rail_point,
    project,
    symbol_meridians,
)


class BuiltInTests(unittest.TestCase):
    def test_optional_material_descriptors(self):
        for tags in (bytes(8), b"\xff" * 4 + b"\xac\x0c" + b"\xff" * 4 + b"\x56\x0c"):
            v = bytearray(81)
            v[71:73] = b"\x9c\x0a"
            v += struct.pack("<I", 4) + "Clay".encode("utf-16le") + tags + bytes(48)
            v += (
                struct.pack("<ff", 0.45, 0.75)
                + bytes(16)
                + struct.pack("<ii", 0x332211, 63)
            )
            row = material(v, 0)
            self.assertEqual(
                row,
                {
                    -1140355: "Clay",
                    -1002550: 0x332211,
                    -1002551: 45,
                    -1002553: 75,
                    -1002554: 63,
                },
            )
            self.assertFalse(material(v[:-1], 0))

    def test_freeform(self):
        v = bytearray(180)
        v[:2] = bytes.fromhex("6e08")
        struct.pack_into("<q", v, 46, 123)
        struct.pack_into("<qqI", v, 46 + 67, -1, 456, 57406)
        struct.pack_into("<qi", v, 150, -1006205, 0)
        self.assertEqual(
            stored(v, 123),
            {-1006200: -1, -1002107: 456, -1001808: 57406, -1006205: 0, -1001807: 0},
        )
        self.assertFalse(stored(v[:112], 123))
        v[46 + 87] = 1
        self.assertEqual(stored(v, 123)[-1001807], 1)
        v[46 + 87] = 255
        self.assertNotIn(-1001807, stored(v, 123))

    def test_material_cost(self):
        v = bytearray(90)
        v[71:73] = bytes.fromhex("9c0a")
        for cost in (0.0, 29.5):
            payload = v + struct.pack("<dq", cost, -1001205)
            self.assertEqual(material(payload, 0)[-1001205], cost)
            self.assertNotIn(-1001205, material(payload[:-1], 0))

    def test_unresolved_level(self):
        self.assertNotIn(
            -1002062, fields({}, {}, {"kind": "FamilyInstance", "level": -1})
        )

    def test_chord_split(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1))
        ring = [(0, 0), (math.pi / 2, 0), (math.pi / 2, 1), (0, 1)]
        faces = chord_strips(frame, [ring], [[(math.pi / 4, 0, 0)]], False)
        for actual in faces[0][0][:2]:
            self.assertAlmostEqual(actual, 152.4)

    def test_two_rail_interpolation(self):
        rails = {
            -1: [(0, [0, 0, 0]), (1, [2, 0, 0])],
            0: [(0, [0, 1, 0]), (0.5, [1, 1, 1]), (1, [2, 1, 0])],
        }
        self.assertEqual(rail_point(rails, 0.5, -0.5), [1, 0.5, 0.5])

    def test_symbol_meridian(self):
        data = bytearray(188)
        data[:4] = bytes.fromhex("04000800")
        struct.pack_into("<I", data, 8, 7)
        struct.pack_into("<3dIH", data, 158, 0, 0, 1, 123, 0x78B)
        data += bytes.fromhex("04000801") + struct.pack(
            "<8d", 0, 1, 2, 0, 1, 0.6, 0, 0.8
        )
        planes = {7: ((0, 0, 0), (1, 0, 0), (0, 1, 0), None)}
        symbol_meridians(data[:-1], planes)
        self.assertIsNone(planes[7][-1])
        symbol_meridians(data, planes)
        self.assertAlmostEqual(project(planes[7], (0, 0.5))[0], 2.3 * 304.8)
