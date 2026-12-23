import json
import struct
import unittest
from pathlib import Path
from revit_records.decode.drafting import edge, decode
from revit_records.reports.drafting import outline


class DraftingTests(unittest.TestCase):
    def test_line_interval(self):
        record = b"\x04\x00\x08\x01" + struct.pack("<8d", 1, 3, 2, 1, 0, 0, 1, 0)
        e = edge(record)
        self.assertAlmostEqual(e["a"][1], 609.6)
        self.assertAlmostEqual(e["b"][1], 1219.2)
        with self.assertRaises(ValueError):
            edge(record[:-1])

    def test_invalid_view(self):
        self.assertFalse(decode({1: b"\x6c\x04"}, {1: {"category_id": -2000279}}))

    def test_published_drawing(self):
        root = Path(__file__).resolve().parents[1] / "examples/details"
        views = json.loads(
            (root / "Details.html")
            .read_text(encoding="utf-8-sig")
            .split("<script>const views=")[1]
            .split(";\nconst $")[0]
        )
        self.assertEqual(len(views), 3)
        count = 0
        for v in views:
            rows = {r["id"]: r for r in v["items"]}
            self.assertEqual(v["scale"], 5)
            self.assertFalse(v["unsupported"])
            for r in rows.values():
                if r["kind"] == "FilledRegion":
                    self.assertTrue(outline([rows[j]["edge"] for j in r["edges"]]))
                    count += 1
                if r["kind"] == "LinearDimension":
                    self.assertTrue(set(r["refs"]) <= rows.keys())
        self.assertEqual(count, 108)
