"""Unit tests for zero-game-data release packaging safety gates."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import dra_setup


class TestReleasePackager(unittest.TestCase):
    def test_forbidden_paths_rejected(self):
        for bad in (
            "pkg/generated/SLPS_033.57_full_00.c",
            "pkg/disc/game.bin",
            "pkg/foo/EBOOT.PBP",
            "pkg/saves/card1.mcd",
        ):
            with self.assertRaises(RuntimeError):
                dra_setup._verify_clean_archive_member(bad)

    def test_openbios_allowed(self):
        dra_setup._verify_clean_archive_member("pkg/toolset/psxrecomp/bios/openbios.bin")

    def test_package_windows_zip_is_clean(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            zpath = dra_setup.package_release(out, "v0.0.1-test", "windows-x64")
            self.assertTrue(zpath.is_file())
            self.assertTrue(Path(str(zpath) + ".sha256").is_file())
            with zipfile.ZipFile(zpath) as z:
                names = z.namelist()
            self.assertTrue(any(n.endswith("/LICENSE") for n in names))
            self.assertTrue(any(n.endswith("/tools/dra_launcher.py") for n in names))
            self.assertFalse(any("/generated/" in n or n.endswith(".pbp") for n in names))


if __name__ == "__main__":
    unittest.main()
