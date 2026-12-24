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
    spherical_half,
    clipped_bend,
    taper_strip,
    grid_faces,
    strip_triangles,
)


class SurfaceTests(unittest.TestCase):
    def test_spherical_halves_share_closed_edges(self):
        from collections import Counter

        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 0, 1, math.pi / 2))

        def edge(u):
            return [(u, i * math.pi / 4) for i in range(5)]

        faces = []
        for u in (0, math.pi):
            faces.extend(spherical_half(frame, [edge(u), edge(u + math.pi)[::-1]]))
        self.assertEqual(len(faces), 20)
        self.assertTrue(all(area(f) > 0 for f in faces))

        def vertex(p):
            return tuple(round(x, 6) for x in p)

        directed = Counter(
            (vertex(a), vertex(b)) for f in faces for a, b in zip(f, f[1:] + f[:1])
        )
        for a, b in directed:
            self.assertEqual(directed[b, a], 1)
        self.assertFalse(spherical_half(frame, [edge(0), edge(math.pi / 2)]))
        self.assertFalse(spherical_half(frame, [edge(0), edge(math.pi)[:-1]]))

    def test_trimmed_tube_corner_preserves_the_split_profile(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0.05, 0))
        step = math.pi / 6
        edges = [
            [(0, i * step) for i in range(6)],
            [(0, 5 * step), (0.002, 5.5 * step), (0.003, math.pi)],
            [(1, i * step) for i in range(7)],
            [(i / 6, 0) for i in range(7)],
            [(0.003, math.pi)] + [(i / 5, math.pi) for i in range(1, 6)],
        ]
        faces = clipped_bend(frame, edges)
        self.assertTrue(faces)
        self.assertTrue(all(area(f) > 0 for f in faces))
        points = [p for f in faces for p in f]
        for e in edges:
            for p in e:
                self.assertLess(
                    min(math.dist(q, project(frame, p)) for q in points), 1e-6
                )
        self.assertFalse(clipped_bend(frame, edges[1:]))

    def test_closed_ring_even_strips(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0.05, -math.pi / 2))
        edges = [[(i * math.pi / 14, y) for i in range(15)] for y in (0, math.pi)]
        edges.extend([[(u, i * math.pi / 12) for i in range(13)] for u in (0, math.pi)])
        faces = refined_bend(frame, edges, closed=True)
        self.assertTrue(faces)
        for edge in edges:
            for point in edge:
                self.assertLess(min(math.dist(project(frame,point),p) for f in faces for p in f),1e-6)
        self.assertFalse(refined_bend(frame,edges[:3],closed=True))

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

    def test_strip_preserves_area_and_winding_with_unequal_edges(self):
        lo = [(0, 0), (0.25, 0), (0.7, 0), (1, 0)]
        hi = [(0, 1), (0.5, 1), (1, 1)]
        tris = list(strip_triangles(lo, hi))
        self.assertEqual(len(tris), len(lo) + len(hi) - 2)
        signed = [
            (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            for a, b, c in tris
        ]
        self.assertTrue(all(x < 0 for x in signed))
        self.assertAlmostEqual(sum(signed), -2)

    def test_bent_tube_keeps_the_crown_and_both_end_profiles(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0.1, -math.pi / 2))
        edges = [[(i * math.pi / 11, y) for i in range(12)] for y in (0, math.pi)]
        edges.extend([[(x, i * math.pi / 12) for i in range(13)] for x in (0, math.pi)])
        faces = refined_bend(frame, edges, tube=True)
        points = [p for face in faces for p in face]
        self.assertAlmostEqual(max(p[1] for p in points), 304.8 * 1.1)
        for e in edges:
            for uv in e:
                self.assertLess(
                    min(math.dist(p, project(frame, uv)) for p in points), 1e-8
                )

    def test_coarse_tube_preserves_every_boundary_segment(self):
        from collections import Counter

        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0.22, -math.pi / 2))
        edges = [[(i * math.pi / 5, y) for i in range(6)] for y in (0, math.pi)]
        edges.extend([[(x, i * math.pi / 12) for i in range(13)] for x in (0, math.pi)])
        faces = refined_bend(frame, edges, tube=True)
        def segment(a, b):
            return tuple(sorted(tuple(round(x, 7) for x in p) for p in (a, b)))
        counts = Counter(segment(a, b) for f in faces for a, b in zip(f, f[1:] + f[:1]))
        expected = {segment(project(frame, a), project(frame, b))
                    for e in edges for a, b in zip(e, e[1:])}
        self.assertEqual({e for e, n in counts.items() if n == 1}, expected)
        self.assertEqual(set(counts.values()), {1, 2})

    def test_thin_fillet_preserves_chords_and_side_samples(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0.025, 0))
        edges = [[(i / 8, y) for i in range(9)] for y in (0, 1)]
        edges.extend([[(x, i / 4) for i in range(5)] for x in (0, 1)])
        vertices = [p for f in refined_bend(frame, edges) for p in f]
        mid = [
            (a + b) / 2
            for a, b in zip(project(frame, (0, 0)), project(frame, (0.125, 0)))
        ]
        self.assertIn(mid, vertices)
        self.assertIn(project(frame, (1, 0.25)), vertices)
        self.assertNotIn(project(frame, (0.5, 0.25)), vertices)

    def test_sparse_loft_follows_shared_chords(self):
        u = (0.0, 1 / 3, 2 / 3, 1.0)
        v = (0.0, 0.5, 1.0)
        grid = (
            u,
            v,
            [
                (x, y, y * (1 - y), 1, 0, 0, 0, 1, 1 - 2 * y, 0, 0, 0)
                for y in v
                for x in u
            ],
        )
        edges = [[(i / 12, y) for i in range(13)] for y in (0, 1)]
        edges.extend([[(x, y) for y in v] for x in (0, 1)])
        vertices = [p for f in grid_faces(grid, edges, loft=True) for p in f]
        self.assertTrue(
            any(
                abs(p[1] - 76.2) < 1e-7 and p[0] > 0 and abs(p[2] - 57.15) < 1e-7
                for p in vertices
            )
        )
        self.assertIn([0, 76.2, 38.1], vertices)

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
