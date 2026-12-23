import unittest
from pathlib import Path
from tools.gallery.build_atlas import read
from revit_records.decode.schedules import rebuild
from revit_records.decode.project_info import view
import struct


class BrowserTests(unittest.TestCase):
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
