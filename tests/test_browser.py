import unittest
from pathlib import Path
from tools.gallery.build_atlas import read
from revit_records.decode.schedules import rebuild
from revit_records.decode.project_info import view
import struct


class BrowserTests(unittest.TestCase):
    def test_legend_uses_shared_view_header(self):
        from revit_records.decode.drafting import decode

        payload = bytearray(
            bytes.fromhex("7704") + bytes(128) + bytes.fromhex("ffffffffd10c")
            + struct.pack("<II", 0, 7) + "Symbols".encode("utf-16le")
            + bytes.fromhex("ffffffffd011") + bytes(270)
        )
        end = len(payload) - 276
        struct.pack_into("<d", payload, end + 134, 1 / 50)
        row, = decode({39: bytes(payload)}, {})
        self.assertEqual((row["kind"], row["name"], row["scale"]), ("Legend", "Symbols", 50))
        payload[end + 235] = 1
        self.assertEqual(decode({39: bytes(payload)}, {}), [])

    def test_title_on_sheet_and_name(self):
        def string(s):
            return struct.pack("<I", len(s)) + s.encode("utf-16le")

        payload = (
            bytes(130)
            + bytes.fromhex("ffffffffd10c")
            + string("North front")
            + string("North elevation")
            + bytes.fromhex("ffffffffd011")
            + bytes(270)
        )
        row = view(payload, "8204", 39)
        self.assertEqual(row["name"], "North elevation")
        self.assertEqual(row["sheet_title"], "North front")

    def test_hidden_sort_and_filter(self):
        s = dict(
            category=-2000011,
            itemized=True,
            fields=[
                dict(id=4, parameter=-1010106, title="Room", hidden=True),
                dict(id=3, parameter=-1001203, title="Code", hidden=False),
            ],
            sorting=[dict(field=3, order="Descending")],
            filter_count=1,
            filters=[dict(field=4, value="hall")],
        )
        items = [
            dict(id=i, kind="Wall", comments=room, mark=str(i))
            for i, room in enumerate(("Hall", "Lobby", "Hall"))
        ]
        rebuild(s, {}, items)
        self.assertEqual(s["columns"], ["Code"])
        self.assertEqual(s["rows"], [["2"], ["0"]])
        s.pop("rows")
        s["filter_count"] = 2
        rebuild(s, {}, items)
        self.assertNotIn("rows", s)

    def test_gallery(self):
        info = read(Path("examples/browser/DrawingSet.html"), "info")
        self.assertEqual(len(info["drawings"]), 6)
        for drawing in info["drawings"].values():
            self.assertIn("<svg", drawing["svg"])
            self.assertIn("text{fill:", drawing["svg"])
        p = read(
            Path(__file__).resolve().parents[1] / "examples/browser/DrawingSet.html",
            "info",
        )["project"]
        self.assertEqual(len(p["sheets"]), 4)
        self.assertEqual(len(p["viewports"]), 9)
        self.assertEqual(len(p["schedule_placements"]), 5)
        schedules = {r["name"]: r for r in p["schedules"]}
        self.assertEqual(set(schedules["Wall lengths"]["sheets"]), {"A-900", "A-100"})
        self.assertEqual(sum(sum(map(len, r["rows"])) for r in p["schedules"]), 47)
