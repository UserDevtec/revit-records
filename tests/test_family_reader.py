"""Small family formula and catalog regression cases without project data."""
from pathlib import Path
import struct
import tempfile
import unittest
from revit_records.decode.family_structure import formulas
from revit_records.reports.webgl import catalog_page


class FamilyTests(unittest.TestCase):
    def test_literal_copies(self):
        spec = "autodesk.spec.aec:length-2.0.1"
        value = struct.pack("<dI", 1, len(spec)) + spec.encode("utf-16le")
        header = bytes.fromhex("ffffffff0c0b") + bytes(16) + struct.pack("<q", 4321)
        for last, expected in [(value, "304.8 mm"), (value[:-1], None)]:
            p = {4321: {"values": [1]}}
            formulas(header + value + last, p, {})
            self.assertEqual(p[4321].get("formula"), expected)

    def test_escaped_catalog(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            (folder / "parameters.csv").write_text("type,parameter,value\nT,P,<b>\n")
            self.assertTrue(catalog_page(folder, "A&B"))
            page = (folder / "webgl.html").read_text(encoding="utf8")
            self.assertIn("A&amp;B", page)
            self.assertIn("&lt;b&gt;", page)
            self.assertIn("Family catalog only", page)
