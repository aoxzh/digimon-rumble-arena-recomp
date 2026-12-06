#!/usr/bin/env python3
"""Build a self-contained platform toolset (prebuilt psxrecomp-game + patched
psxrecomp runtime sources + MIT OpenBIOS + optional bundled compiler on Windows)
for CI release packages.

Zero game data is ever placed in the toolset.
Licensed under Apache-2.0.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PSX_DIR = ROOT / "third_party" / "psxrecomp"

# Pinned Windows llvm-mingw portable toolchain (optional --with-compiler)
LLVM_MINGW_URL = (
    "https://github.com/mstorsjo/llvm-mingw/releases/download/20250920/"
    "llvm-mingw-20250920-ucrt-x86_64.zip"
)


def run(cmd: list[str], env: dict | None = None) -> None:
    print("[toolset] +", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], env=env, check=True)


def stage_patched_psxrecomp(dst: Path) -> None:
    """Copy only the runtime/recompiler/bios/tools needed to build from a player's disc."""
    keep_dirs = ("runtime", "tools", "bios", "cmake", "third_party", "generated")
    keep_files = ("LICENSE", "THIRD_PARTY_ATTRIBUTION.md", "psxrecomp_cli.py")
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for rel in keep_files:
        p = PSX_DIR / rel
        if p.is_file():
            shutil.copy2(p, dst / rel)
    for rel in keep_dirs:
        src = PSX_DIR / rel
        if src.is_dir():
            shutil.copytree(
                src,
                dst / rel,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "*.pyc", ".git", "tests", "cycle_testrom",
                    "*.mcd", "*.cue", "*.iso", "*.pbp", "*.chd",
                ),
            )
    # Include only config_loader / ps1_exe_parser headers+sources used by runtime.cmake
    rc_dst = dst / "recompiler"
    for sub in ("include", "src", "lib"):
        src = PSX_DIR / "recompiler" / sub
        if src.is_dir():
            shutil.copytree(src, rc_dst / sub, ignore=shutil.ignore_patterns(".git"))


def build_recompiler(platform_tag: str, out_dir: Path, work_dir: Path) -> None:
    env = os.environ.copy()
    is_win = platform_tag.startswith("windows")
    exe_ext = ".exe" if is_win else ""

    cc = os.environ.get("CC") or shutil.which("clang") or shutil.which("gcc")
    cxx = os.environ.get("CXX") or shutil.which("clang++") or shutil.which("g++")
    if is_win and not cc:
        for cand in (
            Path(r"C:\ProgramData\mingw64\mingw64\bin"),
            Path(r"C:\msys64\clang64\bin"),
            Path(r"C:\msys64\mingw64\bin"),
        ):
            for c_nm, x_nm in (("clang.exe", "clang++.exe"), ("gcc.exe", "g++.exe")):
                if (cand / c_nm).is_file():
                    cc, cxx = str(cand / c_nm), str(cand / x_nm)
                    env["PATH"] = str(cand) + os.pathsep + env.get("PATH", "")
                    break
            if cc:
                break

    bdir = work_dir / f"recompiler-{platform_tag}"
    cmd = [
        "cmake",
        "-S", str(PSX_DIR / "recompiler"),
        "-B", str(bdir),
        "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release",
        "-DPSXRECOMP_ENABLE_CHD=OFF",
    ]
    if cc and cxx:
        cmd.extend([f"-DCMAKE_C_COMPILER={cc}", f"-DCMAKE_CXX_COMPILER={cxx}"])
    if is_win:
        cmd.append("-DCMAKE_EXE_LINKER_FLAGS=-static")

    run(cmd, env=env)
    run(["cmake", "--build", str(bdir), "--target", "psxrecomp-game", "--parallel"], env=env)

    bin_dir = out_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(bdir / f"psxrecomp-game{exe_ext}", bin_dir / f"psxrecomp-game{exe_ext}")

    # Pre-generate overlay_codegen_hash.h
    run([
        "cmake",
        f"-DOUT={PSX_DIR / 'runtime/include/overlay_codegen_hash.h'}",
        f"-DPSXRECOMP_CODEGEN_HASH_ROOT={PSX_DIR}",
        "-P", str(PSX_DIR / "runtime/hash_codegen.cmake"),
    ], env=env)


def bundle_windows_llvm_mingw(out_dir: Path, work_dir: Path) -> None:
    zpath = work_dir / "llvm-mingw.zip"
    if not zpath.is_file():
        print(f"[toolset] downloading {LLVM_MINGW_URL}", flush=True)
        urllib.request.urlretrieve(LLVM_MINGW_URL, zpath)
    extract_tmp = work_dir / "llvm-extract"
    shutil.rmtree(extract_tmp, ignore_errors=True)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(extract_tmp)
    inner = next(p for p in extract_tmp.iterdir() if p.is_dir())
    dst = out_dir / "llvm"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.move(str(inner), str(dst))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--platform", required=True, choices=("linux-x86_64", "windows-x64"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--work", type=Path, default=ROOT / "private" / "toolset-work")
    ap.add_argument("--with-llvm-mingw", action="store_true", help="Bundle portable llvm-mingw into Windows toolset")
    args = ap.parse_args()

    if not (PSX_DIR / "runtime" / "runtime.cmake").is_file():
        raise SystemExit("Run tools/dra_fetch_framework.py before building toolset.")

    args.out.mkdir(parents=True, exist_ok=True)
    args.work.mkdir(parents=True, exist_ok=True)

    build_recompiler(args.platform, args.out, args.work)
    stage_patched_psxrecomp(args.out / "psxrecomp")
    if args.platform == "windows-x64" and args.with_llvm_mingw:
        bundle_windows_llvm_mingw(args.out, args.work)

    print(f"[toolset] Ready at {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
