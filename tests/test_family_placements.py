import math
import struct
import unittest

from revit_records.decode.relations import Document, family_name, family_record_links
from revit_records.geometry.mesh import family_mesh
from revit_records.geometry.surface import split_cylinder_loops


class FamilyPlacements(unittest.TestCase):
    def test_group_and_view_header(self):
        for offset in (38, 40, 42):
            data = bytes(offset) + bytes.fromhex("fd0201000000")
            data += struct.pack("<5q", 104, -1, 21, 97, 82)
            self.assertEqual(family_record_links(data, 104), (97, 82))
            self.assertEqual(family_record_links(data, 103), (-1, -1))
            self.assertEqual(family_record_links(data[:-1], 104), (-1, -1))

    def test_definition_members_and_retired_placements(self):
        doc = Document()
        doc.record_tags.update({9: "de05", 10: "d305", 11: "6e04"})
        for i, owner in [(1, 9), (2, 10), (3, -1)]:
            doc.items[i] = dict(
                kind="FamilyInstance", id=i, children=[], _record_links=(owner, -1)
            )
        doc.items[4] = dict(kind="ModelLine", id=4, _record_links=(-1, 11))
        doc.headers[4] = dict(category_id=-2000051)
        rows = {r["id"]: r for r in doc.resolve(True, {1, 2, 4})}
        self.assertEqual(rows[1]["group_definition_id"], 9)
        self.assertEqual(family_mesh(rows[1]), [])
        self.assertNotIn("group_definition_id", rows[2])
        self.assertNotIn(3, rows)
        self.assertEqual(rows[4]["kind"], "DetailLine")
        self.assertEqual(rows[4]["owner_view_id"], 11)

    def test_family_name_without_directory(self):
        name = "Clamp 25"
        data = bytes(141) + struct.pack("<I", len(name)) + name.encode("utf-16le")
        data += bytes(24)
        self.assertIsNone(family_name(data))
        self.assertEqual(
            family_name(data + bytes.fromhex("ffffffffeb0701000000")), name
        )

    def test_separate_bore_sections_require_matching_seams(self):
        rims = [[(x, y) for x in (0, math.pi / 2, math.pi)] for y in (0, 1, 3, 4)]
        sides = [
            [(x, y), (x, y + 1 - 0.1 / 304.8)] for x in (0, math.pi) for y in (0, 3)
        ]
        loops = split_cylinder_loops(rims + sides)
        self.assertEqual(
            sorted([{y for x, y in loop} for loop in loops], key=min), [{0, 1}, {3, 4}]
        )
        self.assertFalse(split_cylinder_loops(rims + sides[:-1]))
        sides[0][-1] = (0, 1 - 0.11 / 304.8)
        self.assertFalse(split_cylinder_loops(rims + sides))
