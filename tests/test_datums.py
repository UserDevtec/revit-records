import math
import struct
import unittest
from pathlib import Path

from revit_records.decode.semantics import grid_record
from tools.gallery.build_atlas import read


class DatumTests(unittest.TestCase):
    def test_vertical_u(self):
        record = bytearray(400)
        struct.pack_into("<q", record, 44, 500)
        struct.pack_into("<I2s", record, 111, 1, b"A\0")
        record[-117:-105] = bytes.fromhex("7d9f0b000200000000000000")
        struct.pack_into("<4dB9d", record, -105, -2, -3, 10, 4, 1,
                         5, 6, 8, 0, 0, 1, 0, -1, 0)
        axis = grid_record(record, 500)
        self.assertEqual(axis["start_mm"], [1524, 2743.2, 0])
        self.assertEqual(axis["end_mm"], [1524, 609.6, 0])
        self.assertAlmostEqual(axis["length_mm"], 7 * 304.8)
        record[-73] = 0
        self.assertIsNone(grid_record(record, 500))

    def test_house(self):
        source = Path(__file__).resolve().parents[1] / "site/house.html"
        project = read(source, "info")["project"]
        axes = {r["name"]: r for r in project["grids"]}
        self.assertEqual(set(axes), set("1234ABCD"))
        self.assertEqual(len(project["levels"]), 6)
        arc = axes["D"]
        self.assertEqual(arc["mid_mm"], [6000, -3300, 0])
        self.assertEqual(arc["radius_mm"], 12750)
        self.assertTrue(math.isclose(arc["radius_mm"] * arc["sweep_rad"],
                                     arc["length_mm"], abs_tol=.001))
        self.assertGreater(len(read(source)["meshes"][str(arc["id"])][1]), 10)
