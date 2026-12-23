"""Small synthetic checks for the surface decoder and comparison utilities."""
import math
import unittest

from revit_records.geometry.measure import area
from revit_records.geometry.mesh import family_mesh
from revit_records.geometry.surface import project


class SurfaceTests(unittest.TestCase):
    def test_radius_or_half_angle(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, math.pi / 6))
        cylinder = project(frame, (0, 2))
        cone = project(frame, (0, 2), cone=True)
        self.assertAlmostEqual(cylinder[0], math.pi / 6 * 304.8)
        self.assertAlmostEqual(cylinder[2], 609.6)
        self.assertAlmostEqual(cone[0], 304.8)
        self.assertAlmostEqual(cone[2], math.sqrt(3) * 304.8)

    def test_alternatives_and_separate_components(self):
        face = [(0, 0, 0), (3, 0, 0), (3, 4, 0), (0, 4, 0)]
        instance = dict(
            origin_mm=(0, 0, 0),
            basis_rows=((1, 0, 0), (0, 1, 0), (0, 0, 1)),
            bounds_3d_mm=((0, 0, 0), (3, 4, 2)),
        )
        self.assertAlmostEqual(area(face), 12)
        overlap = dict(instance, _faces=[[face], [face[::-1]]])
        self.assertEqual(len(family_mesh(overlap)), 1)
        separate = dict(instance, _faces=[[face], [[(x, y, 2) for x, y, z in face]]])
        self.assertEqual(len(family_mesh(separate)), 2)


if __name__ == "__main__":
    unittest.main()
