import math
import struct
import unittest
from unittest.mock import patch

from revit_records.geometry import surface


class SymbolVariants(unittest.TestCase):
    def test_counted_active_faces_exclude_other_variants(self):
        def block(tag, face):
            return bytes.fromhex(tag + "0800") + struct.pack("<IIH", 1, face, 0x6EF)

        data = block("04c0", 9) + block("0480", 4) + block("e4c0", 2)
        self.assertEqual(surface.hidden_faces(data), {2})
        self.assertFalse(list(surface.symbol_solids(data[:13])))

        def draw(cache, *, active_faces, patch_counts, **kwargs):
            self.assertEqual(active_faces, {9})
            patch_counts["rendered_patches"] = 1
            return [["active"]]

        with patch.object(surface, "surface_mesh", draw):
            self.assertEqual(
                surface.recover_symbol(data, [["old"]]), ([["active"]], 1, 1)
            )

    def test_face_id_and_optional_prefix(self):
        data = struct.pack("<I", 1407) + bytes(57) + bytes.fromhex("040008007f050000")
        self.assertEqual(surface.frame_start(data, 0), 0)
        self.assertEqual(surface.frame_start(bytes.fromhex("7f05") + data, 0), 2)

    def test_normals_double_vertices_and_triangle_flags(self):
        data = bytes(16) + struct.pack("<I", 3) + struct.pack("<3f", 0, 0, 1) * 3
        data += struct.pack("<I9d", 3, 0, 0, 0, 1, 0, 0, 0, 1, 0)

        def mesh(index):
            return data + struct.pack("<I3HIH", 1, 0, 1, index, 1, 0x204)

        self.assertEqual(list(surface.double_meshes(mesh(2)))[0][0][1], [304.8, 0, 0])
        self.assertFalse(list(surface.double_meshes(mesh(3))))
        self.assertFalse(list(surface.double_meshes(mesh(2)[:-1])))

    def test_ellipse_axes_and_revolved_section(self):
        data = struct.pack("<13d", 0, math.pi, 1, 0, 0, 1, 0, 0, 0, 0, 1, 2, 3)
        _, _, center, a, b = surface.ellipse(data, 0)
        self.assertEqual((center, a, b), ([1, 0, 0], [2, 0, 0], [0, 0, 3]))
        self.assertIsNone(surface.ellipse(data[:-1], 0))
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1, 1, 0, 2, 0, 0, 3))
        self.assertAlmostEqual(surface.project(frame, (0, math.pi / 2))[2], 914.4)

    def test_trim_gap_must_be_small_in_model_space(self):
        frame = ((0, 0, 0), (1, 0, 0), (0, 1, 0), None)

        def closed(gap):
            edges = [[(0, 0), (1, 0)], [(1, 0), (0, 1)], [(0, 1), (gap / 304.8, 0)]]
            return surface.rings(surface.join_trim_ends(edges, frame, False))

        self.assertTrue(closed(0.03))
        self.assertFalse(closed(0.06))
