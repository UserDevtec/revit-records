import struct
import unittest
from pathlib import Path

from revit_records.decode.builtin_fields import material, appearance
from tools.gallery.build_atlas import read


class FinishTests(unittest.TestCase):
    def test_unaligned_name_before_asset(self):
        data = bytearray(82)
        data[71:73] = bytes.fromhex("9c0a")
        data += bytes.fromhex("ffffffff6401")
        data += struct.pack("<I", 5) + "Brick".encode("utf-16le")
        data += bytes(56) + struct.pack("<ff", 0.25, 0.5) + bytes(16)
        data += struct.pack("<ii", 0x445379, 128)
        name = "opaque_albedo"
        data += struct.pack("<I", len(name)) + name.encode("utf-16le")
        data += (
            bytes(8)
            + bytes.fromhex("ffffffffa501")
            + struct.pack("<4d", 0.5, 0.2, 0.1, 1)
        )
        self.assertEqual(material(data, 0)[-1140355], "Brick")
        self.assertEqual(appearance(data)["asset_rgba"], (0.5, 0.2, 0.1, 1))
        self.assertEqual(appearance(data[:-1]), {})

    def test_model_finishes(self):
        folder = Path(__file__).resolve().parents[1] / "examples/finishes"
        family = read(folder / "DetailLevels.html")
        self.assertEqual(
            [
                sum(i in r["detail_levels"] for r in family["candidates"])
                for i in [1, 2, 3]
            ],
            [2, 3, 4],
        )
        doc = read(folder / "Finishes.html")
        walls = [r for r in doc["candidates"] if r["kind"] == "Wall"]
        self.assertEqual(len(walls), 4)
        wall = next(w for w in walls if len(w["layers"]) == 3)
        self.assertEqual(wall["coarse_color"], "#285aa3")
        self.assertEqual([l["width_mm"] for l in wall["layers"]], [110, 180, 25])
        self.assertCountEqual(wall["face_material_ids"], [2799, 2801, 91, 91, 91, 91])
        for w in walls:
            self.assertEqual(
                len(w["face_material_ids"]), len(doc["meshes"][str(w["id"])][1])
            )
