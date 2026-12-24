"""Small synthetic checks for the surface decoder and comparison utilities."""

import math
import unittest
from unittest.mock import patch

from revit_records.geometry.measure import area
from revit_records.geometry.mesh import family_mesh
from revit_records.geometry.surface import (
    project,
    trimmed_grid,
    recover_freeform,
    apex_fan,
    trimmed_revolution,
    refined_bend,
    taper_strip,
)


class SurfaceTests(unittest.TestCase):
    def test_trimmed_grid_uses_physical_tolerance(self):
        knots = (0.0, 1.0)
        points = [(x, y, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0) for y in knots for x in knots]
        grid = knots, knots, points
        edges = [
            [(0, 0), (1, 0)],
            [(1, 0), (1, 1)],
            [(1, 1), (0, 1)],
            [(0, 1), (0, 0.00001)],
        ]
        faces = trimmed_grid(grid, edges)
        self.assertAlmostEqual(sum(map(area, faces)), 304.8**2)
        edges[-1][-1] = (0, 0.00008)
        self.assertEqual(trimmed_grid(grid, edges), [])

    @patch("revit_records.geometry.surface.surface_mesh")
    def test_freeform_recovery_requires_better_in_bounds_mesh(self, mesh):
        box = [(0, 0, 0), (100, 100, 100)]
        full = [[(0, 0, 0), (0, 100, 100), (100, 0, 100)]]
        flat = [[(0, 0, 0), (0, 100, 0), (100, 0, 0)]]
        self.assertFalse(recover_freeform(b"", full, box))
        mesh.assert_not_called()
        mesh.return_value = [flat]
        self.assertFalse(recover_freeform(b"", flat, box))
        mesh.return_value = [full]
        self.assertEqual(recover_freeform(b"", flat, box), full)
        full[0][0] = (-1, 0, 0)
        self.assertFalse(recover_freeform(b"", flat, box))

    def test_conical_tip_requires_coincident_generators(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, -1, 0, 1))
        edges = [
            [(0, 0), (0, 1)],
            [(math.pi, 1), (math.pi, 0)],
            [(0, 0), (math.pi / 2, 0), (math.pi, 0)],
        ]
        fan = apex_fan(frame, edges)
        self.assertEqual(len(fan), 2)
        self.assertEqual(fan[0][0], [0, 0, 304.8])
        edges[0][-1] = (0, 0.99)
        self.assertFalse(apex_fan(frame, edges))

    def test_spherical_trim_closes_only_at_a_pole(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 0, 1, -math.pi / 2))
        edges = [[(0, 0), (0, 1)], [(0, 1), (1, 1)], [(1, 1), (1, 0)]]
        self.assertTrue(trimmed_revolution(frame, edges))
        edges[0][0] = (0, 0.01)
        edges[2][-1] = (1, 0.01)
        self.assertFalse(trimmed_revolution(frame, edges))

    def test_trimmed_grid_pole_requires_collapsed_side(self):
        # Bilinear triangular patch P(u,v) = (u,(1-u)v,0).
        knots = (0.0, 1.0)
        points = [
            (x, (1 - x) * y, 0, 1, -y, 0, 0, 1 - x, 0, 0, -1, 0)
            for y in knots
            for x in knots
        ]
        edges = [[(0, 0), (1, 0)], [(1, 1), (0, 1)], [(0, 1), (0, 0)]]
        faces = trimmed_grid((knots, knots, points), edges)
        self.assertAlmostEqual(sum(map(area, faces)), 304.8**2 / 2)
        points[-1] = (1, 0.1, 0, *points[-1][3:])
        self.assertFalse(trimmed_grid((knots, knots, points), edges))

    def test_refined_bend_preserves_seam_points(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 2, 0.1, 0))
        edges = [[(0, y), (1, y), (2, y)] for y in (0, 1)] + [
            [(x, 0), (x, 0.5), (x, 1)] for x in (0, 2)
        ]
        faces = refined_bend(frame, edges)
        vertices = [p for f in faces for p in f]
        for edge in edges:
            for uv in edge:
                self.assertIn(project(frame, uv), vertices)
        self.assertGreater(len(faces), 8)
        self.assertFalse(refined_bend(frame, edges[:-1]))

    def test_taper_refinement_preserves_polygon_chords(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0.1, 0, 1))
        faces = list(taper_strip(frame, [(0, 0), (1, 0)], [(0, 1), (0.5, 1), (1, 1)]))
        mid = [
            (a + b) / 2 for a, b in zip(project(frame, (0, 0)), project(frame, (1, 0)))
        ]
        self.assertIn(mid, [p for f in faces for p in f])

    @patch("revit_records.geometry.surface.surface_mesh")
    def test_sampled_bounds_require_complete_patch_set(self, mesh):
        box = [(0, 0, 0), (100, 100, 100)]
        faces = [[(-1, 0, 0), (0, 100, 100), (100, 0, 100)]]

        def resolve(*args, patch_counts, **kwargs):
            patch_counts.update(
                decoded_frames=2, rendered_patches=count, _trim_limits=limits
            )
            return [faces]

        mesh.side_effect = resolve
        limits = [0, 100, 0, 100, 0, 100]
        count = 1
        self.assertFalse(recover_freeform(b"", [], box))
        count = 2
        self.assertEqual(recover_freeform(b"", [], box), faces)
        limits[0] = -1
        self.assertFalse(recover_freeform(b"", [], box))
        limits[0] = 0
        faces[0][0] = (-3, 0, 0)
        self.assertFalse(recover_freeform(b"", [], box))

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
