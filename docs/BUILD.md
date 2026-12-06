# Building Digimon Rumble Arena Recomp

## Prerequisites

- **All platforms**: Python 3.11+, CMake 3.20+, Ninja, Git, and your own legally obtained JP (`SLPS-03357`) or US (`SLUS-01404`) disc image (`.bin/.cue`, `.iso`, or unencrypted PSX2PSP `.pbp`).
- **Windows x64**: Clang / `llvm-mingw` (UCRT x86_64) or MSYS2 `CLANG64`, plus SDL3 (optional; fetched automatically if absent).
- **Linux / Steam Deck x86-64**: `clang`, `cmake`, `ninja-build`, `python3-tk`, `libgl-dev`, `libvulkan-dev`, `glslc`.
- **Android ARM64**: Android SDK (API 29–35, build-tools), Android NDK r27–r29, JDK 17/21, `adb`.

## One-Command Desktop Build (Windows & Linux)

```bash
python3 tools/dra_fetch_framework.py
python3 tools/dra_setup.py setup --disc "/path/to/your_disc.cue"
python3 tools/dra_setup.py play
```

Or launch the graphical desktop launcher:

```bash
python3 tools/dra_launcher.py
```

## Building Android APKs

### 1. Zero-Game-Data Public Release APK

```bash
python3 tools/dra_fetch_framework.py
python3 android/build_apk.py --mode release --sdk "$ANDROID_HOME" --version v0.1.0
```

This produces `dist/DigimonRumbleArenaRecomp-v0.1.0-android-arm64.apk` containing only the launcher, `VirtualPadView`, `libdraloader.so`, and MIT OpenBIOS.

### 2. Personal ARM64 APK Built from Your Disc & Pushed via USB ADB

```bash
python3 tools/dra_setup.py phone --disc "/path/to/your_disc.cue"
```

## Running Unit Tests

```bash
python3 -m unittest discover -s tests -v
```
