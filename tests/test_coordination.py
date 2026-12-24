"""Regression cases for native coordination tables."""

import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from revit_records.decode.coordination import mappings, owners, view_modes


class CoordinationTests(unittest.TestCase):
    def test_explicit_and_inherited_visibility(self):
        a, b = bytes(range(16)), bytes(range(16, 32))
        raw = struct.pack("<I16sB16sB", 2, b, 0, a, 1)
        self.assertEqual(view_modes(raw, {a: 0, b: 99}), {0: "Visible", 99: "Hidden"})
        self.assertEqual(view_modes(raw[:-1], {a: 0, b: 99}), {})
        self.assertEqual(view_modes(raw, {a: 0}), {})

    def test_link_from_two_phases(self):
        v = bytes.fromhex("ee0effffffffc51100000000") + struct.pack(
            "<I4q", 2, 4, 678, 1, 678
        )
        phases = {1: "Existing", 4: "New"}
        self.assertEqual(
            [(r["host"], r["linked"]) for r in mappings({300: v}, phases)],
            [(4, 678), (1, 678)],
        )
        self.assertEqual(list(mappings({300: v[:-1]}, phases)), [])

    def test_owner_requires_matching_backup(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "users.dat").write_bytes(
                bytes([3]) + "Ada".encode("utf-16le") + bytes(1)
            )
            guid = bytes(range(16))
            (root / "worksetperms.dat").write_bytes(
                guid + bytes(18) + bytes.fromhex("feff")
            )
            self.assertEqual(owners(root, {guid: 0}), {0: "Ada"})
            with self.assertRaises(ValueError):
                owners(root, {bytes(16): 0})
            (root / "users.dat").write_bytes(
                bytes([3])
                + "Ada".encode("utf-16le")
                + bytes([3])
                + "Max".encode("utf-16le")
                + bytes(1)
            )
            with self.assertRaises(ValueError):
                owners(root, {guid: 0})
