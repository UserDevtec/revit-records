import struct
import unittest

from revit_records.decode.lifecycle import lifecycle, phase_catalog, worksets


def record(tag, key, tail):
    return (
        bytes.fromhex(tag) + bytes(32) + struct.pack("<Iq", 1, key) + bytes(59) + tail
    )


def text(s):
    return struct.pack("<I", len(s)) + s.encode("utf-16le")


class LifecycleTests(unittest.TestCase):
    def test_order_and_statuses(self):
        phases, filters = phase_catalog(
            {
                0: record("cc00", 0, struct.pack("<Iqq", 2, 9, 3)),
                3: record("170d", 3, text("New")),
                9: record("170d", 9, text("Old")),
                5: record(
                    "a70c",
                    5,
                    text("Test") + struct.pack("<B8I", 0, 7, 0, 0, 2, 1, 1, 0, 0),
                ),
            }
        )
        self.assertEqual(list(phases), [9, 3])
        self.assertEqual(filters[5]["existing"], "Overridden")
        self.assertEqual(filters[5]["temporary"], "Hidden")

    def test_shifted_header_and_same_phase(self):
        v = bytearray(bytes(74) + record("020f", 34, b""))
        struct.pack_into("<qq", v, 74 + 38 + 40, 19, 19)
        self.assertEqual(lifecycle(v, 34), (19, 19))
        self.assertIsNone(lifecycle(v, 35))

    def test_sparse_worksets(self):
        data = struct.pack("<HII", 0xC80, 1, 2)
        for key in [0, 205]:
            data += (
                bytes(16)
                + struct.pack("<5iB", key, 0, 0, -1, 0, 0)
                + text("Set " + str(key))
                + bytes(4)
            )
        self.assertEqual(worksets(data)[205]["name"], "Set 205")
        self.assertFalse(worksets(data[:-3]))
