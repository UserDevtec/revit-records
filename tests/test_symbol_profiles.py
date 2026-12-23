"""Small symbol buffers exercise the offline decoder without exporting a mesh."""

import math
import struct
import unittest

from revit_records.geometry.surface import project, symbol_profiles


class SymbolProfileTests(unittest.TestCase):
    def test_paired_arcs_without_plane(self):
        data = bytearray(100)
        data[:4] = b"\x04\x00\x08\x00"
        struct.pack_into("<I", data, 8, 7)
        struct.pack_into("<IHIH", data, 86, 20, 0x87D, 21, 0x87D)
        for z in (0, 2):
            data += b"\x04\x00\x08\x01" + struct.pack(
                "<12d", 0, math.pi, 1, 0, 0, 0, 1, 0, 1, 0, 0, z
            )
        frames = {}
        symbol_profiles(data[:-1], frames)
        self.assertFalse(frames)
        symbol_profiles(data, frames)
        for x, y in zip(project(frames[7], (0.5, 0.5)), (0, 304.8, 304.8)):
            self.assertAlmostEqual(x, y)

    def test_revolved_cubic(self):
        data = bytearray(188)
        data[:4] = b"\x04\x00\x08\x00"
        struct.pack_into("<I", data, 8, 3)
        struct.pack_into("<3dIH", data, 86 + 72, 0, 0, 1, 11, 0x8AB)
        data += b"\x04\x00\x08\x01" + struct.pack(
            "<2dBI14d", 0, 2, 0, 2, 0, 1, 0, 0, 1, 0, 1, 2, 1, 0, 2, -1, 0, 1
        )
        frames = {3: ((0, 0, 0), (1, 0, 0), (0, 1, 0), None)}
        symbol_profiles(data, frames)
        for x, y in zip(project(frames[3], (math.pi / 2, 1)), (0, 457.2, 304.8)):
            self.assertAlmostEqual(x, y)
