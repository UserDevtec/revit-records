"""Synthetic geometry checks. No external model or API export required."""

import struct
import unittest
from revit_records.geometry.ruled import boundary, ruled_panel
from revit_records.geometry.mesh import family_mesh, wall_quantities
from revit_records.geometry.stair_profiles import outlines


class ProfileTests(unittest.TestCase):
    def test_hermite_nonuniform_knots(self):
        points = []
        for t in (0, 1, 3):
            for side in (0, 1):
                points.append((side, t, t * t, 1, 0, 0, 0, 1, 2 * t, 0, 0, 0))
        for t in (0, 0.5, 1, 1.25, 2.5, 3):
            x, y, z = boundary(points, [0, 1, 3], 1, t)
            self.assertAlmostEqual(x, 304.8)
            self.assertAlmostEqual(y, 304.8 * t)
            self.assertAlmostEqual(z, 304.8 * t * t)

    def test_truncated_records(self):
        data = bytes(180) + bytes.fromhex("01000001") + struct.pack("<I", 42)
        self.assertEqual(ruled_panel(data, [[0] * 3, [1] * 3]), [])
        self.assertEqual(outlines(bytes.fromhex("04020800")), [])

    def test_glazing_before_frame_switch(self):
        def panel(h, z=0):
            return [[(0, 0, z), (1, 0, z), (1, 0, h + z), (0, 0, h + z)]]

        row = dict(
            category="Doors",
            origin_mm=[0, 0, 0],
            basis_rows=[[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            instance_parameters=[
                dict(name="Masonry Frame", value=1),
                dict(name="Dry Wall Frame", value=0),
            ],
            _faces=[panel(1, 1), panel(4), panel(3)],
        )
        faces = family_mesh(row)
        self.assertEqual(len(faces), 2)
        self.assertEqual(max(p[2] for f in faces for p in f), 3)
        self.assertEqual(min(p[2] for p in faces[0]), 1)

    def test_parallel_sides(self):
        row = dict(
            start_mm=[0, 0, 0],
            end_mm=[609.6, 0, 0],
            width_mm=152.4,
            _faces=[
                [(0, d, 0), (609.6, d, 0), (609.6, d, 304.8), (0, d, 304.8)]
                for d in (0, 152.4)
            ],
        )
        wall_quantities(row)
        self.assertAlmostEqual(row["estimated_net_area_ft2"], 2)
        self.assertAlmostEqual(row["estimated_volume_ft3"], 1)


if __name__ == "__main__":
    unittest.main()
