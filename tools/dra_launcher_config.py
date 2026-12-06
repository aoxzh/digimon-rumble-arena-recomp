#!/usr/bin/env python3
"""Settings store, game.toml renderer, disc auto-scanner, and zero-game-data
bug report packager for Digimon Rumble Arena Recomp.
"""

from __future__ import annotations

import json
import os
import platform
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from dra_i18n import detect_default_lang

ROOT = Path(__file__).resolve().parents[1]

DEFAULTS: Dict[str, object] = {
    "language": "",                  # auto-detected on first load
    "region": "jp",                  # "jp" or "us"
    "disc_path": "",                 # path to user's original disc (.cue/.bin/.iso/.pbp)
    "renderer": "opengl",            # "opengl" | "vulkan" | "software" (OpenGL supports CRT/Scanlines/FXAA)
    "supersample": 2.0,              # 1.0 | 2.0 | 3.0 | 4.0
    "aspect_ratio": "4:3",           # "4:3" | "16:9" | "21:9"
    "vsync": "on",                   # "on" | "off" | "adaptive" | "vrr"
    "texture_filtering": "nearest",  # "nearest" | "bilinear" | "xbr"
    "anisotropic_filtering": 4,      # 1 | 2 | 4 | 8 | 16
    "antialiasing_mode": "off",      # "off" | "fxaa" | "fxaa_hq"
    "crt_filter": "raw",             # "raw" | "crt" | "composite" | "trinitron"
    "scanlines": False,              # CRT scanlines overlay (OpenGL)
    "scanline_strength": 0.45,       # 0.25 | 0.45 | 0.65 | 0.85
    "window_width": 1280,            # 960 | 1280 | 1600 | 1920 | 2560
    "geometry_correction": False,    # PGXP geometry correction
    "perspective_texturing": False,  # PGXP perspective texturing
    "pgxp_depth_buffer": False,      # PGXP Z-buffer depth correction
    "pgxp_color_correction": False,  # PGXP perspective color interpolation
    "audio_buffer_ms": 200,          # 120 | 180 | 200 | 220 | 260
    "controller_mode": "analog",     # "analog" (DualShock + rumble) | "digital"
    "deadzone": 3277,                # raw SDL axis deadzone (3277 ~ 10%)
    "rumble": True,                  # DualShock vibration motors
    "rumble_strength": 100,          # 25 | 50 | 75 | 100 (%)
    "skip_launcher": False,          # Auto-launch when already built
}

CHOICES: Dict[str, List[object]] = {
    "renderer": ["opengl", "vulkan", "software"],
    "supersample": [1.0, 2.0, 3.0, 4.0],
    "aspect_ratio": ["4:3", "16:9", "21:9"],
    "vsync": ["on", "off", "adaptive", "vrr"],
    "texture_filtering": ["nearest", "bilinear", "xbr"],
    "anisotropic_filtering": [1, 2, 4, 8, 16],
    "antialiasing_mode": ["off", "fxaa", "fxaa_hq"],
    "crt_filter": ["raw", "crt", "composite", "trinitron"],
    "scanline_strength": [0.25, 0.45, 0.65, 0.85],
    "window_width": [960, 1280, 1600, 1920, 2560],
    "audio_buffer_ms": [120, 180, 200, 220, 260],
    "controller_mode": ["analog", "digital"],
    "deadzone": [1638, 3277, 4915, 6553, 8192],
    "rumble_strength": [25, 50, 75, 100],
    "language": ["en", "zh", "ja"],
}


def user_data_dir(root: Path = ROOT) -> Path:
    """Return writable data root for generated game, saves, logs, and config."""
    env = os.environ.get("DRA_DATA_DIR", "").strip()
    if env:
        p = Path(env)
        p.mkdir(parents=True, exist_ok=True)
        return p
    # Portable mode if running from an extracted release archive or repo clone
    p = root / "user_data"
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path(data_dir: Optional[Path] = None) -> Path:
    d = data_dir or user_data_dir()
    return d / "launcher_config.json"


def load_config(data_dir: Optional[Path] = None) -> Dict[str, object]:
    cfg = dict(DEFAULTS)
    p = config_path(data_dir)
    if p.is_file():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if k in cfg:
                        cfg[k] = v
        except Exception:
            pass
    if cfg.get("language") not in ("en", "zh", "ja"):
        cfg["language"] = detect_default_lang()
    return cfg


def save_config(cfg: Dict[str, object], data_dir: Optional[Path] = None) -> Path:
    p = config_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    out = {k: cfg.get(k, DEFAULTS[k]) for k in DEFAULTS}
    p.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def render_game_toml(
    cfg: Dict[str, object],
    region: str,
    disc_cue_rel: str,
    root: Path = ROOT,
) -> str:
    reg = "us" if region == "us" else "jp"
    tpl_path = root / "config" / reg / "game.toml.in"
    tpl = tpl_path.read_text(encoding="utf-8")
    vals = {
        "disc_cue": disc_cue_rel.replace("\\", "/"),
        "audio_buffer_ms": int(cfg.get("audio_buffer_ms", 200)),
        "renderer": str(cfg.get("renderer", "opengl")),
        "aspect_ratio": str(cfg.get("aspect_ratio", "4:3")),
        "supersample": f"{float(cfg.get('supersample', 2.0)):.1f}",
        "texture_filtering": str(cfg.get("texture_filtering", "nearest")),
        "anisotropic_filtering": int(cfg.get("anisotropic_filtering", 4)),
        "antialiasing_mode": str(cfg.get("antialiasing_mode", "off")),
        "crt_filter": str(cfg.get("crt_filter", "raw")),
        "scanlines": "true" if cfg.get("scanlines") else "false",
        "scanline_strength": f"{float(cfg.get('scanline_strength', 0.45)):.2f}",
        "window_width": int(cfg.get("window_width", 1280)),
        "vsync": str(cfg.get("vsync", "on")),
        "geometry_correction": "true" if cfg.get("geometry_correction") else "false",
        "perspective_texturing": "true" if cfg.get("perspective_texturing") else "false",
        "pgxp_depth_buffer": "true" if cfg.get("pgxp_depth_buffer") else "false",
        "pgxp_color_correction": "true" if cfg.get("pgxp_color_correction") else "false",
        "controller_mode": str(cfg.get("controller_mode", "analog")),
        "deadzone": int(cfg.get("deadzone", 3277)),
    }
    out = tpl
    for k, v in vals.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def scan_candidate_discs(extra_dirs: Optional[List[Path]] = None) -> List[Path]:
    """Scan common folders for likely Digimon Rumble Arena / Battle Evolution dumps."""
    home = Path.home()
    roots = [
        home / "Downloads",
        home / "Desktop",
        home / "Games",
        home / "ROMs",
        home / "Emulation" / "roms" / "psx",
        ROOT,
    ]
    if extra_dirs:
        roots = list(extra_dirs) + roots

    seen = set()
    hits: List[Path] = []
    exts = {".cue", ".bin", ".iso", ".pbp"}
    keywords = ("digimon", "rumble", "tamers", "battle", "slps", "slus", "eboot")

    for base in roots:
        if not base.is_dir():
            continue
        try:
            for item in base.iterdir():
                cands = [item] if item.is_file() else []
                if item.is_dir() and any(k in item.name.lower() for k in keywords):
                    try:
                        cands.extend(p for p in item.iterdir() if p.is_file())
                    except PermissionError:
                        pass
                for p in cands:
                    if p.suffix.lower() not in exts:
                        continue
                    if not any(k in p.name.lower() for k in keywords):
                        continue
                    rp = str(p.resolve())
                    if rp not in seen:
                        seen.add(rp)
                        hits.append(p.resolve())
        except PermissionError:
            continue
    # Prefer .cue over .bin when both sit side by side
    hits.sort(key=lambda p: (0 if p.suffix.lower() == ".cue" else 1, p.name.lower()))
    return hits


def create_bug_report(data_dir: Optional[Path] = None, out_dir: Optional[Path] = None) -> Path:
    """Pack launcher config, system info, and runtime logs into a zip with ZERO game files."""
    d = data_dir or user_data_dir()
    dest_dir = out_dir or (d / "reports")
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    zpath = dest_dir / f"digimon-rumble-arena-report-{ts}.zip"

    forbidden_exts = {".bin", ".cue", ".iso", ".pbp", ".chd", ".mcd", ".c", ".h", ".o", ".obj", ".so", ".dll", ".exe"}
    info = {
        "timestamp": ts,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "config": load_config(d),
    }
    # Redact user home path from disc_path
    if isinstance(info["config"], dict) and info["config"].get("disc_path"):
        info["config"]["disc_path"] = Path(str(info["config"]["disc_path"])).name

    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("system_info.json", json.dumps(info, indent=2, ensure_ascii=False))
        for name in ("game.toml", "psx_last_run_report.json", "setup.log", "runtime.log"):
            for folder in (d, d / "runtime", d / "logs"):
                fp = folder / name
                if fp.is_file() and fp.suffix.lower() not in forbidden_exts:
                    z.write(fp, f"{folder.name}/{name}")
    return zpath
