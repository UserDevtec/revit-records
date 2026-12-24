"""Synthetic reference checks for family geometry and formula records."""

import math
import struct
import unittest
from revit_records.decode.family_structure import formulas, after_constraints
from revit_records.decode.relations import independent_operands
from revit_records.geometry.surface import fit_tapers, project


class FamilyShapeTests(unittest.TestCase):
    def test_operands(self):
        cache = bytes(111) + struct.pack("<IqIqqIq", 1, 21, 2, 22, 23, 1, 23)
        self.assertEqual(independent_operands(cache), {23})
        self.assertFalse(independent_operands(cache[:-1]))
        self.assertFalse(independent_operands(cache[:-8] + struct.pack("<q", 99)))

    def test_constraints(self):
        term = struct.pack("<dqiB", 1.0, 100, -1, 0)
        row = struct.pack("<I", 2) + term * 2 + bytes(8)
        self.assertEqual(
            after_constraints(row + struct.pack("<q", 17), 0, {17: "P"}), len(row)
        )
        self.assertEqual(after_constraints(row[:-1], 0, {}), 0)

    def test_builtin_root_with_constraints_before_a_product(self):
        params = {-1001306: {"values": [0]}}
        root = bytes.fromhex("ffffffff7708") + bytes(16) + struct.pack("<q", -1001306)
        square_root = struct.pack("<II", 9, 1) + bytes.fromhex("ffffffff7002")
        row = struct.pack("<I", 2) + struct.pack("<dqiB", 1.0, 100, -1, 0) * 2 + bytes(8)
        product = struct.pack("<I", 3) + bytes.fromhex("ffffffff610c") * 2
        data = root + square_root * 2 + row + product * 2 + struct.pack("<4q", 21, 22, 21, 22)
        definitions = {21: {"name": "A"}, 22: {"name": "B"}}
        formulas(data[:-1], params, definitions)
        self.assertNotIn("calculation", params[-1001306])
        formulas(data, params, definitions)
        self.assertEqual(params[-1001306]["calculation"],
                         [["ref", 21], ["ref", 22], ["*", 2], ["sqrt", 1]])

    def test_negated_reference(self):
        params = {5678: {"values": [0]}}
        root = bytes.fromhex("ffffffff1a11") + bytes(16) + struct.pack("<q", 5678)
        unary = bytes.fromhex("01000000ffffffff610c")
        formulas(
            root + unary * 2 + struct.pack("<qq", 1234, 1234),
            params,
            {1234: {"name": "Height"}},
        )
        self.assertEqual(params[5678]["formula"], "-Height")

    def test_chamfer(self):
        def plane(z):
            return ((0, 0, z), (1, 0, 0), (0, 1, 0), None)

        frames = {1: plane(0), 2: plane(0), 3: plane(0.8)}
        seams = []
        for y, key, r in [(0, 2, 1), (1, 3, 1.6)]:
            seams.append(
                (
                    1,
                    key,
                    [(a, y, r * math.cos(a), r * math.sin(a)) for a in (0, 1, 2)],
                    0,
                )
            )
        fit_tapers(frames, seams, {1: (0, 0, 1)})
        self.assertAlmostEqual(project(frames[1], (0, 0.5))[0], 1.3 * 304.8)

    def test_reference_before_constraints(self):
        params = {5678: {"values": [0, 1]}}
        root = bytes.fromhex("ffffffff610c") + bytes(16) + struct.pack("<q", 5678)
        row = (
            struct.pack("<I", 2) + struct.pack("<dqiB", 1.0, 100, -1, 0) * 2 + bytes(8)
        )
        data = root + struct.pack("<qqq", 1234, 1234, 1234) + row
        definitions = {1234: {"name": "Height"}}
        formulas(data[:-1], params, definitions)
        self.assertNotIn("formula", params[5678])
        formulas(data, params, definitions)
        self.assertEqual(params[5678]["formula"], "Height")

    def test_symbol_visibility(self):
        from revit_records.geometry.surface import hidden_faces

        hidden = bytes.fromhex("e4c00800") + struct.pack(
            "<IIHIH", 2, 4, 0x6EF, 5, 0x6EF
        )
        visible = bytes.fromhex("04c00800") + struct.pack("<IIH", 1, 5, 0x6EF)
        self.assertEqual(hidden_faces(hidden + visible), {4})
        self.assertFalse(hidden_faces(hidden[:-1]))

    def test_hermite_grid(self):
        from revit_records.geometry.surface import hermite_point, hermite_patches, grid_faces

        # z = u*v verifies both tangent directions and the mixed derivative.
        rows = [
            (x, y, x * y, 1, 0, y, 0, 1, x, 0, 0, 1) for y in (0, 1) for x in (0, 1)
        ]
        header = (
            struct.pack("<I", 17)
            + bytes(175)
            + bytes.fromhex("01000001")
            + struct.pack("<I", 4)
        )
        buf = (
            header
            + b"".join(struct.pack("<12d", *p) for p in rows)
            + struct.pack("<IddIdd", 2, 0, 1, 2, 0, 1)
        )
        self.assertFalse(hermite_patches(buf[:-1]))
        grid = hermite_patches(buf)[17][-1]
        self.assertAlmostEqual(hermite_point(grid, 0.3, 0.7)[2], 304.8 * 0.21)
        corners = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
        edges = [corners[i : i + 2] for i in range(4)]
        self.assertEqual(len(grid_faces(grid, edges)), 1)
        self.assertFalse(grid_faces(grid, edges[:-1]))

    def test_translated_strip(self):
        from revit_records.geometry.surface import component_mesh

        frame = (
            None,
            None,
            None,
            ([(0, (0, 0, 0)), (0.5, (1, 1, 0)), (1, (2, 0, 0))], (0, 0, 3)),
        )
        corners = [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)]
        edges = [corners[i : i + 2] for i in range(4)]
        faces = component_mesh({1: frame}, {1: edges}, {})
        self.assertEqual(len(faces), 2)
        self.assertEqual(faces[0][2], [1, 1, 3])
