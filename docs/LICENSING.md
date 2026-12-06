# Licensing & Third-Party Provenance

## Repository License (Apache-2.0)

All original source code committed to `digimon-rumble-arena-recomp` is licensed under the **[Apache License, Version 2.0](../LICENSE)** (see also [NOTICE](../NOTICE)). This includes:

- `tools/` — Disc/ISO9660/PBP/`A.VFS` (`VFS2`/`ZP00`) extractor, MIPS seed scanner, desktop launcher, setup/build orchestrator, release packager, and original procedural icon/backdrop generator
- `android/` — Android launcher, `GameActivity`, `VirtualPadView`, `loader.c`, `android_context.c`, `android_main_shim.c`, `virtual_pad_jni.c`, `gl_stubs.c`, and `build_apk.py`
- `patches/psxrecomp/` — Patch files authored for this project
- `config/`, `scripts/`, `tests/`, `.github/workflows/`, `docs/`

## Third-Party Runtime & Toolchain Dependencies

These components are **fetched at build time** (not vendored into this repository) and remain governed by their own licenses:

| Component | Source | License | Notes |
|---|---|---|---|
| **psxrecomp** | https://github.com/RetroPortingToolKit/psxrecomp (pinned fork commit `c22903d1` at `aoxzh/psxrecomp`) | **PolyForm Noncommercial License 1.0.0** | Static PS1 recompiler & hardware runtime. Compiled binaries linking `psxrecomp` must comply with PolyForm Noncommercial 1.0.0. |
| **OpenBIOS** | Bundled via `psxrecomp/bios/` | **MIT License** | Clean-room PS1 BIOS replacement; no retail Sony BIOS required or distributed. |
| **SDL3** | https://github.com/libsdl-org/SDL | **zlib License** | Cross-platform windowing, audio, input, and Android activity glue (`android/java/org/libsdl/app/`). |

## Copyrighted Game Data Policy

This repository and its GitHub Release artifacts contain **zero** copyrighted game code, **zero** generated C translated from game binaries, **zero** disc images (`.bin`, `.cue`, `.iso`, `.pbp`), and **zero** retail BIOS dumps. Users supply their own legally obtained copy of *Digimon Rumble Arena* (`SLUS-01404`) or *Digimon Tamers: Battle Evolution* (`SLPS-03357`).
