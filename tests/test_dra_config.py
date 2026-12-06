"""Unit tests for launcher configuration, game.toml rendering, and bug reports."""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import dra_launcher_config as cfg_mod


class TestLauncherConfig(unittest.TestCase):
    def test_load_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            c = cfg_mod.load_config(d)
            c["renderer"] = "opengl"
            c["supersample"] = 3.0
            c["aspect_ratio"] = "16:9"
            c["language"] = "zh"
            cfg_mod.save_config(c, d)
            c2 = cfg_mod.load_config(d)
            self.assertEqual(c2["renderer"], "opengl")
            self.assertEqual(c2["supersample"], 3.0)
            self.assertEqual(c2["aspect_ratio"], "16:9")
            self.assertEqual(c2["language"], "zh")

    def test_render_game_toml_both_regions(self):
        c = dict(cfg_mod.DEFAULTS, renderer="vulkan", supersample=2.0, vsync="on")
        jp = cfg_mod.render_game_toml(c, "jp", "disc/jp.cue", root=ROOT)
        us = cfg_mod.render_game_toml(c, "us", "disc/us.cue", root=ROOT)
        self.assertIn('id = "SLPS-03357"', jp)
        self.assertIn('vsync = "on"', jp)
        self.assertIn("supersample = 2.0", jp)
        self.assertIn('id = "SLUS-01404"', us)
        self.assertIn('entry_pc = "0x8003DD50"', us)

    def test_bug_report_excludes_game_files(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rt = d / "runtime"
            rt.mkdir()
            (rt / "game.toml").write_text("[game]\nname='test'\n", encoding="utf-8")
            (rt / "secret.bin").write_bytes(b"\x00" * 64)
            zpath = cfg_mod.create_bug_report(d)
            with zipfile.ZipFile(zpath) as z:
                names = z.namelist()
            self.assertIn("system_info.json", names)
            self.assertIn("runtime/game.toml", names)
            self.assertFalse(any(n.endswith(".bin") for n in names))


if __name__ == "__main__":
    unittest.main()
