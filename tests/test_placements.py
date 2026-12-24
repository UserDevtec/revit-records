import struct
import unittest
from unittest.mock import patch

from revit_records.geometry.placements import placements, resolve_placements


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.axes = (0, 1, 0, -1, 0, 0, 0, 0, 1)
        self.tags = {1: "f010", 2: "b303"}

    def record(self, height, axes=None):
        return struct.pack("<12dqii", *(axes or self.axes), 0, 0, height, 2, 0, 1)

    def test_bad_basis_class_and_truncation(self):
        data = (
            self.record(1, (1, 0, 0) * 3)
            + self.record(float("nan"))
            + self.record(1)[:-1]
        )
        self.assertEqual(list(placements(data, self.tags, "b303")), [])
        self.assertEqual(list(placements(self.record(1), self.tags, "e60f")), [])

    @patch("revit_records.geometry.placements.surface_mesh")
    def test_shared_body_on_two_levels(self, read):
        read.return_value = [[[(0, 0, 0), (1, 0, 0), (0, 1, 0)]]]
        headers = {
            1: dict(category_id=-2000946, bounds_3d_mm=[[-1, 0, 0], [0, 1, 305]])
        }
        caches = {1: self.record(0) * 2 + self.record(1), 2: b"body"}
        items = {}
        resolve_placements(caches, self.tags, headers, items)
        read.assert_called_once()
        self.assertEqual(items[1]["geometry_definition_ids"], [2, 2])
        self.assertEqual(items[1]["_faces"][1][1], (0, 1, 304.8))
        caches[1] += self.record(2)
        rejected = {}
        resolve_placements(caches, self.tags, headers, rejected)
        self.assertFalse(rejected)

    def test_member_measurement_needs_offline_child(self):
        from tools.validation.mesh_audit import assembled

        parent = dict(
            id=1, geometry_members=[dict(id=2, basis=self.axes, origin_mm=[0, 0, 100])]
        )
        reference = [
            dict(
                vertices_mm=[[0, 0, 100], [0, 1, 100], [-1, 0, 100]],
                indices=[[0, 1, 2]],
            )
        ]
        self.assertEqual(assembled(parent, {}, reference), "incomplete")
        meshes = {"2": ([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]])}
        self.assertEqual(assembled(parent, meshes, reference), "matched")
        parent["geometry_members"][0]["origin_mm"][-1] += 5
        self.assertEqual(assembled(parent, meshes, reference), "different")
