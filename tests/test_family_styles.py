"""Synthetic family editor records with no library content."""

import math
import struct
import unittest

from revit_records.decode import family_styles
from revit_records.decode.builtin_fields import view_slots


def counted(text):
    data = text.encode("utf-16le")
    return struct.pack("<I", len(data) // 2) + data


def record(tag, pos, marker):
    return bytes.fromhex(tag) + bytes(pos - 2) + bytes.fromhex("ffffffff" + marker)


class FamilyStyleTests(unittest.TestCase):
    def test_dimension_type_zero_and_ambiguous_links(self):
        types = {0: "be00", 42: "be00", 7: "8604"}

        def link(key):
            return struct.pack("<qqiii", key, -1, 0, -1, 6)

        data = bytes(450) + link(7) + link(0)
        self.assertEqual(family_styles.dimension_type(data, types), 0)
        self.assertIsNone(family_styles.dimension_type(data + link(42), types))
        self.assertIsNone(family_styles.dimension_type(data[:-1], types))

    def test_level_keeps_internal_elevation_and_type(self):
        v = bytearray(768)
        v[:2] = bytes.fromhex("e709")
        v[42:48] = bytes.fromhex("fd0201000000")
        name = counted("Landing")
        v[115:115 + len(name)] = name
        struct.pack_into("<q", v, 301, 18)
        struct.pack_into("<qq", v, 318, -1012201, 31)
        struct.pack_into("<d", v, len(v) - 56, 4.25)
        fields, typ = family_styles.level_slots(v, 21, {18: "e809"})
        self.assertEqual(typ, 18)
        self.assertEqual(fields, {-1007102: 4.25, -1008000: "Landing", -1012201: 31})
        self.assertIsNone(family_styles.level_slots(v, 21, {18: "be00"})[1])

    def test_font_and_pen_links(self):
        style = record("df10", 109, "9010") + bytes(16)
        style += struct.pack("<qqiBBBd", 30, 31, 0, 1, 0, 1, 0.005)
        style += struct.pack("<dq", 0.75, -1006327)
        font = record("4c08", 105, "")[:-4] + struct.pack("<q", 10)
        font += (
            bytes.fromhex("ffffffff4908")
            + counted("Verdana")
            + struct.pack("<dI", 0.014, 0)
        )
        group = record("e102", 113, "de02") + struct.pack("<Iq", 1, 32)
        pen = (
            record("cc08", 105, "c808")
            + struct.pack("<q", 31)
            + bytes(28)
            + struct.pack("<ii", 4, 0x3377AA)
        )
        records = {10: style, 30: font, 31: group, 32: pen}
        slots = {}
        family_styles.resolve(records, slots)
        self.assertEqual(slots[10][-1006300], "Verdana")
        self.assertEqual(slots[10][-1006301], 0.014)
        self.assertEqual(slots[10][-1006303], 4)
        self.assertEqual(slots[10][-1006304], 0x3377AA)
        self.assertEqual(
            [slots[10][pid] for pid in (-1006311, -1006312, -1006313)], [1, 0, 1]
        )
        self.assertEqual(slots[10][-1006327], 0.75)
        records[32] = pen[:-2]
        slots = {}
        family_styles.resolve(records, slots)
        self.assertNotIn(-1006304, slots[10])

    def test_view_type_uses_counted_reference_label(self):
        v = record("8604", 105, "9010") + bytes(16) + counted("Callout")
        v += struct.pack("<5qiiB", 44, 45, -1, -1, 88, 112, -1, 1) + counted(
            "Section A"
        )
        slots = {-1002001: "Section A"}
        family_styles.style_slots({}, 12, v, "8604", slots)
        self.assertEqual(slots[-1002002], "Section")
        self.assertEqual(slots[-1008210], 88)
        self.assertEqual(slots[-1005122], "Callout")
        self.assertEqual(slots[-1008205], 44)
        self.assertEqual(slots[-1008206], 45)

    def test_display_model_and_hidden_lines(self):
        v = record("7804", 120, "d10c") + counted("") + counted("Main")
        end = len(v)
        v = bytearray(v + bytes.fromhex("ffffffffd011") + bytes(300))
        struct.pack_into("<i", v, end + 226, 2)
        v += struct.pack("<i", 1) + bytes(10) + bytes.fromhex("ffffffffbe08")
        slots, _ = view_slots(v, "7804", 83)
        self.assertEqual(slots[-1005161], 2)
        self.assertEqual(slots[-1154613], 1)
        self.assertNotIn(-1154613, view_slots(v[:-1], "7804", 83)[0])

    def test_arrow_style(self):
        v = (
            record("e309", 111, "9010")
            + bytes(16)
            + struct.pack("<qiiBBI", 45, 8, 1, 0, 1, 1)
        )
        v += struct.pack("<dq", math.pi / 3, -1006426)
        slots = {}
        family_styles.style_slots({}, 22, v, "e309", slots)
        self.assertEqual(slots[-1006413], 8)
        self.assertEqual(slots[-1006425], 1)
        self.assertEqual(slots[-1006449], 0)
        self.assertEqual(slots[-1006524], 1)
        self.assertAlmostEqual(slots[-1006426], math.pi / 3)
        self.assertNotIn(-1006447, slots)
