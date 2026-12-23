"""Lossless cleanup limited to raw dumps produced by one reader run."""

import hashlib
import os
from pathlib import Path
import re
import stat
from zipfile import ZIP_DEFLATED, ZipFile


class RawDumps:
    def __init__(self, folder: Path):
        self.folder = folder
        self.entries = {}

    def write(self, name, data):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+\.bin", name):
            raise ValueError("Invalid dump name")
        path = self.folder / name
        with path.open("xb") as stream:
            stream.write(data)
            stream.flush()
            identity = os.fstat(stream.fileno())
        self.entries[name] = identity, hashlib.sha256(data).digest()

    def _check(self, name):
        path = self.folder / name
        identity, expected = self.entries[name]
        current = path.lstat()
        if (not stat.S_ISREG(current.st_mode) or current.st_nlink != 1
                or not os.path.samestat(identity, current)):
            raise ValueError(f"Replaced dump: {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").digest() != expected:
                raise ValueError(f"Modified dump: {name}")
        return path

    def archive(self):
        if not self.entries:
            return
        target = self.folder / "raw-streams.zip"
        with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=1) as archive:
            for name in self.entries:
                archive.write(self._check(name), name)
        # Reopen the finished archive and verify every member before unlinking any dump.
        with ZipFile(target) as archive:
            if archive.namelist() != list(self.entries):
                raise ValueError("Incomplete raw archive")
            for name, (_, expected) in self.entries.items():
                with archive.open(name) as stream:
                    if hashlib.file_digest(stream, "sha256").digest() != expected:
                        raise ValueError(f"Archive verification failed: {name}")
            for name in self.entries:
                self._check(name).unlink()
