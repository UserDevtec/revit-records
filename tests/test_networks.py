"""Exercise count, order and reference checks without a Revit installation."""

import struct
import unittest
from revit_records.decode.systems import circuit_members, decode


class NetworkTests(unittest.TestCase):
    def test_connector_sequence(self):
        data = bytearray(320)
        for i in [0, 1]:
            data.extend(struct.pack("<Iq6I", 1, 100 + i, 1, 1, 2, i, 4, 1))
            data.extend(bytes.fromhex("ffffffffd10d"))
        data.extend(struct.pack("<3I", 3, 4, 5))
        self.assertEqual(circuit_members(data, {100, 101}), [100, 101])
        self.assertIsNone(circuit_members(data, {100}))
        self.assertIsNone(circuit_members(data[:-4], {100, 101}))
        self.assertIsNone(circuit_members(data[:-1], {100, 101}))
        struct.pack_into("<q", data, 324, 101)
        self.assertIsNone(circuit_members(data, {100, 101}))

    def test_zone_has_variable_length_space_table(self):
        data = bytearray(328)
        data[:2] = bytes.fromhex("e411")
        struct.pack_into("<Iqq", data, 107, 2, 43, 44)
        struct.pack_into("<q", data, 279, 90)
        headers = {i: {"category_id": -2003600} for i in (43, 44)}
        row = decode(data, -2008107, None, headers)
        self.assertEqual(row["phase_id"], 90)
        self.assertEqual(row["member_ids"], [43, 44])
        headers[44]["category_id"] = -2000011
        self.assertIsNone(decode(data, -2008107, None, headers))
        struct.pack_into("<I", data, 107, 999999)
        self.assertIsNone(decode(data, -2008107, None, headers))
