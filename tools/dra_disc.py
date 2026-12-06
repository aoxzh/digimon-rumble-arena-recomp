#!/usr/bin/env python3
"""Disc, PBP, ISO9660, and A.VFS (VFS2/ZP00) extractor for Digimon Rumble Arena
(USA SLUS-01404) & Digimon Tamers: Battle Evolution (Japan SLPS-03357).

Extracts:
  1. Normalized BIN + CUE disc image (converting unencrypted PSX2PSP .pbp or
     2048-byte .iso when needed).
  2. Verified boot PS-X EXE (SLPS_033.57 or SLUS_014.04) + MIPS JAL/prologue seeds.
  3. All 13 A.VFS /bin/*.bin code overlays (movie, title, game, st00..st09),
     inflated from ZP00+zlib and emitted as an AOT capture manifest consumable
     by psxrecomp's compile_overlays.py --static for 100% static native coverage.

Licensed under Apache-2.0. Contains no copyrighted game code or data.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import struct
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Dict, Iterable, List, Optional, Tuple

SECTOR_RAW = 2352
SECTOR_USER = 2048
MODE2_DATA_OFF = 24


@dataclass(frozen=True)
class RegionSpec:
    code: str                 # "jp" or "us"
    game_id: str              # "SLPS-03357" or "SLUS-01404"
    boot_exe: str             # "SLPS_033.57" or "SLUS_014.04"
    title: str
    exe_sha1: str
    load_address: int
    entry_pc: int
    text_size: int
    stack_base: int
    overlay_base: int         # movie.bin / title.bin / game.bin load VA
    stage_base: int           # st00.bin .. st09.bin load VA
    bin_name: str
    cue_name: str


REGIONS: Dict[str, RegionSpec] = {
    "jp": RegionSpec(
        code="jp",
        game_id="SLPS-03357",
        boot_exe="SLPS_033.57",
        title="Digimon Tamers: Battle Evolution (Japan)",
        exe_sha1="6db2c1b5a9fbe9f1a9ac1145fb115cdc775463fb",
        load_address=0x80010000,
        entry_pc=0x8003DD74,
        text_size=0x0010C800,
        stack_base=0x801FFFF0,
        overlay_base=0x800643E0,
        stage_base=0x800D3820,
        bin_name="DigimonTamers - Battle Evolution (Japan).bin",
        cue_name="DigimonTamers - Battle Evolution (Japan).cue",
    ),
    "us": RegionSpec(
        code="us",
        game_id="SLUS-01404",
        boot_exe="SLUS_014.04",
        title="Digimon Rumble Arena (USA)",
        exe_sha1="179a3f7ae84762f9f60dc1ba97994eb7e673582e",
        load_address=0x80010000,
        entry_pc=0x8003DD50,
        text_size=0x0010C800,
        stack_base=0x801FFFF0,
        overlay_base=0x800643C0,
        stage_base=0x800D3B00,
        bin_name="Digimon Rumble Arena (USA).bin",
        cue_name="Digimon Rumble Arena (USA).cue",
    ),
}

OVERLAY_NAMES: Tuple[str, ...] = (
    "movie.bin",
    "title.bin",
    "game.bin",
    "st00.bin",
    "st01.bin",
    "st02.bin",
    "st03.bin",
    "st04.bin",
    "st05.bin",
    "st06.bin",
    "st07.bin",
    "st08.bin",
    "st09.bin",
)


class DiscError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Sector readers (.bin / .cue / .iso / unencrypted PSX2PSP .pbp)
# ---------------------------------------------------------------------------

class SectorReader:
    sector_count: int

    def read_user_sector(self, lba: int) -> bytes:
        raise NotImplementedError

    def read_raw_sector(self, lba: int) -> bytes:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def __enter__(self) -> "SectorReader":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


def _make_mode2_raw_sector(lba: int, user2048: bytes) -> bytes:
    """Synthesize a valid 2352-byte Mode 2 Form 1 sector from 2048 user bytes."""
    if len(user2048) < SECTOR_USER:
        user2048 = user2048 + b"\x00" * (SECTOR_USER - len(user2048))
    sync = b"\x00" + b"\xff" * 10 + b"\x00"
    total = lba + 150
    m = total // (60 * 75)
    s = (total // 75) % 60
    f = total % 75
    bcd = lambda v: ((v // 10) << 4) | (v % 10)
    header = bytes([bcd(m), bcd(s), bcd(f), 0x02])
    subheader = b"\x00\x00\x08\x00\x00\x00\x08\x00"
    return sync + header + subheader + user2048[:SECTOR_USER] + b"\x00" * (SECTOR_RAW - 24 - SECTOR_USER)


class BinIsoReader(SectorReader):
    def __init__(self, path: Path):
        self.path = path
        self.f: BinaryIO = open(path, "rb")
        size = path.stat().st_size
        # Probe sector 16 for ISO9660 PVD signature b"\x01CD001"
        self.raw_2352 = False
        self.data_offset = 0
        if size >= 17 * SECTOR_RAW:
            self.f.seek(16 * SECTOR_RAW + 24)
            if self.f.read(6) == b"\x01CD001":
                self.raw_2352 = True
                self.data_offset = 24
            else:
                self.f.seek(16 * SECTOR_RAW + 16)
                if self.f.read(6) == b"\x01CD001":
                    self.raw_2352 = True
                    self.data_offset = 16
        if not self.raw_2352:
            if size >= 17 * SECTOR_USER:
                self.f.seek(16 * SECTOR_USER)
                if self.f.read(6) == b"\x01CD001":
                    self.data_offset = 0
                else:
                    self.f.close()
                    raise DiscError(f"Not a valid PS1 ISO9660 image: {path}")
            else:
                self.f.close()
                raise DiscError(f"Disc image too small: {path}")
        stride = SECTOR_RAW if self.raw_2352 else SECTOR_USER
        self.sector_count = size // stride

    def read_user_sector(self, lba: int) -> bytes:
        stride = SECTOR_RAW if self.raw_2352 else SECTOR_USER
        self.f.seek(lba * stride + self.data_offset)
        data = self.f.read(SECTOR_USER)
        return data if len(data) == SECTOR_USER else data + b"\x00" * (SECTOR_USER - len(data))

    def read_raw_sector(self, lba: int) -> bytes:
        if self.raw_2352:
            self.f.seek(lba * SECTOR_RAW)
            return self.f.read(SECTOR_RAW)
        return _make_mode2_raw_sector(lba, self.read_user_sector(lba))

    def close(self) -> None:
        self.f.close()


class PbpReader(SectorReader):
    """Unencrypted PSX2PSP EBOOT.PBP (PSISOIMG0000) reader."""

    def __init__(self, path: Path):
        self.path = path
        self.f: BinaryIO = open(path, "rb")
        hdr = self.f.read(40)
        if len(hdr) < 40 or hdr[:4] != b"\x00PBP":
            self.f.close()
            raise DiscError(f"Not a PBP file: {path}")
        offs = struct.unpack("<8I", hdr[8:40])
        self.psar = offs[7]
        self.f.seek(self.psar)
        magic = self.f.read(12)
        if magic != b"PSISOIMG0000":
            self.f.close()
            raise DiscError(
                f"Unsupported PBP container ({magic!r}); only unencrypted PSISOIMG0000 "
                f"PSX2PSP PBPs or BIN/CUE/ISO images are supported."
            )
        self.f.seek(self.psar + 0x4000)
        self.index: List[Tuple[int, int]] = []
        while True:
            rec = self.f.read(32)
            if len(rec) < 32:
                break
            off, sz = struct.unpack("<II", rec[:8])
            if sz == 0:
                break
            self.index.append((off, sz))
        if not self.index:
            self.f.close()
            raise DiscError(f"Empty PSISOIMG block index in {path}")
        self.sector_count = len(self.index) * 16
        self._blk_id = -1
        self._blk_raw = b""
        # Verify unencrypted (not PGD-encrypted PSN store PBP)
        try:
            pvd = self.read_user_sector(16)
        except Exception as exc:
            self.f.close()
            raise DiscError(f"Failed to read PBP block (encrypted PSN PBP?): {exc}") from exc
        if pvd[:6] != b"\x01CD001":
            self.f.close()
            raise DiscError(
                "PBP image appears encrypted or malformed (ISO9660 PVD not found at LBA 16)."
            )

    def _load_block(self, blk: int) -> bytes:
        if blk != self._blk_id:
            off, sz = self.index[blk]
            self.f.seek(self.psar + 0x100000 + off)
            raw = self.f.read(sz)
            self._blk_raw = raw if sz == 16 * SECTOR_RAW else zlib.decompress(raw, -15)
            self._blk_id = blk
        return self._blk_raw

    def read_raw_sector(self, lba: int) -> bytes:
        blk = lba // 16
        sub = lba % 16
        buf = self._load_block(blk)
        return buf[sub * SECTOR_RAW : (sub + 1) * SECTOR_RAW]

    def read_user_sector(self, lba: int) -> bytes:
        raw = self.read_raw_sector(lba)
        return raw[MODE2_DATA_OFF : MODE2_DATA_OFF + SECTOR_USER]

    def close(self) -> None:
        self.f.close()


def resolve_disc_input(input_path: Path) -> Path:
    """Resolve a .cue file to its referenced Track 01 .bin, or return the input directly."""
    p = input_path.resolve()
    if not p.is_file():
        raise DiscError(f"Disc file not found: {p}")
    if p.suffix.lower() == ".cue":
        text = p.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            s = line.strip()
            if s.upper().startswith("FILE "):
                if '"' in s:
                    fname = s.split('"', 2)[1]
                else:
                    fname = s.split()[1]
                cand = p.parent / fname
                if cand.is_file():
                    return cand
        raise DiscError(f"CUE sheet references no existing BIN file: {p}")
    return p


def open_disc(input_path: Path) -> SectorReader:
    p = resolve_disc_input(input_path)
    with open(p, "rb") as f:
        head = f.read(4)
    if head == b"\x00PBP":
        return PbpReader(p)
    return BinIsoReader(p)


# ---------------------------------------------------------------------------
# ISO9660 & A.VFS (VFS2 + ZP00) parsers
# ---------------------------------------------------------------------------

def list_iso_root(reader: SectorReader) -> Dict[str, Tuple[int, int]]:
    pvd = reader.read_user_sector(16)
    if pvd[:6] != b"\x01CD001":
        raise DiscError("Invalid ISO9660 Primary Volume Descriptor at LBA 16")
    root_lba = struct.unpack("<I", pvd[158:162])[0]
    root_sz = struct.unpack("<I", pvd[166:170])[0]
    sectors = (root_sz + SECTOR_USER - 1) // SECTOR_USER
    data = b"".join(reader.read_user_sector(root_lba + i) for i in range(sectors))
    files: Dict[str, Tuple[int, int]] = {}
    pos = 0
    while pos < root_sz:
        rl = data[pos]
        if rl == 0:
            pos = ((pos // SECTOR_USER) + 1) * SECTOR_USER
            continue
        lba = struct.unpack("<I", data[pos + 2 : pos + 6])[0]
        sz = struct.unpack("<I", data[pos + 10 : pos + 14])[0]
        nl = data[pos + 32]
        name = data[pos + 33 : pos + 33 + nl].decode("ascii", "ignore").split(";")[0]
        if name and name not in ("\x00", "\x01"):
            files[name.upper()] = (lba, sz)
        pos += rl
    return files


def read_iso_file(reader: SectorReader, lba: int, size: int) -> bytes:
    sectors = (size + SECTOR_USER - 1) // SECTOR_USER
    chunks = [reader.read_user_sector(lba + i) for i in range(sectors)]
    return b"".join(chunks)[:size]


def parse_vfs2(avfs_bytes: bytes) -> Dict[str, Tuple[int, int, int]]:
    """Parse A.VFS (VFS2 header + zlib TOC) -> {path: (abs_sector, comp_size, data_base_sector)}."""
    if len(avfs_bytes) < 0x800 or avfs_bytes[:4] != b"VFS2":
        raise DiscError("A.VFS is missing the VFS2 magic header")
    _magic, fcount, data_base_sec, toc_zlen = struct.unpack("<4sIII", avfs_bytes[:16])
    toc = zlib.decompress(avfs_bytes[0x800 : 0x800 + toc_zlen])
    str_base = fcount * 12

    def get_name(off: int) -> str:
        end = toc.index(b"\x00", str_base + off)
        return toc[str_base + off : end].decode("ascii")

    entries: Dict[str, Tuple[int, int, int]] = {}

    def walk(byte_off: int, count: int, prefix: str) -> None:
        for i in range(count):
            eo = byte_off + i * 12
            a, b, c = struct.unpack("<III", toc[eo : eo + 12])
            is_dir = (c & 0x08000000) != 0
            name = get_name(c & 0x07FFFFFF)
            if name in (".", "..", ""):
                continue
            path = f"{prefix}/{name}" if prefix else name
            if is_dir:
                walk(a, b, path)
            else:
                entries[path] = (a + data_base_sec, b, data_base_sec)

    root_a, root_b, _ = struct.unpack("<III", toc[:12])
    walk(root_a, root_b, "")
    return entries


def inflate_vfs2_member(avfs_bytes: bytes, abs_sector: int, comp_size: int) -> bytes:
    start = abs_sector * SECTOR_USER
    blob = avfs_bytes[start : start + comp_size]
    if len(blob) >= 8 and blob[:4] == b"ZP00":
        expected_size = struct.unpack("<I", blob[4:8])[0]
        raw = zlib.decompress(blob[8:])
        if len(raw) != expected_size:
            raise DiscError(
                f"ZP00 inflated size mismatch: expected {expected_size}, got {len(raw)}"
            )
        return raw
    return blob


# ---------------------------------------------------------------------------
# MIPS R3000A seed discovery (JAL targets + stack-frame prologues)
# ---------------------------------------------------------------------------

def scan_mips_seeds(
    image: bytes,
    load_addr: int,
    extra_entries: Iterable[int] = (),
    include_prologues: bool = True,
) -> List[int]:
    """Discover callable MIPS function entry points within [load_addr, load_addr+len(image)).

    Combines:
      1. Direct JAL (opcode 3) targets landing inside the image.
      2. Canonical GCC 2.95.2 PSX stack-frame prologues (`addiu $sp, $sp, -N`
         followed within 6 instructions by `sw $ra, off($sp)`).
      3. Any explicit entry PCs (e.g., PS-X EXE entry_pc).
    """
    end_addr = load_addr + len(image)
    n_words = len(image) // 4
    words = struct.unpack(f"<{n_words}I", image[: n_words * 4])

    seeds = set()
    for pc in extra_entries:
        if load_addr <= pc < end_addr and (pc & 3) == 0:
            seeds.add(pc)

    for i, w in enumerate(words):
        op = (w >> 26) & 0x3F
        # JAL (opcode 3)
        if op == 3:
            pc = load_addr + i * 4
            target = (pc & 0xF0000000) | ((w & 0x03FFFFFF) << 2)
            if load_addr <= target < end_addr:
                seeds.add(target)

        # Stack-frame prologue: addiu $sp, $sp, -imm (0x27BDxxxx with imm >= 0x8000)
        if include_prologues and (w & 0xFFFF0000) == 0x27BD0000:
            imm = w & 0xFFFF
            if imm >= 0x8000 and (0x10000 - imm) <= 0x2000:
                # Confirm sw $ra, off($sp) (0xAFBFxxxx) within next 8 instructions
                has_ra_save = False
                for j in range(1, min(9, n_words - i)):
                    nw = words[i + j]
                    if (nw & 0xFFFF0000) == 0xAFBF0000:
                        has_ra_save = True
                        break
                    # Stop if we hit a return or another stack alloc
                    if nw == 0x03E00008:  # jr $ra
                        break
                if has_ra_save:
                    seeds.add(load_addr + i * 4)

    return sorted(seeds)


def scan_cross_calls_into(
    caller_image: bytes,
    caller_load_addr: int,
    target_load_addr: int,
    target_size: int,
) -> List[int]:
    """Find direct JAL calls from caller_image into [target_load_addr, target_load_addr+target_size)."""
    end_addr = target_load_addr + target_size
    n_words = len(caller_image) // 4
    words = struct.unpack(f"<{n_words}I", caller_image[: n_words * 4])
    found = set()
    for i, w in enumerate(words):
        if ((w >> 26) & 0x3F) == 3:
            pc = caller_load_addr + i * 4
            target = (pc & 0xF0000000) | ((w & 0x03FFFFFF) << 2)
            if target_load_addr <= target < end_addr:
                found.add(target)
    return sorted(found)


def scan_pointer_table_entries(image: bytes, load_addr: int) -> List[int]:
    """Find aligned KSEG0 pointers stored in rodata/data that point to valid prologues
    or instruction-aligned code inside the same overlay (e.g. stage/fighter dispatch tables)."""
    end_addr = load_addr + len(image)
    n_words = len(image) // 4
    words = struct.unpack(f"<{n_words}I", image[: n_words * 4])

    # Identify instruction addresses that look like plausible function starts
    # (either stack-allocating or immediately after a jr $ra + delay slot)
    after_ret = set()
    for i in range(n_words - 2):
        if words[i] == 0x03E00008:  # jr $ra
            nxt = i + 2
            while nxt < n_words and words[nxt] == 0:
                nxt += 1
            if nxt < n_words:
                after_ret.add(load_addr + nxt * 4)

    found = set()
    for w in words:
        if load_addr <= w < end_addr and (w & 3) == 0:
            idx = (w - load_addr) // 4
            tw = words[idx]
            # Accept if target is a stack prologue or immediately follows a jr $ra
            if (tw & 0xFFFF0000) == 0x27BD0000 and (tw & 0xFFFF) >= 0x8000:
                found.add(w)
            elif w in after_ret and tw != 0:
                found.add(w)
    return sorted(found)


# ---------------------------------------------------------------------------
# High-level disc probe & extraction
# ---------------------------------------------------------------------------

@dataclass
class DiscProbeResult:
    region: RegionSpec
    source_path: Path
    source_kind: str          # "bin", "iso", "pbp"
    exe_sha1: str
    overlay_count: int
    overlay_total_bytes: int
    overlays: Dict[str, Tuple[int, int, str]] = field(default_factory=dict)  # name -> (load_addr, size, sha1)


def probe_disc(input_path: Path) -> DiscProbeResult:
    resolved = resolve_disc_input(input_path)
    with open_disc(input_path) as reader:
        kind = "pbp" if isinstance(reader, PbpReader) else ("bin" if reader.raw_2352 else "iso")
        files = list_iso_root(reader)
        region: Optional[RegionSpec] = None
        for spec in REGIONS.values():
            if spec.boot_exe in files:
                region = spec
                break
        if region is None:
            raise DiscError(
                f"Unrecognized PlayStation disc (found {', '.join(sorted(files))}). "
                f"Expected Digimon Rumble Arena (SLUS_014.04) or Digimon Tamers: Battle Evolution (SLPS_033.57)."
            )
        exe_bytes = read_iso_file(reader, *files[region.boot_exe])
        exe_sha1 = hashlib.sha1(exe_bytes).hexdigest()
        if exe_sha1 != region.exe_sha1:
            raise DiscError(
                f"{region.boot_exe} SHA-1 mismatch: got {exe_sha1}, expected {region.exe_sha1}. "
                f"Please use an unmodified original disc dump."
            )
        if "A.VFS" not in files:
            raise DiscError("Disc is missing A.VFS archive")
        avfs = read_iso_file(reader, *files["A.VFS"])
        vfs = parse_vfs2(avfs)

        overlays: Dict[str, Tuple[int, int, str]] = {}
        total = 0
        for name in OVERLAY_NAMES:
            key = f"bin/{name}"
            if key not in vfs:
                raise DiscError(f"A.VFS is missing expected overlay {key}")
            abs_sec, csz, _ = vfs[key]
            raw = inflate_vfs2_member(avfs, abs_sec, csz)
            load_addr = region.stage_base if name.startswith("st") else region.overlay_base
            overlays[name] = (load_addr, len(raw), hashlib.sha1(raw).hexdigest())
            total += len(raw)

    return DiscProbeResult(
        region=region,
        source_path=resolved,
        source_kind=kind,
        exe_sha1=exe_sha1,
        overlay_count=len(overlays),
        overlay_total_bytes=total,
        overlays=overlays,
    )


def export_normalized_bin_cue(
    input_path: Path,
    region: RegionSpec,
    disc_dir: Path,
    progress_cb=None,
) -> Tuple[Path, Path, Dict[str, object]]:
    """Ensure disc_dir contains a valid BIN + CUE (converting PBP/ISO if needed)
    and compute Track 01 digests."""
    disc_dir.mkdir(parents=True, exist_ok=True)
    bin_path = disc_dir / region.bin_name
    cue_path = disc_dir / region.cue_name
    resolved = resolve_disc_input(input_path)

    with open_disc(input_path) as reader:
        need_write = True
        if bin_path.is_file() and isinstance(reader, BinIsoReader) and reader.raw_2352:
            if bin_path.resolve() == resolved.resolve() or bin_path.stat().st_size == resolved.stat().st_size:
                need_write = False
        if need_write:
            if isinstance(reader, BinIsoReader) and reader.raw_2352:
                # Copy raw 2352-byte BIN directly
                total_bytes = resolved.stat().st_size
                copied = 0
                with open(resolved, "rb") as src, open(bin_path, "wb") as dst:
                    while True:
                        buf = src.read(4 * 1024 * 1024)
                        if not buf:
                            break
                        dst.write(buf)
                        copied += len(buf)
                        if progress_cb:
                            progress_cb("copy_disc", copied, total_bytes)
            else:
                # Convert PBP or 2048-byte ISO to raw 2352-byte Mode 2 BIN
                n_sec = reader.sector_count
                with open(bin_path, "wb") as dst:
                    for lba in range(n_sec):
                        dst.write(reader.read_raw_sector(lba))
                        if progress_cb and (lba % 2048 == 0 or lba + 1 == n_sec):
                            progress_cb("convert_disc", lba + 1, n_sec)

    cue_text = (
        f'FILE "{region.bin_name}" BINARY\n'
        f"  TRACK 01 MODE2/2352\n"
        f"    INDEX 01 00:00:00\n"
    )
    cue_path.write_text(cue_text, encoding="utf-8")

    # Compute Track 01 digests
    md5 = hashlib.md5()
    sha1 = hashlib.sha1()
    crc = 0
    size = 0
    with open(bin_path, "rb") as f:
        while True:
            buf = f.read(4 * 1024 * 1024)
            if not buf:
                break
            md5.update(buf)
            sha1.update(buf)
            crc = binascii.crc32(buf, crc)
            size += len(buf)
    digests = {
        "size": size,
        "md5": md5.hexdigest(),
        "sha1": sha1.hexdigest(),
        "crc32": f"{crc & 0xFFFFFFFF:08x}",
    }
    return bin_path, cue_path, digests


def extract_for_build(
    input_path: Path,
    work_dir: Path,
    write_bin_cue: bool = True,
    progress_cb=None,
) -> Dict[str, object]:
    """Full extraction for static recompilation:
      - Verifies disc (JP SLPS-03357 or US SLUS-01404)
      - Optionally normalizes BIN/CUE into work_dir/disc/
      - Writes boot EXE into work_dir/disc/<BOOT_EXE>
      - Writes boot EXE MIPS seeds into work_dir/seeds/exe_seeds.txt
      - Inflates all 13 A.VFS /bin/*.bin overlays into work_dir/overlays/
      - Writes compile_overlays.py --static manifest to work_dir/overlays/aot_captures.json
    """
    probe = probe_disc(input_path)
    region = probe.region

    disc_dir = work_dir / "disc"
    seeds_dir = work_dir / "seeds"
    ov_dir = work_dir / "overlays"
    for d in (disc_dir, seeds_dir, ov_dir):
        d.mkdir(parents=True, exist_ok=True)

    digests: Dict[str, object] = {}
    cue_path: Optional[Path] = None
    if write_bin_cue:
        _bin_path, cue_path, digests = export_normalized_bin_cue(
            input_path, region, disc_dir, progress_cb=progress_cb
        )

    with open_disc(input_path) as reader:
        files = list_iso_root(reader)
        exe_bytes = read_iso_file(reader, *files[region.boot_exe])
        avfs = read_iso_file(reader, *files["A.VFS"])
        vfs = parse_vfs2(avfs)

        # Write boot EXE
        exe_out = disc_dir / region.boot_exe
        exe_out.write_bytes(exe_bytes)

        # Parse PS-X EXE header (2048 bytes) + text payload
        if exe_bytes[:8] != b"PS-X EXE":
            raise DiscError(f"Invalid PS-X EXE magic in {region.boot_exe}")
        exe_text = exe_bytes[0x800:]
        exe_seeds = scan_mips_seeds(
            exe_text,
            region.load_address,
            extra_entries=[region.entry_pc],
            include_prologues=True,
        )
        seeds_file = seeds_dir / "exe_seeds.txt"
        seeds_lines = [
            f"# Auto-scanned MIPS seeds for {region.boot_exe} ({region.game_id})",
            f"# entry={region.entry_pc:#x} load={region.load_address:#x} count={len(exe_seeds)}",
        ] + [f"0x{pc:08X}" for pc in exe_seeds]
        seeds_file.write_text("\n".join(seeds_lines) + "\n", encoding="utf-8")

        # Extract all 13 A.VFS overlays and build static AOT capture records
        raw_overlays: Dict[str, Tuple[int, bytes]] = {}
        for name in OVERLAY_NAMES:
            abs_sec, csz, _ = vfs[f"bin/{name}"]
            raw = inflate_vfs2_member(avfs, abs_sec, csz)
            load_addr = region.stage_base if name.startswith("st") else region.overlay_base
            raw_overlays[name] = (load_addr, raw)
            (ov_dir / name).write_bytes(raw)

        # Cross-reference calls from boot EXE -> overlays, and from game.bin -> st00..st09
        game_addr, game_raw = raw_overlays["game.bin"]
        captures = []
        overlay_summary = []

        for name in OVERLAY_NAMES:
            load_addr, raw = raw_overlays[name]
            # Pad to 4-byte boundary for MIPS instructions
            if len(raw) % 4 != 0:
                raw_padded = raw + b"\x00" * (4 - (len(raw) % 4))
            else:
                raw_padded = raw

            seeds = set(scan_mips_seeds(raw_padded, load_addr, include_prologues=True))
            seeds.update(scan_cross_calls_into(exe_text, region.load_address, load_addr, len(raw_padded)))
            if name.startswith("st"):
                seeds.update(scan_cross_calls_into(game_raw, game_addr, load_addr, len(raw_padded)))
            seeds.update(scan_pointer_table_entries(raw_padded, load_addr))
            sorted_seeds = sorted(seeds)

            crc32_val = binascii.crc32(raw_padded) & 0xFFFFFFFF
            captures.append({
                "name": name,
                "source": f"A.VFS:/bin/{name}",
                "load_addr": f"0x{load_addr:08X}",
                "phys_addr": f"0x{load_addr & 0x1FFFFFFF:08X}",
                "size": len(raw_padded),
                "crc32": f"0x{crc32_val:08X}",
                "bytes_b64": base64.b64encode(raw_padded).decode("ascii"),
                "seeds": [f"0x{pc:08X}" for pc in sorted_seeds],
                "function_entry_pcs": [f"0x{pc:08X}" for pc in sorted_seeds],
                "static_discovery_entry_pcs": [f"0x{pc:08X}" for pc in sorted_seeds],
            })
            overlay_summary.append({
                "name": name,
                "load_addr": f"0x{load_addr:08X}",
                "size": len(raw_padded),
                "seed_count": len(sorted_seeds),
                "sha1": hashlib.sha1(raw).hexdigest(),
            })

        aot_json = ov_dir / "aot_captures.json"
        # compile_overlays.py expects a top-level JSON list of capture objects.
        aot_json.write_text(json.dumps(captures, indent=2), encoding="utf-8")

    return {
        "region": region.code,
        "game_id": region.game_id,
        "title": region.title,
        "boot_exe": region.boot_exe,
        "exe_path": str(exe_out),
        "cue_path": str(cue_path) if cue_path else "",
        "seeds_path": str(seeds_file),
        "exe_seed_count": len(exe_seeds),
        "aot_captures_path": str(aot_json),
        "overlay_count": len(overlay_summary),
        "overlay_total_seeds": sum(x["seed_count"] for x in overlay_summary),
        "overlays": overlay_summary,
        "digests": digests,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_probe = sub.add_parser("probe", help="Inspect and verify a JP or US disc image / PBP")
    p_probe.add_argument("disc", type=Path)

    p_ext = sub.add_parser("extract", help="Extract boot EXE, seeds, and all 13 A.VFS overlays")
    p_ext.add_argument("disc", type=Path)
    p_ext.add_argument("--out", type=Path, required=True)
    p_ext.add_argument("--no-bin-copy", action="store_true")

    args = ap.parse_args()
    if args.cmd == "probe":
        res = probe_disc(args.disc)
        print(f"Verified: {res.region.title} [{res.region.game_id}] ({res.source_kind})")
        print(f"  Boot EXE : {res.region.boot_exe} (SHA-1 {res.exe_sha1})")
        print(f"  Overlays : {res.overlay_count} files, {res.overlay_total_bytes:,} bytes total")
        for nm, (va, sz, h) in res.overlays.items():
            print(f"    {nm:12s} @ 0x{va:08X}  {sz:7d} B  sha1={h[:12]}")
        return 0

    if args.cmd == "extract":
        info = extract_for_build(args.disc, args.out, write_bin_cue=not args.no_bin_copy)
        print(json.dumps(info, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
