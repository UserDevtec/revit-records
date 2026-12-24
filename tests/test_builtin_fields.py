"""Record-level tests with synthetic data only."""

import math
import struct
import unittest
from revit_records.decode.builtin_fields import material, stored, fields, style_name, view_slots
from revit_records.geometry.surface import (
    chord_strips,
    rail_point,
    project,
    symbol_meridians,
)


class BuiltInTests(unittest.TestCase):
    def test_material_export_modes_and_glow(self):
        prefix = bytearray(81)
        prefix[71:73] = b"\x9c\x0a"
        for mode in (0, 1, 2, 9):
            slot = struct.pack("<qi", -1019012, mode) if mode else b""
            v = prefix + slot + bytes.fromhex("ffffffff6401")
            v += struct.pack("<I", 4) + "Clay".encode("utf-16le") + bytes(88)
            row = material(v + b"\x01" + bytes(7), 0)
            self.assertEqual(row[-1002552], 1)
            self.assertEqual(row.get(-1019012), mode if mode < 3 else None)
            self.assertNotIn(-1002552, material(v, 0))

    def test_handles_follow_counted_references(self):
        v = bytearray(170)
        v[:2] = bytes.fromhex("6e08")
        struct.pack_into("<q", v, 46, 123)
        v += bytes.fromhex("7d9f0b000200000000000000") + bytes(4)
        v += struct.pack("<4I", 2, 12, 14, 0)
        for flag in (0, 1):
            block = v + struct.pack("<BIqq", flag, 1, 42, -1002107)
            self.assertEqual(stored(block, 123)[-1001131], flag)
            parent = v[:182] + struct.pack("<qB", 76, 0) + block[182:]
            self.assertEqual(stored(parent, 123)[-1001131], flag)
        self.assertNotIn(-1001131, stored(v, 123))
        struct.pack_into("<I", v, 186, 2**32 - 1)
        self.assertNotIn(-1001131, stored(v + bytes(10), 123))

    def test_view_and_browser_scale(self):
        v = bytearray(130) + bytes.fromhex("ffffffffd10c")
        v += struct.pack("<II", 0, 3) + "???".encode("utf-16le")
        end = len(v)
        v += bytes.fromhex("ffffffffd011") + bytes(240)
        struct.pack_into("<q", v, end + 22, 43)
        struct.pack_into("<d", v, end + 134, 1 / 24)
        struct.pack_into("<qq", v, end + 206, -1, 98)
        browser, proxy = view_slots(v, "7c04", 120)
        self.assertEqual(proxy, 98)
        self.assertEqual(browser[-1005150], 24)
        self.assertEqual(browser[-1005151], -1)
        self.assertEqual(browser[-1005112], "???")
        plan, _ = view_slots(v, "7804", 120)
        self.assertEqual(plan[-1005151], 24)
        self.assertEqual(plan[-1002000], 43)
        self.assertEqual(plan[-1005176], -1)
        self.assertEqual(view_slots(v[:end], "7804", 120), ({}, None))

    def test_counted_style_names(self):
        text = struct.pack("<I", 4) + "Fine".encode("utf-16le")
        self.assertEqual(style_name(bytes(151) + text, "df10"), "Fine")
        self.assertIsNone(style_name(bytes(151) + text[:-1], "df10"))
        unit = bytes(8) + "autodesk.unit".encode("utf-16le")
        self.assertEqual(style_name(bytes(602) + text + unit, "be00"), "Fine")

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
