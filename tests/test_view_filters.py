"""Hand-built view records, independent of Revit or private documents."""

import struct
import unittest
from revit_records.decode.view_filters import (
    definition,
    definitions,
    evaluate,
    graphics_header,
)
from revit_records.decode.settings import visibility


class ViewFilters(unittest.TestCase):
    def test_string_parameter(self):
        raw = bytes.fromhex("620c") + bytes(103)
        raw += struct.pack("<I", 1) + b"A\0"
        raw += bytes.fromhex("ffffffff1008 ffffffffef05")
        raw += struct.pack("<qIqBBI", -1, 1, -2000011, 0, 0, 1)
        raw += bytes.fromhex("ffffffff2c08 ffffffff640c ffffffff2308")
        raw += struct.pack("<I", 2) + b"A\0-\0" + struct.pack("<qI", -1001203, 1)
        items = [
            dict(id=1, category_id=-2000011, mark="a-01"),
            dict(id=2, category_id=-2000032, mark="A-02"),
        ]
        self.assertEqual(definitions({55: raw}, items)[0]["matches"], [1])
        self.assertTrue(definitions({55: raw[:-1]}, items)[0]["unsupported"])

    def test_unknown_never_inverted_to_match(self):
        rule = dict(inverse=dict(parameter=-10, op="FilterStringEquals", value="Test"))
        self.assertIsNone(evaluate(rule, {}))
        yes = dict(parameter=-1001203, op="FilterStringBeginsWith", value="A")
        tree = dict(op="LogicalOrFilter", children=[rule, yes])
        self.assertTrue(evaluate(tree, dict(mark="a")))
        self.assertIsNone(evaluate(tree, dict(mark="b")))

    def test_offset_in_internal_feet(self):
        rule = dict(
            parameter=-1001108, op="FilterNumericGreater", value=2, epsilon=0.00001
        )
        self.assertTrue(evaluate(rule, dict(base_offset_mm=610)))
        self.assertFalse(evaluate(rule, dict(base_offset_mm=609.601)))

    def test_selection_and_hidden_ids_are_distinct(self):
        record = bytes.fromhex("2a0f") + bytes(103) + struct.pack("<IIqq", 0, 2, 10, 20)
        self.assertEqual(definition(5, record)["selection"], [10, 20])
        v = (
            bytes(72)
            + struct.pack("<Iq", 1, 99)
            + bytes(8)
            + struct.pack("<Iq", 1, -2000011)
        )
        g = visibility(v, 0)
        self.assertEqual(g["hidden_elements"], [99])
        self.assertEqual(g["hidden"], [-2000011])

    def test_reference_outside_shared_style_table(self):
        with self.assertRaises(ValueError):
            graphics_header(struct.pack("<IqiI", 1, 18, 3, 0), 0)
