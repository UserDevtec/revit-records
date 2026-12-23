import json
import struct
import unittest
from pathlib import Path
from revit_records.decode.drafting import edge, decode, formatted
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

    def test_rich_text(self):
        text, runs = formatted(
            rb"{\rtf1\pard\ul\b D01\ulnone  head\b0  \i note\i0 \par" + b"\r\n}"
        )
        self.assertEqual(text, "D01 head note")
        self.assertEqual(runs, [5] * 3 + [1] * 5 + [0] + [2] * 4)

    def test_projected_and_locked(self):
        view = bytearray(450)
        view[:2] = bytes.fromhex("6c04")
        struct.pack_into("<I2sd", view, 249, 1, b"A\0", 0.0)
        struct.pack_into("<d", view, 389, 0.2)
        dim = bytearray(1167)
        dim[:2] = bytes.fromhex("0c0a")
        for pos, n in [(40, 2), (72, 1), (979, 12), (1029, 13)]:
            struct.pack_into("<q", dim, pos, n)
        struct.pack_into("<I6d", dim, 107, 2, 0, 0, 0, 3, 4, 0)
        for pos in (179, 255):
            struct.pack_into("<d", dim, pos, 3.0)
        dim[239] = 1
        views = decode(
            {1: view, 2: dim},
            {1: {"category_id": -2000279}, 2: {"category_id": -2000261}},
        )
        row = views[0]["items"][0]
        self.assertAlmostEqual(row["mm"], 914.4)
        self.assertTrue(row["locked"] and row["automatic"])
        self.assertEqual(row["refs"], [12, 13])

    def test_published_drawing(self):
        root = Path(__file__).resolve().parents[1] / "examples/details"
        views = json.loads(
            (root / "Details.html")
            .read_text(encoding="utf-8-sig")
            .split("<script>const views=")[1]
            .split(";\nconst $")[0]
        )
        self.assertEqual(len(views), 6)
        items = [r for v in views for r in v["items"]]
        self.assertEqual(sum(bool(r.get("automatic")) for r in items), 457)
        self.assertEqual({r["weight"] for r in items if "edge" in r}, {1, 2, 3, 5, 7})
        self.assertTrue(
            any(
                len(r.get("grids", [])) == 2 and r["grids"][0]["segments"]
                for r in items
            )
        )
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
        self.assertEqual(count, 223)
