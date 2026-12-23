"""Small independent checks for the system decoder and optional reference layer."""

import json
import struct
import unittest

from revit_records.decode.systems import area_surface, decode, cad_lines
from revit_records.reports.steel import overlay


class SystemsTests(unittest.TestCase):
    def test_closed_area_requires_referenced_edges(self):
        points = [[0, 0, 0], [4000, 0, 0], [4000, 3000, 0], [0, 3000, 0]]
        edges = [
            dict(id=j, start_mm=p, end_mm=points[(j + 1) % 4])
            for j, p in enumerate(points)
        ]
        row = dict(origin_mm=[500, 1000, 0])
        area_surface(row, edges, struct.pack("<qq", 1, 9))
        self.assertNotIn("area_m2", row)
        area_surface(row, edges, struct.pack("<qq", 1, 2))
        self.assertEqual(row["area_m2"], 12)

    def test_wire_and_run_lengths_are_bounded(self):
        v = b"\xdb\x0d" + bytes(226) + struct.pack("<I6d", 2, 0, 0, 0, 1, 0, 0)
        self.assertEqual(decode(v, -2008039, b"", {})["_faces"][0][1], [304.8, 0, 0])
        self.assertIsNone(decode(v[:-1], -2008039, b"", {}))
        self.assertIsNone(decode(v, -2008037, b"", {}))
        run = b"\x68\x03" + bytes(103) + struct.pack("<Iqq", 2, 41, 12)
        self.assertIsNone(decode(run, -2008149, b"", {}))
        self.assertIsNone(cad_lines(bytes(120), {}))

    def test_connection_needs_resolvable_inputs(self):
        raw = bytearray(232)
        raw[:2] = b"\x26\x10"
        struct.pack_into("<IqIq", raw, 111, 2, 7, 0xFFFFFFFF, 8)
        struct.pack_into("<q", raw, 167, 9)
        headers = {7: {}, 8: {}, 9: {"category_id": -2009030}}
        self.assertEqual(decode(raw, -2009030, b"", headers)["input_ids"], [7, 8])
        del headers[8]
        self.assertIsNone(decode(raw, -2009030, b"", headers))

    def test_reference_never_replaces_reader_mesh(self):
        item = dict(id=4, unique_id="model-a", kind="SteelPlate", category_id=-2009038)
        source = dict(
            id=4,
            uid="model-b",
            category_id=-2009038,
            parameters=[],
            geometry=[
                dict(vertices_mm=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], indices=[[0, 1, 2]])
            ],
        )
        scene = dict(candidates=[item], meshes={}, counts={})
        with self.assertRaises(ValueError):
            overlay(scene, [json.dumps(source)])
        source["uid"] = "model-a"
        self.assertEqual(overlay(scene, [json.dumps(source)]), [4])
        self.assertIn("C#", item["geometry_source"])
        with self.assertRaises(ValueError):
            overlay(scene, [json.dumps(source)])
