"""Regression cases for native family associations and displayed formulas."""

from pathlib import Path
import tempfile
import unittest

from revit_records.decode.family_structure import display_formula, records
from tools.validation.family_structure import compare


class FamilyDataTests(unittest.TestCase):
    def test_formula_precision(self):
        fmt = dict(
            spec="autodesk.spec.aec:length-1.0.0",
            unit="autodesk.unit.unit:millimeters-1.0.1",
            accuracy=1,
            rounding=0,
        )
        units = dict(formats=[fmt])
        expression = 'if(Flag, 12.349 mm, Height) + "12.349 mm"'
        self.assertEqual(
            display_formula(expression, units),
            'if(Flag, 12.3 mm, Height) + "12.349 mm"',
        )
        fmt["accuracy"] = 0.01
        self.assertEqual(display_formula(expression, units), expression)

    def test_only_selected_partition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "records.csv").write_text(
                "partition,group,kind,id,payload_offset,size\n2,0,102,5,0,4\n4,0,102,5,0,4\n"
            )
            (root / "revisions.csv").write_text("id,kind,selected\n5,102,2\n")
            (root / "p2_0_102.bin").write_bytes(b"live")
            self.assertEqual(list(records(root)), [(5, b"live")])

    def test_owner_matters(self):
        def sample(owner):
            param = dict(
                id=4,
                name="Depth",
                instance=True,
                values=[],
                formula=None,
                links=[dict(owner=owner, id=-1001801)],
            )
            return dict(parameters=[param], planes=[], lines=[])

        result = compare(sample(1), sample(2))
        self.assertEqual(result["links_matched"], 0)
        self.assertEqual(result["links_extra"], 1)
