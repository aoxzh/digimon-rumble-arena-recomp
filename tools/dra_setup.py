#!/usr/bin/env python3
"""Setup, build, launch, phone-push, and release packager for Digimon Rumble Arena Recomp.

Modeled after bayo3-recomp's tools/b3_win.py:
  - setup   : verify user's JP (SLPS-03357) or US (SLUS-01404) disc (.bin/.cue/.iso/.pbp),
              extract boot EXE + all 13 A.VFS overlays, statically recompile both into C,
              and build the native executable (using bundled toolset or local toolchain).
  - play    : sync settings into game.toml and launch the native executable.
  - package : assemble zero-game-data Windows (.zip) or Linux/Steam Deck (.tar.gz) release
              archive carrying the launcher, scripts, and self-contained toolset.
  - phone   : build native arm64 APK from the player's disc on PC and install over USB ADB.
  - shortcut: create a Steam / Desktop shortcut with --play for Steam Deck Game Mode.

Licensed under Apache-2.0. Never packages copyrighted game data, disc images, or generated C.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from dra_disc import REGIONS, DiscError, extract_for_build, probe_disc
from dra_fetch_framework import fetch_psxrecomp
from dra_launcher_config import (
    load_config,
    render_game_toml,
    save_config,
    user_data_dir,
)


def say(msg: str) -> None:
    print(f"[dra] {msg}", flush=True)


def run(cmd: List[str], cwd: Optional[Path] = None, env: Optional[Dict[str, str]] = None) -> None:
    say("$ " + " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env, check=True)


def is_windows() -> bool:
    return os.name == "nt"


def exe_suffix() -> str:
    return ".exe" if is_windows() else ""


def runtime_dir(data_dir: Path) -> Path:
    d = data_dir / "runtime"
    d.mkdir(parents=True, exist_ok=True)
    return d


def game_binary_path(data_dir: Path) -> Path:
    return runtime_dir(data_dir) / f"DigimonRumbleArena{exe_suffix()}"


def build_meta_path(data_dir: Path) -> Path:
    return runtime_dir(data_dir) / "build_meta.json"


def find_toolset_dir() -> Optional[Path]:
    for cand in (ROOT / "toolset", ROOT.parent / "toolset"):
        if cand.is_dir():
            return cand
    return None


def resolve_compilers(toolset: Optional[Path]) -> Tuple[str, str, Dict[str, str], Optional[Path]]:
    """Locate C/C++ compiler, environment PATH additions, and optional SDL3_DIR."""
    env = os.environ.copy()
    sdl3_dir: Optional[Path] = None

    if toolset:
        # Bundled release toolset layout (Windows llvm-mingw or Linux clang + sysroot)
        for sub in ("llvm/bin", "mingw/bin", "bin"):
            b = toolset / sub
            cc = b / f"clang{exe_suffix()}"
            cxx = b / f"clang++{exe_suffix()}"
            if cc.is_file() and cxx.is_file():
                env["PATH"] = str(b) + os.pathsep + env.get("PATH", "")
                for s in (
                    toolset / "sdl3" / "lib" / "cmake" / "SDL3",
                    toolset / "sdl3" / "x86_64-w64-mingw32" / "lib" / "cmake" / "SDL3",
                ):
                    if s.is_dir():
                        sdl3_dir = s
                        break
                return str(cc), str(cxx), env, sdl3_dir

    # Local Windows dev toolchains (MSYS2 / LLVM / PATH)
    if is_windows():
        win_candidates = [
            Path(r"C:\msys64\clang64\bin"),
            Path(r"C:\msys64\mingw64\bin"),
            Path(r"C:\Program Files\LLVM\bin"),
        ]
        for b in win_candidates:
            cc = b / "clang.exe"
            cxx = b / "clang++.exe"
            if cc.is_file() and cxx.is_file():
                env["PATH"] = str(b) + os.pathsep + env.get("PATH", "")
                for s in (
                    Path(r"C:\msys64\clang64\lib\cmake\SDL3"),
                    Path(r"C:\msys64\mingw64\lib\cmake\SDL3"),
                ):
                    if s.is_dir():
                        sdl3_dir = s
                        break
                return str(cc), str(cxx), env, sdl3_dir

    # Fallback to PATH
    for cc_name, cxx_name in (("clang", "clang++"), ("gcc", "g++")):
        cc = shutil.which(cc_name, path=env.get("PATH"))
        cxx = shutil.which(cxx_name, path=env.get("PATH"))
        if cc and cxx:
            return cc, cxx, env, sdl3_dir

    raise RuntimeError(
        "No C/C++ compiler found (need clang/clang++ or gcc/g++, or a bundled release toolset)."
    )


def ensure_recompiler(psx_dir: Path, cc: str, cxx: str, env: Dict[str, str], toolset: Optional[Path]) -> Path:
    if toolset:
        pre = toolset / "bin" / f"psxrecomp-game{exe_suffix()}"
        if pre.is_file():
            say(f"Using prebuilt recompiler from toolset: {pre}")
            return pre

    build_dir = ROOT / "build-recompiler"
    recomp_bin = build_dir / f"psxrecomp-game{exe_suffix()}"
    if not recomp_bin.is_file():
        say("Building psxrecomp-game recompiler...")
        cmd = [
            "cmake",
            "-S", str(psx_dir / "recompiler"),
            "-B", str(build_dir),
            "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Release",
            f"-DCMAKE_C_COMPILER={cc}",
            f"-DCMAKE_CXX_COMPILER={cxx}",
            "-DPSXRECOMP_ENABLE_CHD=OFF",
        ]
        if is_windows():
            cmd.append("-DCMAKE_EXE_LINKER_FLAGS=-static")
        run(cmd, env=env)
        run(["cmake", "--build", str(build_dir), "--target", "psxrecomp-game", "--parallel"], env=env)
    return recomp_bin


def ensure_codegen_hash_header(psx_dir: Path, env: Dict[str, str]) -> None:
    out_hdr = psx_dir / "runtime" / "include" / "overlay_codegen_hash.h"
    run(
        [
            "cmake",
            f"-DOUT={out_hdr}",
            f"-DPSXRECOMP_CODEGEN_HASH_ROOT={psx_dir}",
            "-P",
            str(psx_dir / "runtime" / "hash_codegen.cmake"),
        ],
        env=env,
    )


def setup_game(
    disc_input: Path,
    data_dir: Optional[Path] = None,
    jobs: int = 0,
    local_mirror: Optional[Path] = None,
    skip_overlays: bool = False,
) -> Path:
    """Full end-to-end setup from a player's JP or US disc to a runnable native binary."""
    t0 = time.time()
    d = data_dir or user_data_dir()
    rt = runtime_dir(d)
    work = d / "work"
    work.mkdir(parents=True, exist_ok=True)
    toolset = find_toolset_dir()

    say(f"Probing disc image: {disc_input}")
    probe = probe_disc(disc_input)
    region = probe.region
    say(f"Verified {region.title} [{region.game_id}] ({probe.source_kind}), {probe.overlay_count} overlays")

    # 1. Ensure patched psxrecomp checkout
    psx_dir = ROOT / "third_party" / "psxrecomp"
    if toolset and (toolset / "psxrecomp" / "runtime" / "runtime.cmake").is_file():
        psx_dir = toolset / "psxrecomp"
    else:
        fetch_psxrecomp(psx_dir, local_mirror=local_mirror)

    # 2. Resolve compilers + recompiler
    cc, cxx, env, sdl3_dir = resolve_compilers(toolset)
    recomp_bin = ensure_recompiler(psx_dir, cc, cxx, env, toolset)
    ensure_codegen_hash_header(psx_dir, env)

    # 3. Extract disc BIN/CUE + Boot EXE + seeds + all 13 A.VFS overlays
    say("Extracting boot EXE and all 13 A.VFS overlays...")
    info = extract_for_build(disc_input, rt, write_bin_cue=True)
    say(
        f"Extracted {region.boot_exe} ({info['exe_seed_count']} EXE seeds) + "
        f"{info['overlay_count']} overlays ({info['overlay_total_seeds']} overlay seeds)"
    )

    # 4. Sync launcher config & render game.toml
    cfg = load_config(d)
    cfg["region"] = region.code
    cfg["disc_path"] = str(disc_input.resolve())
    save_config(cfg, d)
    disc_cue_rel = f"disc/{region.cue_name}"
    toml_text = render_game_toml(cfg, region.code, disc_cue_rel, root=ROOT)
    (rt / "game.toml").write_text(toml_text, encoding="utf-8")

    # 5. Recompile Boot EXE -> generated/SL*_full_*.c
    gen_dir = work / f"generated-{region.code}"
    gen_dir.mkdir(parents=True, exist_ok=True)
    say(f"Recompiling boot EXE {region.boot_exe} to C...")
    run(
        [
            str(recomp_bin),
            str(rt / "disc" / region.boot_exe),
            "--seeds", str(rt / "seeds" / "exe_seeds.txt"),
            "--out-dir", str(gen_dir),
            "--project-root", str(psx_dir),
            "--strict",
        ],
        env=env,
    )

    # 6. Statically recompile ALL 13 A.VFS overlays -> generated/overlays_static*.c
    if not skip_overlays:
        say("Recompiling all 13 A.VFS overlays (movie, title, game, st00..st09) statically...")
        worker_n = jobs if jobs > 0 else max(1, min(6, (os.cpu_count() or 4)))
        run(
            [
                sys.executable,
                str(psx_dir / "tools" / "compile_overlays.py"),
                "--captures", str(rt / "overlays" / "aot_captures.json"),
                "--game-toml", str(rt / "game.toml"),
                "--recompiler", str(recomp_bin),
                "--runtime-include", str(psx_dir / "runtime" / "include"),
                "--out-dir", str(gen_dir),
                "--static",
                "--jobs", str(worker_n),
            ],
            env=env,
        )

    # 7. Configure & build native executable
    build_dir = work / f"build-{region.code}"
    say(f"Compiling native executable ({region.game_id})...")
    cmake_cmd = [
        "cmake",
        "-S", str(ROOT),
        "-B", str(build_dir),
        "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_C_COMPILER={cc}",
        f"-DCMAKE_CXX_COMPILER={cxx}",
        f"-DPSXRECOMP_ROOT={psx_dir}",
        f"-DDRA_REGION={region.code}",
        f"-DDRA_GENERATED_DIR={gen_dir}",
    ]
    if sdl3_dir:
        cmake_cmd.append(f"-DSDL3_DIR={sdl3_dir}")
    if is_windows():
        cmake_cmd.append("-DPSX_STATIC_RUNTIME=OFF")
    run(cmake_cmd, env=env)
    run(["cmake", "--build", str(build_dir), "--target", "psx-runtime", "--parallel"], env=env)

    # 8. Stage binary + OpenBIOS + runtime DLLs into rt/
    built_exe = build_dir / f"DigimonRumbleArena{exe_suffix()}"
    if not built_exe.is_file():
        raise RuntimeError(f"Expected built executable not found: {built_exe}")
    dst_exe = game_binary_path(d)
    shutil.copy2(built_exe, dst_exe)

    # Copy SDL3.dll / runtime DLLs on Windows if dynamically linked
    if is_windows():
        for dll in build_dir.glob("*.dll"):
            shutil.copy2(dll, rt / dll.name)
        if sdl3_dir:
            sdl_bin = sdl3_dir.parents[2] / "bin" / "SDL3.dll"
            if sdl_bin.is_file():
                shutil.copy2(sdl_bin, rt / "SDL3.dll")
        cc_bin = Path(cc).parent
        for runtime_dll in ("libc++.dll", "libunwind.dll", "libwinpthread-1.dll"):
            p = cc_bin / runtime_dll
            if p.is_file():
                shutil.copy2(p, rt / runtime_dll)

    # Stage OpenBIOS
    bios_dst = rt / "bios"
    bios_dst.mkdir(exist_ok=True)
    for bios_src in (
        build_dir / "bios" / "openbios.bin",
        psx_dir / "bios" / "openbios.bin",
    ):
        if bios_src.is_file():
            shutil.copy2(bios_src, bios_dst / "openbios.bin")
            break
    (rt / "saves").mkdir(exist_ok=True)

    meta = {
        "region": region.code,
        "game_id": region.game_id,
        "title": region.title,
        "boot_exe": region.boot_exe,
        "exe_seeds": info["exe_seed_count"],
        "overlays_static": not skip_overlays,
        "overlay_count": info["overlay_count"],
        "overlay_seeds": info["overlay_total_seeds"],
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "elapsed_sec": round(time.time() - t0, 1),
    }
    build_meta_path(d).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    say(f"Done in {meta['elapsed_sec']}s! Native binary: {dst_exe}")
    return dst_exe


def play_game(data_dir: Optional[Path] = None, extra_args: Optional[List[str]] = None) -> int:
    d = data_dir or user_data_dir()
    rt = runtime_dir(d)
    exe = game_binary_path(d)
    if not exe.is_file():
        raise RuntimeError(f"Game is not built yet ({exe}). Run Setup first.")

    cfg = load_config(d)
    meta = json.loads(build_meta_path(d).read_text(encoding="utf-8")) if build_meta_path(d).is_file() else {}
    region_code = meta.get("region") or str(cfg.get("region", "jp"))
    spec = REGIONS.get(region_code, REGIONS["jp"])
    toml_text = render_game_toml(cfg, spec.code, f"disc/{spec.cue_name}", root=ROOT)
    (rt / "game.toml").write_text(toml_text, encoding="utf-8")

    env = os.environ.copy()
    # Avoid AppImage host hijacking psxrecomp config dir on Linux/Steam Deck
    env.pop("APPIMAGE", None)
    env.pop("ARGV0", None)
    env["DRA_RUMBLE"] = "1" if cfg.get("rumble", True) else "0"
    env["DRA_RUMBLE_STRENGTH"] = str(int(cfg.get("rumble_strength", 100)))

    cmd = [str(exe)] + list(extra_args or [])
    say("Launching: " + " ".join(cmd))
    return subprocess.run(cmd, cwd=str(rt), env=env).returncode


def create_shortcut(data_dir: Optional[Path] = None) -> Path:
    """Create a desktop / Steam Deck shortcut pointing at the launcher."""
    if is_windows():
        desktop = Path.home() / "Desktop"
        desktop.mkdir(parents=True, exist_ok=True)
        bat = desktop / "Digimon Rumble Arena Recomp.bat"
        bat.write_text(
            f'@echo off\r\ncd /d "{ROOT}"\r\n"{sys.executable}" "{ROOT / "tools" / "dra_launcher.py"}" %*\r\n',
            encoding="utf-8",
        )
        return bat
    apps = Path.home() / ".local" / "share" / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    desktop_file = apps / "digimon-rumble-arena-recomp.desktop"
    desktop_file.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Digimon Rumble Arena Recomp\n"
        "Comment=Native static recompilation of Digimon Rumble Arena (PS1)\n"
        f"Exec={ROOT / 'scripts' / 'launch-linux.sh'} --play\n"
        f"Icon={ROOT / 'tools' / 'launcher_assets' / 'icon.png'}\n"
        "Categories=Game;\n"
        "Terminal=false\n",
        encoding="utf-8",
    )
    desktop_file.chmod(desktop_file.stat().st_mode | stat.S_IXUSR)
    return desktop_file


# ---------------------------------------------------------------------------
# Zero-game-data release archive packager (Windows .zip / Linux .tar.gz)
# ---------------------------------------------------------------------------

FORBIDDEN_PACKAGE_EXTS = {".bin", ".cue", ".iso", ".pbp", ".chd", ".mcd", ".srm"}
FORBIDDEN_PACKAGE_PREFIXES = ("generated/", "disc/", "saves/", "private/", "dist/")


def _verify_clean_archive_member(arcname: str) -> None:
    norm = arcname.replace("\\", "/").lstrip("/")
    # Never allow game-generated C or capture JSON dumps anywhere in the archive
    low = norm.lower()
    fname = Path(low).name
    if fname.startswith(("slps_", "slus_", "overlays_static")) or (
        "overlay_captures" in fname and fname.endswith(".json")
    ):
        raise RuntimeError(f"Refusing to package game-derived file: {arcname}")
    # MIT OpenBIOS & Rabbitizer enum headers inside toolset/psxrecomp/ are clean-room third-party code
    is_clean_toolset_gen = (
        "/toolset/psxrecomp/generated/OpenBIOS" in f"/{norm}"
        or "/toolset/psxrecomp/recompiler/lib/rabbitizer/" in f"/{norm}"
    )
    for pref in FORBIDDEN_PACKAGE_PREFIXES:
        if pref == "generated/" and is_clean_toolset_gen:
            continue
        if f"/{pref}" in f"/{norm}" or norm.startswith(pref):
            raise RuntimeError(f"Refusing to package game/private path: {arcname}")
    ext = Path(norm).suffix.lower()
    if ext in FORBIDDEN_PACKAGE_EXTS and not norm.endswith("openbios.bin"):
        raise RuntimeError(f"Refusing to package game media file: {arcname}")


def _write_sha256(path: Path) -> Path:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    out = Path(str(path) + ".sha256")
    out.write_text(f"{h.hexdigest()}  {path.name}\n", encoding="utf-8")
    return out


def package_release(
    out_dir: Path,
    version: str,
    platform_tag: str,
    toolset_dir: Optional[Path] = None,
) -> Path:
    """Create a zero-game-data release archive (.zip on Windows, .tar.gz on Linux)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    top = f"DigimonRumbleArenaRecomp-{version}-{platform_tag}"
    include_items = [
        "LICENSE",
        "NOTICE",
        "README.md",
        "README.zh-CN.md",
        "README.ja.md",
        "CMakeLists.txt",
        ".recomp.json",
        "CITATION.cff",
        "config",
        "patches",
        "scripts",
        "tools",
        "docs",
        "android",
    ]

    files_to_pack: List[Tuple[Path, str]] = []
    for rel in include_items:
        src = ROOT / rel
        if src.is_file():
            files_to_pack.append((src, f"{top}/{rel}"))
        elif src.is_dir():
            for p in sorted(src.rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    arc = f"{top}/{p.relative_to(ROOT).as_posix()}"
                    _verify_clean_archive_member(arc)
                    files_to_pack.append((p, arc))

    if toolset_dir and toolset_dir.is_dir():
        for p in sorted(toolset_dir.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                arc = f"{top}/toolset/{p.relative_to(toolset_dir).as_posix()}"
                _verify_clean_archive_member(arc)
                files_to_pack.append((p, arc))

    if platform_tag.startswith("windows"):
        archive = out_dir / f"{top}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for src, arc in files_to_pack:
                z.write(src, arc)
    else:
        archive = out_dir / f"{top}.tar.gz"
        with tarfile.open(archive, "w:gz") as tf:
            for src, arc in files_to_pack:
                tf.add(src, arcname=arc)

    sha_file = _write_sha256(archive)
    say(f"Packaged {archive} ({archive.stat().st_size / 1e6:.1f} MB) + {sha_file.name}")
    return archive


def push_to_phone(disc_input: Path, data_dir: Optional[Path] = None, adb_serial: str = "") -> None:
    """Build native arm64 library from user's disc on PC, build APK, and push via ADB."""
    d = data_dir or user_data_dir()
    say("Preparing Android build from your disc...")
    probe = probe_disc(disc_input)
    region = probe.region
    adb = shutil.which("adb")
    if not adb:
        raise RuntimeError("adb not found on PATH. Install Android Platform-Tools and enable USB Debugging.")
    adb_cmd = [adb] + (["-s", adb_serial] if adb_serial else [])
    run(adb_cmd + ["get-state"])

    # Delegate APK build to android/build_apk.py --with-game
    build_apk = ROOT / "android" / "build_apk.py"
    out_apk = d / "work" / f"DigimonRumbleArena-{region.code}-arm64.apk"
    run([
        sys.executable,
        str(build_apk),
        "--mode", "dev-push",
        "--disc", str(disc_input),
        "--data-dir", str(d),
        "--out", str(out_apk),
    ])
    run(adb_cmd + ["install", "-r", str(out_apk)])

    # Auto-stage the player's disc image (.bin + .cue) into app external files so it is ready to play immediately
    rt_disc = runtime_dir(d) / "disc"
    cue_src = rt_disc / region.cue_name
    bin_src = rt_disc / region.bin_name
    if not (cue_src.is_file() and bin_src.is_file()):
        extract_for_build(disc_input, runtime_dir(d), write_bin_cue=True)
    remote_disc = "/sdcard/Android/data/com.aoxzh.digimonrumblearena/files/runtime/disc"
    run(adb_cmd + ["shell", "mkdir", "-p", remote_disc])
    if bin_src.is_file():
        run(adb_cmd + ["push", str(bin_src), f"{remote_disc}/{region.bin_name}"])
    if cue_src.is_file():
        run(adb_cmd + ["push", str(cue_src), f"{remote_disc}/{region.cue_name}"])

    run(adb_cmd + ["shell", "am", "start", "-n", "com.aoxzh.digimonrumblearena/.LauncherActivity"])
    say("Installed, disc staged, and launched on Android device!")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_setup = sub.add_parser("setup", help="Extract disc + build native executable with 13 static overlays")
    p_setup.add_argument("--disc", type=Path, required=True)
    p_setup.add_argument("--data-dir", type=Path)
    p_setup.add_argument("--jobs", type=int, default=0)
    p_setup.add_argument("--local-mirror", type=Path)
    p_setup.add_argument("--skip-overlays", action="store_true")

    p_play = sub.add_parser("play", help="Launch the built native game")
    p_play.add_argument("--data-dir", type=Path)
    p_play.add_argument("extra", nargs=argparse.REMAINDER)

    p_pkg = sub.add_parser("package", help="Build zero-game-data release archive")
    p_pkg.add_argument("--out", type=Path, default=ROOT / "dist")
    p_pkg.add_argument("--version", default="v0.2.0")
    p_pkg.add_argument("--platform", default=("windows-x64" if is_windows() else "linux-x86_64"))
    p_pkg.add_argument("--toolset", type=Path)

    p_phone = sub.add_parser("phone", help="Build arm64 APK from disc and install via ADB")
    p_phone.add_argument("--disc", type=Path, required=True)
    p_phone.add_argument("--data-dir", type=Path)
    p_phone.add_argument("--serial", default="")

    p_sc = sub.add_parser("shortcut", help="Create desktop / Steam shortcut")
    p_sc.add_argument("--data-dir", type=Path)

    args = ap.parse_args()
    if args.cmd == "setup":
        setup_game(
            args.disc,
            data_dir=args.data_dir,
            jobs=args.jobs,
            local_mirror=args.local_mirror,
            skip_overlays=args.skip_overlays,
        )
        return 0
    if args.cmd == "play":
        return play_game(data_dir=args.data_dir, extra_args=args.extra)
    if args.cmd == "package":
        package_release(args.out, args.version, args.platform, toolset_dir=args.toolset)
        return 0
    if args.cmd == "phone":
        push_to_phone(args.disc, data_dir=args.data_dir, adb_serial=args.serial)
        return 0
    if args.cmd == "shortcut":
        p = create_shortcut(data_dir=args.data_dir)
        say(f"Created shortcut: {p}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
