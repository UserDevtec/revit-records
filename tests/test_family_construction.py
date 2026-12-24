"""Synthetic family records. No Revit installation or proprietary fixtures."""

import json
from pathlib import Path
import struct
import tempfile
import unittest
from uuid import UUID
from zipfile import ZipFile

from revit_records.decode.family_structure import (
    combination,
    section_loops,
    dimension,
    linear_array,
    nested_placements,
    formulas,
    records,
    resolve_values,
)
from revit_records.decode.parameters import definition, entries
from tools.family_library import build
from tools.validation.family_structure import compare


def text(s):
    b = s.encode("utf-16le")
    return struct.pack("<I", len(b) // 2) + b


def dimension_record():
    v = bytearray(1350)
    v[:2] = bytes.fromhex("0c0a")
    h = 40
    struct.pack_into("<q", v, h, 75)
    struct.pack_into("<qqq", v, h + 16, 11, -1, 25)
    struct.pack_into("<I", v, h + 67, 3)
    for n in range(2):
        j = h + 139 + 3 * 24 + n * 148
        struct.pack_into("<q", v, j, -1)
        v[j + 12] = 2 if not n else 1
        struct.pack_into("<d", v, j + 28, 1 + n)
    struct.pack_into("<qqqI", v, 610, 30, -1, 0, 6)
    for n, ref in enumerate([8, 7, 8]):
        struct.pack_into("<qqq", v, 900 + n * 50, ref, -1, -1)
    return v, {30: "be00", 7: "750e", 8: "c507", 25: "8604"}


class ConstructionTests(unittest.TestCase):
    def test_nested_frames_convert_feet_and_reject_non_rigid_axes(self):
        prefix = b"\x0b\x0c" + bytes(16)
        body = struct.pack("<12dq", 0, 1, 0, -1, 0, 0, 0, 0, 1, 2, 0, -1, 41)
        record = prefix + body + b"\x3e\xe0"
        placement, = nested_placements(record)
        self.assertEqual(placement["origin"], [609.6, 0, -304.8])
        self.assertEqual(placement["basis"][0], (0, -1, 0))
        self.assertEqual(placement["id"], 41)
        self.assertFalse(list(nested_placements(record[:-1])))
        self.assertFalse(list(nested_placements(prefix + struct.pack("<d", 1) + body[8:] + b"\x3e\xe0")))

    def test_combination_requires_known_solids_and_cutters(self):
        data = bytes(111) + struct.pack("<IqIqq", 1, 21, 2, 22, 23)
        tags = dict.fromkeys((21, 22, 23), "9006")
        self.assertEqual(combination(data, tags), dict(solid=21, cutters=[22, 23]))
        self.assertIsNone(combination(data[:-1], tags))
        tags[23] = "c507"
        self.assertIsNone(combination(data, tags))

    def test_sections_require_closed_horizontal_edges(self):
        def edge(index, x, y, dx, dy):
            return struct.pack("<q", index) + bytes.fromhex("04000801") + struct.pack(
                "<8d", 0, 1, x, y, 0, dx, dy, 0
            ) + bytes(8)

        data = edge(1, 0, 0, 1, 0) + edge(2, 1, 0, 0, 1) + edge(3, 1, 1, -1, 0)
        self.assertIsNone(section_loops(data))
        loop, = section_loops(data + edge(0, 0, 1, 0, -1))
        self.assertEqual(loop[2]["at"], [304.8, 304.8])

    def test_linear_array_requires_valid_groups_and_references(self):
        data = bytearray(255)
        struct.pack_into("<q", data, 40, 9)
        struct.pack_into("<qIqIqI3q", data, 107, 10, 1, 11, 1, 12, 3, 13, 14, 15)
        tags = {
            11: "d305",
            12: "d305",
            13: "0c0a",
            14: "0c0a",
            15: "0c0a",
            16: "c507",
            17: "c507",
        }
        raw = {11: struct.pack("<IqI", 1, 16, 0), 12: struct.pack("<IqI", 1, 17, 0)}
        parameters = {10: dict(storage="Integer")}
        array = linear_array(data, 9, raw, tags, parameters)
        self.assertEqual(array["count_id"], 10)
        self.assertEqual(array["seeds"], [16, 17])
        more = bytearray(data)
        struct.pack_into("<IqqI3q", more, 127, 2, 18, 12, 3, 13, 14, 15)
        tags.update({18: "d305", 19: "c507"})
        raw[18] = struct.pack("<IqI", 1, 19, 0)
        self.assertEqual(linear_array(more, 9, raw, tags, parameters)["members"], [16, 19, 17])
        self.assertIsNone(linear_array(data[:130], 9, raw, tags, parameters))
        raw[12] = raw[11]
        self.assertIsNone(linear_array(data, 9, raw, tags, parameters))

    def test_element_targets_preserve_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "builtin_values.csv").write_text(
                "owner_id,parameter_id,value_internal\n"
                "22,-1002002,Bracket\n22,-1002001,Short\n"
            )
            (root / "materials.json").write_text('[{"id":12,"name":"Brass"}]')
            slots = [dict(value=key) for key in [12, 22, -1]]
            params = {
                1: dict(storage="ElementId", values=slots),
                2: dict(storage="Integer", values=[dict(value=22)]),
            }
            resolve_values(root, params)
            self.assertEqual(slots[0], dict(value=12, target_name="Brass"))
            self.assertEqual(
                slots[1], dict(value=22, target_family="Bracket", target_name="Short")
            )
            self.assertEqual(slots[2], dict(value=-1))
            self.assertEqual(params[2]["values"], [dict(value=22)])

    def test_family_category_and_boolean_tags(self):
        for tag, expected in (
            ("490c", "autodesk.spec:spec.bool-1.0.0"),
            ("c10b", "autodesk.revit.category.family:structConnections-1.0.0"),
        ):
            v = bytes.fromhex("500c") + bytes(111) + bytes.fromhex(tag) + bytes(5)
            v += (
                text("autodesk.parameter.group:data-1.0.0")
                + text("Control")
                + struct.pack("<q", -2009030)
            )
            self.assertEqual(definition(v)["data_type"], expected)

    def test_ordered_references_repeated_endpoints_and_spans(self):
        v, tags = dimension_record()
        d = dimension(v, 75, tags)
        self.assertEqual(d["references"], [8, 7, 8])
        self.assertEqual(d["view_id"], 25)
        self.assertEqual([p["value_mm"] for p in d["segments"]], [304.8, 609.6])
        self.assertEqual([p["locked"] for p in d["segments"]], [False, True])
        self.assertNotIn("locked", d)
        self.assertIsNone(dimension(v[:150], 75, tags))
        del tags[7]
        self.assertNotIn("references", dimension(v, 75, tags))

    def test_two_guid_representations_and_independent_flags(self):
        uid = UUID("12345678-abcd-4037-b7b7-121212121212")
        prefix = bytes.fromhex("4f0c") + bytes(111) + bytes.fromhex("c602") + bytes(4)
        group = text("autodesk.parameter.group:dimensions-1.0.0")
        for flags in range(8):
            v = bytearray(
                prefix
                + uid.bytes_le
                + bytes([(flags >> 2) & 1, (flags >> 1) & 1])
                + bytes(4)
                + group
                + text("Width")
                + text("revit.local.shared:" + uid.hex + "-3.0.0")
                + bytes(10)
                + bytes([flags & 1])
            )
            result = definition(v)
            self.assertEqual(result["guid"], str(uid))
            self.assertEqual(result["visible"], bool(flags & 1))
            self.assertEqual(result["user_modifiable"], bool(flags & 2))
            self.assertEqual(result["hide_when_empty"], bool(flags & 4))
            v[len(prefix)] ^= 1
            self.assertNotIn("guid", definition(v))

    def test_reporting_slot_and_formula_ids(self):
        data = struct.pack("<IIidqqiBB", 1, 0, 0, 0.5, -1, 80, 0, 1, 1)
        p = entries(data, 0, {80: dict(storage="Double", shared=False)})[0]
        self.assertTrue(p["reporting"])
        header = bytes.fromhex("ffffffff7002") + bytes(16) + struct.pack("<q", 910)
        root = struct.pack("<I", 1) + bytes.fromhex("ffffffff610c") * 2
        defs = {80: {"name": "A"}, 81: {"name": "AA"}}
        params = {910: {"values": [1]}}
        formulas(header + root * 2 + struct.pack("<qq", 81, 80) * 2, params, defs)
        self.assertEqual(params[910]["formula"], "AA + A")
        self.assertEqual(params[910]["inputs"], [81, 80])
        self.assertEqual(
            params[910]["calculation"], [["ref", 81], ["ref", 80], ["+", 2]]
        )
        defs[81]["name"] = "A"
        params = {910: {"values": [1]}}
        formulas(header + root * 2 + struct.pack("<4q", 81, 80, 80, 81), params, defs)
        self.assertNotIn("inputs", params[910])

    def test_archive_replay_and_safe_library_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "case"
            f.mkdir()
            (f / "records.csv").write_text(
                "partition,group,kind,id,payload_offset,size\n2,0,102,5,0,4\n"
            )
            with ZipFile(f / "raw-streams.zip", "w") as archive:
                archive.writestr("p2_0_102.bin", b"live")
            self.assertEqual(list(records(f)), [(5, b"live")])
            (f / "webgl.html").touch()
            family = dict(parameters=[], planes=[], lines=[])
            (f / "family_structure.json").write_text(json.dumps(family))
            build(root, {"case": "</script>unsafe"})
            self.assertNotIn("</script>unsafe", (root / "index.html").read_text())
            with self.assertRaises(ValueError):
                build(root, {"..": "escape"})

    def test_validation_distinguishes_unavailable_and_wrong(self):
        base = dict(parameters=[], planes=[], lines=[])
        actual = dict(base, dimensions=[dict(id=1, references=[4, 3])])
        expected = dict(
            base, dimensions=[dict(id=1, references=[3, 4], value=0, locked=None)]
        )
        report = compare(actual, expected)
        self.assertEqual(report["dimension_value_missing"], 1)
        self.assertEqual(report["dimension_references_different"], 1)
        self.assertNotIn("dimension_locked", report)
