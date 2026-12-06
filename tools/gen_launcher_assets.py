#!/usr/bin/env python3
"""Generate clean, original Digital World-inspired launcher artwork (icon.png,
icon.ico, backdrop.jpg, and Android adaptive mipmap icons).

Zero copyrighted game art is used: all pixels are procedurally rendered in pure
Python (with optional Pillow for JPEG/anti-aliased text).
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "tools" / "launcher_assets"
ANDROID_RES = ROOT / "android" / "res"


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_png_rgba(path: Path, width: int, height: int, rgba: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(data)


def write_ico_from_pngs(path: Path, png_blobs: list[tuple[int, bytes]]) -> None:
    """Write a multi-size Windows .ico embedding PNG frames."""
    path.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = []
    body = bytearray()
    for size, blob in png_blobs:
        w_byte = 0 if size >= 256 else size
        entries.append(
            struct.pack("<BBBBHHII", w_byte, w_byte, 0, 0, 1, 32, len(blob), offset)
        )
        body.extend(blob)
        offset += len(blob)
    path.write_bytes(header + b"".join(entries) + bytes(body))


def render_icon_rgba(size: int, bg_only: bool = False, fg_only: bool = False) -> bytes:
    """Original glowing Digital World cyber-ring + energy emblem icon."""
    out = bytearray(size * size * 4)
    cx = (size - 1) * 0.5
    cy = (size - 1) * 0.5
    inv = 1.0 / (size * 0.5)

    for y in range(size):
        dy = (y - cy) * inv
        for x in range(size):
            dx = (x - cx) * inv
            r = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)

            # Deep digital indigo-slate background with subtle hex/grid glow
            t = max(0.0, min(1.0, (dx * 0.35 + dy * 0.65 + 1.0) * 0.5))
            br = int(10 + 18 * (1.0 - t))
            bg = int(18 + 30 * (1.0 - t))
            bb = int(38 + 44 * (1.0 - t))

            # Subtle cyan circuit grid
            gx = abs(((dx * 4.0) % 1.0) - 0.5)
            gy = abs(((dy * 4.0) % 1.0) - 0.5)
            if (gx < 0.035 or gy < 0.035) and r < 0.96:
                br = min(255, br + 8)
                bg = min(255, bg + 26)
                bb = min(255, bb + 40)

            # Rounded square mask for standalone icon
            if not bg_only and not fg_only:
                ax, ay = abs(dx), abs(dy)
                q = math.hypot(max(ax - 0.72, 0.0), max(ay - 0.72, 0.0))
                if q > 0.24:
                    alpha = 0
                elif q > 0.21:
                    alpha = int(255 * (0.24 - q) / 0.03)
                else:
                    alpha = 255
            else:
                alpha = 255

            fr, fg, fb, fa = 0.0, 0.0, 0.0, 0.0
            if not bg_only:
                # Outer cyan-blue digital evolution ring (3 segmented arcs)
                ring_d = abs(r - 0.62)
                seg = math.sin(ang * 3.0 + 0.5)
                if ring_d < 0.095 and seg > -0.65:
                    w = max(0.0, 1.0 - ring_d / 0.095)
                    fa = max(fa, min(1.0, w * 1.4))
                    fr = 46.0 * (1.0 - w * 0.3) + 120.0 * w * 0.3
                    fg = 200.0
                    fb = 255.0

                # Inner warm amber-orange arena core ring
                inner_d = abs(r - 0.42)
                if inner_d < 0.065:
                    w = max(0.0, 1.0 - inner_d / 0.065)
                    fa = max(fa, min(1.0, w * 1.5))
                    fr, fg, fb = 255.0, 162.0 + 50.0 * w, 46.0

                # Central bold stylized diamond-crest / spark (4-point arena emblem)
                d_star = abs(dx) + abs(dy)
                d_diag = abs(dx * 0.707 - dy * 0.707) + abs(dx * 0.707 + dy * 0.707)
                if d_star < 0.28 or (d_diag < 0.24 and r < 0.25):
                    glow = max(0.0, 1.0 - r / 0.30)
                    fa = 1.0
                    fr = 255.0
                    fg = 210.0 + 45.0 * glow
                    fb = 96.0 + 130.0 * glow

                # Subtle radial halo around rings
                halo = math.exp(-((r - 0.52) ** 2) / 0.045) * 0.35
                if fg_only:
                    if fa < 0.01:
                        out_a = int(min(255, halo * 160))
                        idx = (y * size + x) * 4
                        out[idx : idx + 4] = bytes((40, 190, 255, out_a))
                        continue
                else:
                    br = min(255, int(br + 35 * halo))
                    bg = min(255, int(bg + 130 * halo))
                    bb = min(255, int(bb + 190 * halo))

            if fg_only:
                cr, cg, cb, ca = int(fr), int(fg), int(fb), int(min(255, fa * 255))
            elif bg_only:
                cr, cg, cb, ca = br, bg, bb, 255
            else:
                cr = int(br * (1.0 - fa) + fr * fa)
                cg = int(bg * (1.0 - fa) + fg * fa)
                cb = int(bb * (1.0 - fa) + fb * fa)
                ca = alpha

            idx = (y * size + x) * 4
            out[idx] = max(0, min(255, cr))
            out[idx + 1] = max(0, min(255, cg))
            out[idx + 2] = max(0, min(255, cb))
            out[idx + 3] = max(0, min(255, ca))
    return bytes(out)


def render_backdrop_rgba(width: int = 960, height: int = 540) -> bytes:
    """Original Digital World cyber-horizon backdrop for desktop & Android launchers."""
    out = bytearray(width * height * 4)
    for y in range(height):
        ny = y / float(height - 1)
        horizon = 0.62
        for x in range(width):
            nx = x / float(width - 1)
            # Base deep cyber-night gradient
            r = 8.0 + 14.0 * (1.0 - ny)
            g = 14.0 + 24.0 * (1.0 - ny)
            b = 32.0 + 46.0 * (1.0 - ny)

            # Right-side glowing Digital Evolution portal / dual-ring energy bloom
            px, py = (nx - 0.72) * (width / float(height)), (ny - 0.42)
            pr = math.hypot(px, py)
            bloom_cyan = math.exp(-(pr * pr) / 0.16)
            bloom_amber = math.exp(-((pr - 0.18) ** 2) / 0.008) * 0.75
            ring_outer = math.exp(-((pr - 0.34) ** 2) / 0.0007)
            ring_inner = math.exp(-((pr - 0.22) ** 2) / 0.0004)

            r += 24.0 * bloom_cyan + 195.0 * bloom_amber + 40.0 * ring_outer + 210.0 * ring_inner
            g += 115.0 * bloom_cyan + 105.0 * bloom_amber + 180.0 * ring_outer + 150.0 * ring_inner
            b += 175.0 * bloom_cyan + 25.0 * bloom_amber + 235.0 * ring_outer + 45.0 * ring_inner

            # Perspective cyber grid below horizon
            if ny > horizon:
                z = (ny - horizon) + 0.025
                u = (nx - 0.5) / z
                v = 0.14 / z
                gu = abs((u * 1.4) % 1.0 - 0.5)
                gv = abs((v * 1.4) % 1.0 - 0.5)
                if gu > 0.465 or gv > 0.465:
                    fade = max(0.0, min(1.0, (ny - horizon) * 3.8))
                    r += 20.0 * fade
                    g += 115.0 * fade
                    b += 165.0 * fade

            # Horizon glow bar
            h_glow = math.exp(-((ny - horizon) ** 2) / 0.0012)
            r += 42.0 * h_glow
            g += 130.0 * h_glow
            b += 190.0 * h_glow

            # Left-side subtle dark vignette so menu text is ultra-legible
            vig = 0.45 + 0.55 * min(1.0, nx / 0.48)
            idx = (y * width + x) * 4
            out[idx] = max(0, min(255, int(r * vig)))
            out[idx + 1] = max(0, min(255, int(g * vig)))
            out[idx + 2] = max(0, min(255, int(b * vig)))
            out[idx + 3] = 255
    return bytes(out)


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    # 1. Main desktop icon PNG (256x256) + multi-size ICO
    png_frames: list[tuple[int, bytes]] = []
    for sz in (32, 64, 128, 256):
        rgba = render_icon_rgba(sz)
        tmp = ASSETS_DIR / f"_icon_{sz}.png"
        write_png_rgba(tmp, sz, sz, rgba)
        png_frames.append((sz, tmp.read_bytes()))
        if sz == 256:
            (ASSETS_DIR / "icon.png").write_bytes(png_frames[-1][1])
        tmp.unlink()
    write_ico_from_pngs(ASSETS_DIR / "icon.ico", png_frames)
    print(f"wrote {ASSETS_DIR / 'icon.png'} and {ASSETS_DIR / 'icon.ico'}")

    # 2. Launcher backdrop (PNG for zero-dep Tkinter PhotoImage + optional JPG)
    bd = render_backdrop_rgba(960, 540)
    write_png_rgba(ASSETS_DIR / "backdrop.png", 960, 540, bd)
    print(f"wrote {ASSETS_DIR / 'backdrop.png'}")

    # 3. Android mipmap icons (mdpi..xxxhdpi + adaptive v26)
    densities = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, sz in densities.items():
        d = ANDROID_RES / folder
        write_png_rgba(d / "ic_launcher.png", sz, sz, render_icon_rgba(sz))
        write_png_rgba(d / "ic_launcher_round.png", sz, sz, render_icon_rgba(sz))
        write_png_rgba(d / "ic_launcher_bg.png", sz, sz, render_icon_rgba(sz, bg_only=True))
        write_png_rgba(d / "ic_launcher_fg.png", sz, sz, render_icon_rgba(sz, fg_only=True))

    anydpi = ANDROID_RES / "mipmap-anydpi-v26"
    anydpi.mkdir(parents=True, exist_ok=True)
    adaptive_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
        '    <background android:drawable="@mipmap/ic_launcher_bg" />\n'
        '    <foreground android:drawable="@mipmap/ic_launcher_fg" />\n'
        '</adaptive-icon>\n'
    )
    (anydpi / "ic_launcher.xml").write_text(adaptive_xml, encoding="utf-8")
    (anydpi / "ic_launcher_round.xml").write_text(adaptive_xml, encoding="utf-8")
    print("wrote Android mipmap icons")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
