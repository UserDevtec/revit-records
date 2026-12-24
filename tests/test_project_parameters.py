import struct
import unittest

from revit_records.decode.parameters import entries
from revit_records.decode.project_parameters import SLOTS, attach, direct, split_slots
from revit_records.decode.relations import Document


def record():
    return bytes(42) + struct.pack("<q", 21) + bytes(100)


def slot(pid, number=0, instance=False):
    return struct.pack("<IidqqiBB", 0, 0, number, -1, pid, 0, instance, 0)


class ProjectParameters(unittest.TestCase):
    def test_owner_tag_and_text_bounds(self):
        text = "Eiken vloer".encode("utf-16le")
        raw = record() + struct.pack("<qI", -1006903, len(text) // 2) + text
        self.assertEqual(direct(raw, "c80e", 21)[-1006903]["value"], "Eiken vloer")
        self.assertFalse(direct(raw, "c80e", 20))
        self.assertFalse(direct(raw, "e607", 21))
        self.assertFalse(direct(raw[:-1], "c80e", 21))

    def test_host_distance_before_id(self):
        for value in (0, -0.5, 2):
            raw = record() + struct.pack("<dq", value, -1001951)
            self.assertEqual(
                direct(raw, "3f08", 21)[-1001951]["value_mm"], 304.8 * value
            )
        self.assertFalse(direct(raw, "020f", 21))
        raw = record() + struct.pack("<dq", float("nan"), -1001951)
        self.assertFalse(direct(raw, "3f08", 21))

    def test_type_defaults_do_not_leak_into_instance_fields(self):
        raw = struct.pack("<I", 3) + slot(-1150103, 8 / 0.3048**2)
        raw += slot(-1001301, 3, True) + slot(-1001206)
        values = entries(raw, 0, SLOTS)
        custom = {"id": 29, "value": "manual"}
        owners = {8: {-1001206: {"value": "cleared"}}}
        result = split_slots(8, values + [custom], owners, True)
        self.assertEqual(result, [custom])
        self.assertEqual(set(owners[8]), {-1150103})
        self.assertEqual(owners[8][-1150103]["display"], "8 W")
        split_slots(21, values[1:], owners, False)
        self.assertEqual(owners[21][-1001301]["value_mm"], 914.4)

    def test_type_binding_and_export_once_per_owner(self):
        doc = Document(project=True)
        doc.record_tags[8] = "e607"
        doc.project_fields[8] = direct(
            record()[:42]
            + struct.pack("<q", 8)
            + bytes(100)
            + struct.pack("<qI", -1001405, 1)
            + b"A\x00",
            "e607",
            8,
        )
        items = [{"id": i, "type_id": t} for i, t in [(21, 8), (22, 8), (23, 99)]]
        exported = []
        records = attach(
            doc,
            items,
            {21, 22, 23, 8},
            lambda name, header, rows: exported.extend(rows),
        )
        self.assertEqual(len(exported), 1)
        self.assertEqual(set(records), {8})
        self.assertEqual(records[8]["type_builtin_parameters"][0]["value"], "A")
        self.assertEqual(exported[0][:3], ("type", 8, -1001405))
        self.assertEqual(items[1]["type_builtin_parameters"][0]["value"], "A")
        self.assertNotIn("builtin_parameters", items[1])
        self.assertNotIn("type_builtin_parameters", items[2])
        self.assertIsNone(Document().project_fields)
