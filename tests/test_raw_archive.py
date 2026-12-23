import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from revit_records.raw_archive import RawDumps
from revit_records.reader import run


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.dumps = RawDumps(self.folder)
        self.original = {"layout.bin": b"data", "p1_0_102.bin": b"element"}
        for name, data in self.original.items():
            self.dumps.write(name, data)

    def test_roundtrip_and_scope(self):
        protected = ["building.rvt", "nested.rfa", "other.bin", "reference.json"]
        for name in protected:
            (self.folder / name).write_bytes(b"keep")
        self.dumps.archive()
        with ZipFile(self.folder / "raw-streams.zip") as archive:
            self.assertEqual({n: archive.read(n) for n in archive.namelist()}, self.original)
        for name in self.original:
            self.assertFalse((self.folder / name).exists())
        for name in protected:
            self.assertEqual((self.folder / name).read_bytes(), b"keep")

    def test_changed_dump_blocks_cleanup(self):
        (self.folder / "p1_0_102.bin").write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.dumps.archive()
        self.assertTrue((self.folder / "layout.bin").exists())

    def test_bad_archive_retains_every_dump(self):
        with patch.object(ZipFile, "write", lambda z, p, name: z.writestr(name, b"wrong")):
            with self.assertRaises(ValueError):
                self.dumps.archive()
        for name, data in self.original.items():
            self.assertEqual((self.folder / name).read_bytes(), data)

    def test_never_overwrite(self):
        with self.assertRaises(FileExistsError):
            self.dumps.write("layout.bin", b"new")
        with self.assertRaises(ValueError):
            self.dumps.write("../outside.bin", b"new")
        target = self.folder / "raw-streams.zip"
        target.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.dumps.archive()
        self.assertEqual(target.read_bytes(), b"keep")

    def test_failed_decode_never_archives(self):
        with patch("revit_records.reader._decode", side_effect=ValueError("bad")), \
                patch.object(RawDumps, "archive") as archive:
            with self.assertRaises(ValueError):
                run(Path("model.rvt"), self.folder / "new", archive_raw=True)
            archive.assert_not_called()
