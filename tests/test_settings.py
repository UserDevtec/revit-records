"""Synthetic records for the Revit 2026 settings decoder."""

import struct
import unittest

from revit_records.decode.settings import project_units, view_settings, visibility


def text(s):
    return struct.pack("<I", len(s)) + s.encode("utf-16le")


class SettingsTests(unittest.TestCase):
    def test_format_options(self):
        raw = (
            bytes.fromhex("1e11")
            + bytes(103)
            + struct.pack("<I", 1)
            + text("autodesk.spec.aec:length-2.0.1")
            + text("")
            + text("autodesk.unit.unit:meters-1.0.0")
            + struct.pack("<di2xBxBx4I", 0.001, 0, 1, 0, 1, 1, 2, 1)
        )
        units = project_units(raw)
        self.assertEqual(units["decimal_symbol"], "Comma")
        self.assertEqual(units["grouping_symbol"], "Space")
        self.assertTrue(units["formats"][0]["zeros"])
        self.assertEqual(units["formats"][0]["accuracy"], 0.001)
        for end in range(len(raw)):
            self.assertIsNone(project_units(raw[:end]))

    def test_template_exclusion(self):
        marker = bytes.fromhex("ffffffff6d11")
        raw = bytearray(marker + struct.pack("<IIq", 0, 1, -1005150) + bytes(300))
        raw[50 + 235] = 1
        row = {}
        view_settings(raw, 22, 50, row)
        self.assertEqual(row, {"is_template": True, "excluded_parameters": [-1005150]})

    def test_projection_and_hidden(self):
        record = struct.pack(
            "<Iqqqi3sBB", 1, -2000011, 77, -1, 4, bytes.fromhex("010203"), 0, 0
        )
        raw = record + bytes(80) + struct.pack("<Iq", 1, -2000023)
        self.assertEqual(
            visibility(raw, 0),
            dict(
                hidden=[-2000023],
                overrides=[dict(id=-2000011, color="#010203", weight=4, pattern=77)],
            ),
        )
        with self.assertRaises(ValueError):
            visibility(raw[:-1], 0)

    def test_unsupported_map_is_absent(self):
        raw = (
            bytes(260)
            + bytes.fromhex("ffffffff680affffffff6c0a")
            + bytes(90)
            + bytes.fromhex("ffffffff")
        )
        row = {}
        view_settings(raw, 0, 0, row)
        self.assertNotIn("visibility", row)
