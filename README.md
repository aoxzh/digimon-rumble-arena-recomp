# Digimon Rumble Arena Recomp — Native Windows, Linux / Steam Deck & Android Port

<p align="center">
  <img src="tools/launcher_assets/icon.png" width="128" alt="Digimon Rumble Arena Recomp icon">
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <a href="https://github.com/aoxzh/digimon-rumble-arena-recomp/actions/workflows/ci.yml"><img src="https://github.com/aoxzh/digimon-rumble-arena-recomp/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/platforms-Windows%20%7C%20Linux%20%7C%20Steam%20Deck%20%7C%20Android-0078D4" alt="Platforms">
  <img src="https://img.shields.io/badge/editions-USA%20SLUS--01404%20%7C%20Japan%20SLPS--03357-FFA23A" alt="Editions">
  <img src="https://img.shields.io/badge/AOT%20Overlays-13%2F13%20(100%25)-22C55E" alt="13/13 Overlays">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

> **Follow the author on X: [@aoxzh](https://x.com/aoxzh)** for progress updates, previews, and new native recompilation ports.

**Play *Digimon Rumble Arena* (USA `SLUS-01404`) and *Digimon Tamers: Battle Evolution* (Japan `SLPS-03357`, デジモンテイマーズ バトルエボリューション / 数码宝贝格斗进化) natively on Windows, Linux / Steam Deck, and Android.**

The PlayStation 1 MIPS R3000A boot executable **and all 13 `A.VFS` code overlays** (`movie.bin`, `title.bin`, `game.bin`, `st00.bin`–`st09.bin`) are statically recompiled ahead-of-time into native C and compiled into x86-64 and ARM64 binaries — **no emulator, no retail BIOS, and zero copyrighted game files included**. Bring your own legally obtained disc image (`.bin/.cue`, `.iso`, or unencrypted PSX2PSP `.pbp`).

<p align="center">
  <img src="docs/images/gameplay-title.png" width="49%" alt="Digimon Rumble Arena Recomp — native pure-framebuffer capture of Title Screen">
  <img src="docs/images/gameplay-battle.png" width="49%" alt="Digimon Rumble Arena Recomp — native pure-framebuffer capture of 3D Waterfall Cavern battle (Agumon vs Patamon)">
</p>

<p align="center">
  <img src="docs/images/android-launcher.png" width="32%" alt="Android ARM64 Launcher with D-Ark icon and full video/CRT/rumble settings">
  <img src="docs/images/android-battle-crt.png" width="32%" alt="Live 3D battle on Android Vulkan with Sony Trinitron CRT filter, scanlines, and foldable VirtualPadView">
  <img src="docs/images/android-quick-settings.png" width="32%" alt="In-game Quick Settings overlay toggling CRT Filter, Scanlines, and DualShock Game Rumble live">
</p>

---

## Why This Port

| Highlight | Details |
|---|---|
| **100% Static AOT Coverage (Boot EXE + All 13 Overlays)** | Extracts and inflates all 13 `ZP00`+zlib overlays from `A.VFS` (`movie.bin`, `title.bin`, `game.bin`, `st00`–`st09`, ~726 KB) and statically links them alongside the boot EXE (`2,163` boot functions + `26,651` JP / `26,516` US overlay function identities, `0` unsupported instructions). |
| **Dual-Region Out of the Box** | Auto-detects and verifies both **USA `SLUS-01404`** (*Digimon Rumble Arena*) and **Japan `SLPS-03357`** (*Digimon Tamers: Battle Evolution*) from `.bin/.cue`, `.iso`, or unencrypted `.pbp`. |
| **Native Desktop & Android Launchers** | Gamepad-navigable desktop launcher (Windows, Linux, Steam Deck) in English / 简体中文 / 日本語 with quick Saves/Keybinds shortcuts & auto-launch + Android launcher with foldable-ready virtual controller (`VirtualPadView`, L1/R1/L2/R2, live quick settings) and USB/ADB **Send to Phone** push. |
| **Modern Enhancements, CRT & DualShock Rumble** | OpenGL & Vulkan rendering, 1x–4x internal resolution scaling, 4:3 / 16:9 / 21:9 aspect ratios, FXAA / FXAA HQ, anisotropic filtering, PGXP geometry & depth correction, **CRT / Trinitron / Composite filters + adjustable Scanlines** (native OpenGL shaders on Desktop + zero-readback `CrtOverlayView` on Android Vulkan), **DualShock vibration & Android linear-motor rumble bridge** with adjustable strength, stick deadzone, and 59.94 Hz pacing on 120 Hz+ panels. |
| **Zero Game Data / Clean Legal Posture** | The repository and CI releases ship **zero game binaries, zero generated C, zero disc images, and zero retail BIOS files**. Everything is generated locally on your device from your own copy. |

---

## Project Facts

| Fact | Value |
|---|---|
| **Game** | *Digimon Rumble Arena* (USA, `SLUS-01404`) · *Digimon Tamers: Battle Evolution* (Japan, `SLPS-03357`) |
| **Original System** | Sony PlayStation (PS1 / MIPS R3000A) |
| **Method** | Static MIPS-to-C recompilation of boot EXE + all 13 `A.VFS` overlays via [psxrecomp](https://github.com/RetroPortingToolKit/psxrecomp) |
| **Target Platforms** | Windows 10/11 x64 · Linux x86-64 (Ubuntu 22.04+ / Steam Deck) · Android 10+ ARM64 (Vulkan) |
| **Supported Disc Formats** | `.bin` + `.cue`, `.iso`, and unencrypted PSX2PSP `EBOOT.PBP` (`PSISOIMG0000`) |
| **Memory Cards** | Standard PS1 `.mcd` memory card files (`saves/card1.mcd`, `saves/card2.mcd`) |
| **Repository License** | [Apache-2.0](LICENSE) for this repository's code; see [Acknowledgements & Licensing](#acknowledgements--licensing) for `psxrecomp` |

---

## Getting Started

### Option 1 — Release Package (Desktop Launcher)

1. Download the latest archive for your platform from [GitHub Releases](https://github.com/aoxzh/digimon-rumble-arena-recomp/releases):
   - **Windows x64**: `DigimonRumbleArenaRecomp-<ver>-windows-x64.zip`
   - **Linux / Steam Deck x86-64**: `DigimonRumbleArenaRecomp-<ver>-linux-x86_64.tar.gz`
   - **Android ARM64**: `DigimonRumbleArenaRecomp-<ver>-android-arm64.apk`
2. Extract and run the launcher:
   - **Windows**: double-click `scripts/launch-windows.bat`
   - **Linux / Steam Deck**: run `./scripts/launch-linux.sh` (or `--play` for Steam Deck Game Mode)
3. Click **Setup / Build from Disc** and pick your own JP (`SLPS-03357`) or US (`SLUS-01404`) disc image (`.cue`, `.bin`, `.iso`, or `.pbp`).
4. The launcher verifies the disc SHA-1, unpacks the boot EXE + all 13 `A.VFS` overlays, compiles the native executable, and lets you click **Play Game**.

### Option 2 — Build from Source (CLI)

```bash
git clone https://github.com/aoxzh/digimon-rumble-arena-recomp.git
cd digimon-rumble-arena-recomp

# Fetch pinned psxrecomp & apply Digimon performance/platform patches
python3 tools/dra_fetch_framework.py

# Extract your JP or US disc, statically recompile Boot EXE + all 13 A.VFS overlays, and build
python3 tools/dra_setup.py setup --disc "/path/to/Digimon Rumble Arena.cue"

# Launch the game (or open the GUI launcher with `python3 tools/dra_launcher.py`)
python3 tools/dra_setup.py play
```

See [docs/BUILD.md](docs/BUILD.md) for platform prerequisites, [docs/OVERLAYS.md](docs/OVERLAYS.md) for the `A.VFS` (`VFS2`/`ZP00`) 13-overlay static AOT pipeline, and [docs/PLAYING.md](docs/PLAYING.md) for controls, Steam Deck setup, and troubleshooting.

### Android (ARM64 + Vulkan + Touch Controls)

1. Install the zero-game-data launcher APK from Releases, **or** connect your phone via USB (with USB Debugging enabled) and click **Send to Phone (Android)** inside the desktop launcher (`python3 tools/dra_setup.py phone --disc <your-disc>`).
2. The desktop helper compiles your disc's boot EXE + all 13 overlays into native ARM64 (`libDigimonRumbleArena.so`) with our Vulkan command-buffer recycling, persistent textured pass, and Cortex-A55 link optimizations, builds your personal APK locally, and installs it over ADB.
3. On Android, connect any Bluetooth/USB controller or use the built-in foldable-aware translucent touch gamepad (`VirtualPadView` — adapts cleanly to standard phones & Galaxy Z Fold inner screens, includes L1/R1/L2/R2, live CRT/Scanlines & real-time DualShock phone rumble, opacity/scale sliders, D-Pad/left-stick toggle, and auto-hides when a physical controller connects).

---

## Acknowledgements & Licensing

- **Original code in this repository** (disc/ISO9660/PBP/`A.VFS` VFS2+ZP00 extractor, 13-overlay static AOT pipeline, desktop and Android launchers, `VirtualPadView`, patch set, CI workflows, tests, and documentation) is licensed under the **[Apache License 2.0](LICENSE)**.
- **Special thanks to [`RetroPortingToolKit/psxrecomp`](https://github.com/RetroPortingToolKit/psxrecomp)** (Matthew Stanley and contributors) — this project is built on top of `psxrecomp`'s PlayStation 1 static recompiler and hardware runtime, fetched at build time and patched via `patches/psxrecomp/`. `psxrecomp` is licensed under the **PolyForm Noncommercial License 1.0.0**; compiled binaries linking `psxrecomp` remain subject to its noncommercial terms.
- **OpenBIOS** (bundled via `psxrecomp`) is licensed under the **MIT License**.
- **SDL3** is licensed under the **zlib License**.

See [NOTICE](NOTICE) and [docs/LICENSING.md](docs/LICENSING.md) for complete provenance and license details.

## Legal Notice

This is an independent, non-commercial fan project and is not affiliated with, endorsed by, or sponsored by Bandai Namco Entertainment, Toei Animation, Akiyoshi Hongo, Hudson Soft, or Sony Interactive Entertainment. *Digimon* and all related trademarks belong to their respective owners. **No game files, ROMs, disc images, or retail BIOS dumps are included or distributed here.**
