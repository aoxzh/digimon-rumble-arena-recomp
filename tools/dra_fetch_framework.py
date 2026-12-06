#!/usr/bin/env python3
"""Fetch the pinned psxrecomp framework and apply Digimon Rumble Arena Recomp patches.

psxrecomp itself is NOT vendored into this Apache-2.0 repository; it is fetched
on demand into third_party/psxrecomp/ and remains under its original
PolyForm Noncommercial 1.0.0 license.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH_DIR = ROOT / "patches" / "psxrecomp"

PSXRECOMP_REPO = "https://github.com/aoxzh/psxrecomp.git"
PSXRECOMP_BRANCH = "digimon-deck-fixes"
PSXRECOMP_COMMIT = "c22903d1"


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, check=check)


def is_patched(dest: Path) -> bool:
    marker = dest / ".dra_patches_applied"
    if not marker.is_file():
        return False
    expected = "\n".join(sorted(p.name for p in PATCH_DIR.glob("*.patch")))
    return marker.read_text(encoding="utf-8").strip() == expected.strip()


def apply_patches(dest: Path) -> None:
    patches = sorted(PATCH_DIR.glob("*.patch"))
    for p in patches:
        # Check if already applied in reverse
        rev = subprocess.run(
            ["git", "apply", "--ignore-whitespace", "--reverse", "--check", str(p)],
            cwd=str(dest),
            capture_output=True,
        )
        if rev.returncode == 0:
            print(f"patch already applied: {p.name}", flush=True)
            continue
        print(f"applying patch: {p.name}", flush=True)
        res = subprocess.run(
            ["git", "apply", "--ignore-whitespace", "--whitespace=nowarn", str(p)],
            cwd=str(dest),
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            # Retry with --3way if line context shifted slightly
            res2 = subprocess.run(
                ["git", "apply", "--3way", "--ignore-whitespace", "--whitespace=nowarn", str(p)],
                cwd=str(dest),
                capture_output=True,
                text=True,
            )
            if res2.returncode != 0:
                raise RuntimeError(
                    f"Failed to apply {p.name}:\n{res.stderr}\n{res2.stderr}"
                )
    marker = dest / ".dra_patches_applied"
    marker.write_text("\n".join(p.name for p in patches) + "\n", encoding="utf-8")


def fetch_psxrecomp(dest: Path, local_mirror: Path | None = None, force: bool = False) -> Path:
    if force and dest.exists():
        shutil.rmtree(dest)
    if dest.exists() and (dest / "runtime" / "runtime.cmake").is_file() and is_patched(dest):
        print(f"psxrecomp already ready at {dest}", flush=True)
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").exists():
        if dest.exists():
            shutil.rmtree(dest)
        if local_mirror and (local_mirror / ".git").exists():
            print(f"cloning psxrecomp from local mirror: {local_mirror}", flush=True)
            run(["git", "clone", "--no-hardlinks", str(local_mirror), str(dest)])
            run(["git", "checkout", PSXRECOMP_COMMIT], cwd=dest)
        else:
            run([
                "git", "clone", "--branch", PSXRECOMP_BRANCH, "--single-branch",
                PSXRECOMP_REPO, str(dest),
            ])
            run(["git", "checkout", PSXRECOMP_COMMIT], cwd=dest)

    # Ensure submodules inside psxrecomp are initialized only if needed (recompiler/runtime are self-contained)
    apply_patches(dest)
    print(f"psxrecomp ready at {dest} (base {PSXRECOMP_COMMIT} + {len(list(PATCH_DIR.glob('*.patch')))} patches)", flush=True)
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dest", default=str(ROOT / "third_party" / "psxrecomp"))
    ap.add_argument("--local-mirror", default=os.environ.get("DRA_PSXRECOMP_MIRROR", ""))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    mirror = Path(args.local_mirror) if args.local_mirror else None
    fetch_psxrecomp(Path(args.dest), local_mirror=mirror, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
