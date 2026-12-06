"""Unit tests for tools/dra_disc.py (synthetic VFS2/ZP00, MIPS seed scanner,
region specs — zero copyrighted game data required).
"""

from __future__ import annotations

import struct
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import dra_disc


def _build_synthetic_vfs2(members: dict[str, bytes]) -> bytes:
    """Construct a minimal valid VFS2 archive containing /bin/<name> ZP00 members."""
    # Strings: ".", "..", "bin", then each member filename
    strings = bytearray()

    def add_str(s: str) -> int:
        off = len(strings)
        strings.extend(s.encode("ascii") + b"\x00")
        return off

    off_dot = add_str(".")
    off_dotdot = add_str("..")
    off_bin = add_str("bin")
    file_name_offs = {nm: add_str(nm) for nm in sorted(members)}

    # Build data sectors starting at sector data_base = 2
    data_base = 2
    data_sectors = bytearray()
    member_meta = {}
    cur_rel_sec = 0
    for nm in sorted(members):
        raw = members[nm]
        blob = b"ZP00" + struct.pack("<I", len(raw)) + zlib.compress(raw)
        member_meta[nm] = (cur_rel_sec, len(blob))
        padded_len = ((len(blob) + 2047) // 2048) * 2048
        data_sectors.extend(blob + b"\x00" * (padded_len - len(blob)))
        cur_rel_sec += padded_len // 2048

    # Root directory has 2 entries: self + "bin" subdir at byte offset 24
    bin_count = 2 + len(members)
    total_entries = 2 + bin_count
    toc_entries = bytearray()
    # Root[0]: self
    toc_entries.extend(struct.pack("<III", 0, 2, 0x08000000 | off_dot))
    # Root[1]: bin dir
    toc_entries.extend(struct.pack("<III", 2 * 12, bin_count, 0x08000000 | off_bin))
    # Bin[0]: "."
    toc_entries.extend(struct.pack("<III", 2 * 12, bin_count, 0x08000000 | off_dot))
    # Bin[1]: ".."
    toc_entries.extend(struct.pack("<III", 0, 2, 0x08000000 | off_dotdot))
    for nm in sorted(members):
        rel_sec, csz = member_meta[nm]
        toc_entries.extend(struct.pack("<III", rel_sec, csz, file_name_offs[nm]))

    toc_raw = bytes(toc_entries) + bytes(strings)
    toc_z = zlib.compress(toc_raw)
    assert len(toc_z) <= 2048

    hdr = struct.pack("<4sIII", b"VFS2", total_entries, data_base, len(toc_z))
    sector0 = hdr + b"\x00" * (2048 - len(hdr))
    sector1 = toc_z + b"\x00" * (2048 - len(toc_z))
    return sector0 + sector1 + bytes(data_sectors)


class TestDraDisc(unittest.TestCase):
    def test_regions_defined(self):
        self.assertEqual(dra_disc.REGIONS["jp"].game_id, "SLPS-03357")
        self.assertEqual(dra_disc.REGIONS["us"].game_id, "SLUS-01404")
        self.assertEqual(len(dra_disc.OVERLAY_NAMES), 13)

    def test_vfs2_zp00_roundtrip(self):
        payloads = {
            "movie.bin": b"\x00\x00\x00\x00" * 32,
            "title.bin": bytes(range(256)) * 8,
            "game.bin": b"DIGIMON" * 200,
        }
        avfs = _build_synthetic_vfs2(payloads)
        entries = dra_disc.parse_vfs2(avfs)
        self.assertEqual(set(entries.keys()), {"bin/movie.bin", "bin/title.bin", "bin/game.bin"})
        for nm, expected in payloads.items():
            abs_sec, csz, _ = entries[f"bin/{nm}"]
            got = dra_disc.inflate_vfs2_member(avfs, abs_sec, csz)
            self.assertEqual(got, expected)

    def test_mips_seed_scanner_jal_and_prologue(self):
        base = 0x800643E0
        # Insns:
        #   0: addiu $sp, $sp, -0x20  (0x27BDFFE0)
        #   1: sw    $ra, 0x1C($sp)   (0xAFBF001C)
        #   2: jal   0x800643F8       (0x0C0190FE)
        #   3: nop                    (0x00000000)
        #   4: jr    $ra              (0x03E00008)
        #   5: addiu $sp, $sp, 0x20   (0x27BD0020)
        #   6 (0x800643F8): jr $ra    (0x03E00008)
        #   7: nop                    (0x00000000)
        target_idx = ((base + 24) & 0x0FFFFFFF) >> 2
        jal_word = (3 << 26) | target_idx
        words = [0x27BDFFE0, 0xAFBF001C, jal_word, 0, 0x03E00008, 0x27BD0020, 0x03E00008, 0]
        img = struct.pack("<8I", *words)
        seeds = dra_disc.scan_mips_seeds(img, base)
        self.assertIn(base, seeds)
        self.assertIn(base + 24, seeds)


if __name__ == "__main__":
    unittest.main()
