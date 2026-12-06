#!/usr/bin/env python3
"""Cross-platform Android APK builder for Digimon Rumble Arena Recomp.

Modes:
  --mode release : Builds the zero-game-data public release APK containing
                   LauncherActivity, GameActivity, VirtualPadView, libdraloader.so,
                   and MIT OpenBIOS (STRICTLY zero game code or disc images).
  --mode dev-push: Builds a personal ARM64 APK from the player's own disc on PC
                   (Boot EXE + all 13 A.VFS overlays statically linked into
                   libDigimonRumbleArena.so) for local ADB install.

Runs on Linux (CI) and Windows with Android SDK (build-tools, platform), NDK, and JDK 17/21.
Licensed under Apache-2.0.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
ANDROID_DIR = ROOT / "android"


def run(cmd: list[str], cwd: Optional[Path] = None, env: Optional[dict] = None) -> None:
    print("[apk] +", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, env=env, check=True)


def find_sdk(explicit: Optional[str]) -> Path:
    cands = [
        explicit,
        os.environ.get("ANDROID_HOME"),
        os.environ.get("ANDROID_SDK_ROOT"),
        str(Path.home() / "AppData/Local/Android/Sdk"),
        str(Path.home() / "Android/Sdk"),
    ]
    for c in cands:
        if c and Path(c).is_dir():
            return Path(c)
    raise SystemExit("Android SDK not found. Pass --sdk or set ANDROID_HOME.")


def find_ndk(sdk: Path, explicit: Optional[str]) -> Path:
    if explicit and Path(explicit).is_dir():
        return Path(explicit)
    for env_k in ("ANDROID_NDK_HOME", "ANDROID_NDK_ROOT", "NDK_HOME"):
        v = os.environ.get(env_k)
        if v and Path(v).is_dir():
            return Path(v)
    ndk_root = sdk / "ndk"
    if ndk_root.is_dir():
        vers = sorted(
            (p for p in ndk_root.iterdir() if p.is_dir()),
            key=lambda p: [int(x) for x in re.findall(r"\d+", p.name)] or [0],
        )
        if vers:
            return vers[-1]
    raise SystemExit(f"Android NDK not found under {sdk}/ndk. Pass --ndk or set ANDROID_NDK_HOME.")


def find_build_tools(sdk: Path) -> Path:
    bt_root = sdk / "build-tools"
    if not bt_root.is_dir():
        raise SystemExit(f"No build-tools directory in {sdk}")
    dirs = sorted(
        (p for p in bt_root.iterdir() if p.is_dir()),
        key=lambda p: [int(x) for x in re.findall(r"\d+", p.name)] or [0],
    )
    for d in reversed(dirs):
        if all(any((d / f"{t}{ext}").exists() for ext in ("", ".exe", ".bat")) for t in ("aapt2", "d8", "zipalign", "apksigner")):
            return d
    raise SystemExit(f"No complete build-tools found in {bt_root}")


def bt_tool(bt: Path, name: str) -> Path:
    exts = (".exe", ".bat", ".cmd", "") if os.name == "nt" else ("", ".exe", ".bat")
    for ext in exts:
        p = bt / f"{name}{ext}"
        if p.exists():
            return p
    raise SystemExit(f"{name} missing from {bt}")


def find_platform_jar(sdk: Path) -> Path:
    jars = sorted(
        (sdk / "platforms").glob("android-*/android.jar"),
        key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0),
    )
    if not jars:
        raise SystemExit(f"No android.jar found in {sdk}/platforms")
    return jars[-1]


def find_ndk_clang(ndk: Path) -> Path:
    prebuilt = ndk / "toolchains" / "llvm" / "prebuilt"
    host_dir = next(p for p in prebuilt.iterdir() if p.is_dir())
    names = (
        ("aarch64-linux-android29-clang.cmd", "aarch64-linux-android29-clang")
        if os.name == "nt"
        else ("aarch64-linux-android29-clang", "aarch64-linux-android29-clang.cmd")
    )
    for name in names:
        p = host_dir / "bin" / name
        if p.exists():
            return p
    raise SystemExit(f"aarch64-linux-android29-clang not found under {prebuilt}")


def find_ndk_glslc(ndk: Path) -> Optional[Path]:
    st = ndk / "shader-tools"
    if st.is_dir():
        for host_dir in st.iterdir():
            if not host_dir.is_dir():
                continue
            for name in ("glslc.exe", "glslc"):
                p = host_dir / name
                if p.is_file():
                    return p
    w = shutil.which("glslc")
    return Path(w) if w else None


def version_code_from_str(ver: str) -> int:
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", ver)
    if not m:
        return 1000
    return max(1000, int(m[1]) * 1_000_000 + int(m[2]) * 1_000 + int(m[3]))


def build_loader_so(ndk: Path, out_so: Path) -> None:
    clang = find_ndk_clang(ndk)
    out_so.parent.mkdir(parents=True, exist_ok=True)
    run([
        str(clang),
        "-shared", "-fPIC", "-O2",
        str(ANDROID_DIR / "loader.c"),
        "-llog", "-ldl",
        "-o", str(out_so),
    ])


def write_sha256(path: Path) -> Path:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    sha = Path(str(path) + ".sha256")
    sha.write_text(f"{h.hexdigest()}  {path.name}\n", encoding="utf-8")
    return sha


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=("release", "dev-push"), default="release")
    ap.add_argument("--sdk", default=None)
    ap.add_argument("--ndk", default=None)
    ap.add_argument("--version", default="v0.2.0")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--keystore", type=Path, default=None)
    ap.add_argument("--ks-pass", default="pass:android")
    ap.add_argument("--ks-alias", default="dra")
    ap.add_argument("--disc", type=Path, default=None, help="Required for --mode dev-push")
    ap.add_argument("--generated-dir", type=Path, default=None, help="Optional pre-generated C dir for dev-push")
    ap.add_argument("--data-dir", type=Path, default=None)
    args = ap.parse_args()

    sdk = find_sdk(args.sdk)
    ndk = find_ndk(sdk, args.ndk)
    bt = find_build_tools(sdk)
    jar = find_platform_jar(sdk)

    stage = ROOT / "private" / f"apk-stage-{args.mode}"
    shutil.rmtree(stage, ignore_errors=True)
    for d in ("lib/arm64-v8a", "assets/bios", "classes", "dex"):
        (stage / d).mkdir(parents=True, exist_ok=True)

    # 1. Build libdraloader.so (zero game code)
    build_loader_so(ndk, stage / "lib" / "arm64-v8a" / "libdraloader.so")

    # 2. Stage MIT OpenBIOS if psxrecomp checkout is present
    openbios = ROOT / "third_party" / "psxrecomp" / "bios" / "openbios.bin"
    if openbios.is_file():
        shutil.copy2(openbios, stage / "assets" / "bios" / "openbios.bin")

    # 3. Optional personal dev-push mode: build arm64 libDigimonRumbleArena.so from player's disc
    if args.mode == "dev-push":
        if not args.disc or not args.disc.is_file():
            raise SystemExit("--mode dev-push requires --disc <path>")
        sys.path.insert(0, str(ROOT / "tools"))
        from dra_disc import probe_disc
        from dra_setup import setup_game
        probe = probe_disc(args.disc)
        d = args.data_dir or (ROOT / "user_data")
        # Ensure generated C + 13 static overlays exist for this region
        gen_dir = args.generated_dir or (d / "work" / f"generated-{probe.region.code}")
        if not (gen_dir / "overlays_static.c").is_file():
            setup_game(args.disc, data_dir=d)
        abuild = d / "work" / f"build-android-{probe.region.code}"
        psx_dir = ROOT / "third_party" / "psxrecomp"
        cmake_args = [
            "cmake", "-S", str(ROOT), "-B", str(abuild), "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Release",
            f"-DCMAKE_TOOLCHAIN_FILE={ndk / 'build/cmake/android.toolchain.cmake'}",
            "-DANDROID_ABI=arm64-v8a",
            "-DANDROID_PLATFORM=android-29",
            "-DPSX_DEBUG_TOOLS=OFF",
            "-DPSX_ENABLE_VULKAN=ON",
            f"-DPSXRECOMP_ROOT={psx_dir}",
            f"-DDRA_REGION={probe.region.code}",
            f"-DDRA_GENERATED_DIR={gen_dir.as_posix()}",
        ]
        glslc = find_ndk_glslc(ndk)
        if glslc:
            cmake_args.append(f"-DGLSLC_EXE={glslc.as_posix()}")
        run(cmake_args)
        run(["cmake", "--build", str(abuild), "--target", "psx-runtime", "--parallel"])
        so = abuild / "libDigimonRumbleArena.so"
        shutil.copy2(so, stage / "lib" / "arm64-v8a" / "libDigimonRumbleArena.so")
        # Stage any companion shared libraries (e.g. libSDL3.so, libc++_shared.so)
        for extra_so in sorted(abuild.rglob("*.so")):
            if extra_so.name in ("libSDL3.so", "libc++_shared.so"):
                shutil.copy2(extra_so, stage / "lib" / "arm64-v8a" / extra_so.name)

    # 4. Patch AndroidManifest.xml versionCode/versionName
    manifest_text = (ANDROID_DIR / "AndroidManifest.xml").read_text(encoding="utf-8")
    manifest_text = re.sub(r'android:versionCode="\d+"', f'android:versionCode="{version_code_from_str(args.version)}"', manifest_text)
    manifest_text = re.sub(r'android:versionName="[^"]*"', f'android:versionName="{args.version}"', manifest_text)
    if args.mode == "release":
        manifest_text = manifest_text.replace('android:debuggable="true"', 'android:debuggable="false"')
    (stage / "AndroidManifest.xml").write_text(manifest_text, encoding="utf-8")

    # 5. Compile resources + link base APK with aapt2
    run([str(bt_tool(bt, "aapt2")), "compile", "--dir", str(ANDROID_DIR / "res"), "-o", str(stage / "res.zip")])
    # 6. Compile Java -> DEX (include aapt2-generated R.java)
    r_dir = stage / "r_src"
    r_dir.mkdir(parents=True, exist_ok=True)
    run([
        str(bt_tool(bt, "aapt2")), "link",
        "-o", str(stage / "base.apk"),
        "-I", str(jar),
        "--manifest", str(stage / "AndroidManifest.xml"),
        "--min-sdk-version", "29",
        "--target-sdk-version", "34",
        "--java", str(r_dir),
        "-A", str(stage / "assets"),
        "-R", str(stage / "res.zip"),
        "--auto-add-overlay",
    ])

    java_sources = sorted(str(p) for p in (ANDROID_DIR / "java").rglob("*.java"))
    java_sources += sorted(str(p) for p in r_dir.rglob("*.java"))
    run([
        "javac", "--release", "11", "-Xlint:-options", "-encoding", "UTF-8",
        "-classpath", str(jar), "-d", str(stage / "classes"),
        *java_sources,
    ])
    # Package compiled .class files into a single jar so d8.bat on Windows
    # never hits cmd.exe's 8191-character command line limit.
    classes_dir = stage / "classes"
    classes_jar = stage / "classes.jar"
    with zipfile.ZipFile(classes_jar, "w", zipfile.ZIP_STORED) as zj:
        for cf in sorted(classes_dir.rglob("*.class")):
            zj.write(cf, cf.relative_to(classes_dir).as_posix())
    run([
        str(bt_tool(bt, "d8")), "--release", "--min-api", "29",
        "--lib", str(jar), "--output", str(stage / "dex"),
        str(classes_jar),
    ])

    # 7. Assemble cleanly aligned ZIP -> zipalign -> apksigner
    with zipfile.ZipFile(stage / "base.apk") as src, zipfile.ZipFile(stage / "full.apk", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as dst:
        for info in src.infolist():
            dst.writestr(zipfile.ZipInfo(info.filename, info.date_time), src.read(info), compress_type=info.compress_type)
        dst.write(stage / "dex" / "classes.dex", "classes.dex")
        for lib in sorted((stage / "lib" / "arm64-v8a").glob("*.so")):
            dst.write(lib, f"lib/arm64-v8a/{lib.name}")

    run([str(bt_tool(bt, "zipalign")), "-f", "4", str(stage / "full.apk"), str(stage / "aligned.apk")])

    keystore = args.keystore
    ks_pass = args.ks_pass
    if not keystore:
        keystore = ROOT / "private" / "signing" / "dev.jks"
        if not keystore.exists():
            keystore.parent.mkdir(parents=True, exist_ok=True)
            run([
                "keytool", "-genkeypair", "-noprompt",
                "-keystore", str(keystore), "-storetype", "PKCS12",
                "-alias", args.ks_alias, "-storepass", "android", "-keypass", "android",
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                "-dname", "CN=Digimon Rumble Arena Recomp Dev",
            ])
        ks_pass = "pass:android"

    out_apk = args.out or (ROOT / "dist" / f"DigimonRumbleArenaRecomp-{args.version}-android-arm64.apk")
    out_apk.parent.mkdir(parents=True, exist_ok=True)
    run([
        str(bt_tool(bt, "apksigner")), "sign",
        "--ks", str(keystore), "--ks-key-alias", args.ks_alias, "--ks-pass", ks_pass,
        "--out", str(out_apk), str(stage / "aligned.apk"),
    ])
    run([str(bt_tool(bt, "apksigner")), "verify", str(out_apk)])

    # 8. Strict zero-game-data gate on public release APKs!
    if args.mode == "release":
        with zipfile.ZipFile(out_apk) as z:
            bad = [
                n for n in z.namelist()
                if n.endswith("libDigimonRumbleArena.so")
                or (n.lower().endswith((".bin", ".cue", ".iso", ".pbp")) and not n.endswith("openbios.bin"))
            ]
        if bad:
            out_apk.unlink()
            raise SystemExit(f"FATAL: game-derived files detected in release APK: {bad}")

    sha = write_sha256(out_apk)
    print(f"[apk] Built {out_apk} ({out_apk.stat().st_size / 1e6:.2f} MB) + {sha.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
