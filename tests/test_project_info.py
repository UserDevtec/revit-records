import io
import struct
import unittest
import zipfile

from revit_records.decode.project_info import decode, file_info, position


class ProjectTests(unittest.TestCase):
    def test_inverse_transform(self):
        record = (
            bytes(8)
            + struct.pack("<12d", 0, 1, 0, -1, 0, 0, 0, 0, 1, 2, -3, 4)
            + bytes(16)
        )
        self.assertEqual(
            position(record),
            {
                "East (mm)": -914.4,
                "North (mm)": -609.6,
                "Elevation (mm)": -1219.2,
                "Rotation (deg)": 90,
            },
        )
        self.assertEqual(position(record[:110]), {})
        self.assertEqual(position(bytes(200)), {})

    def test_unset_color(self):
        info = decode({}, {}, [], {1: {-1140355: "Test", -1002550: -1}})
        self.assertEqual(info["materials"], [{"id": 1, "name": "Test"}])

    def test_project_archive(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(
                "temp/info.xml",
                '<entry xmlns="urn:atom"><updated>2026</updated><feature><group><Name displayName="Project Name">Example</Name></group></feature></entry>',
            )

        class Storage:
            def exists(self, key):
                return key == "ProjectInformation"

            def openstream(self, key):
                return io.BytesIO(stream.getvalue())

        self.assertEqual(
            file_info(Storage()),
            {"file": {"Updated": "2026"}, "information": {"Project Name": "Example"}},
        )
