#!/usr/bin/env python3
"""Digimon Rumble Arena Recomp — Desktop Launcher (Windows, Linux & Steam Deck).

Modeled after bayo3-recomp's desktop launcher:
  - Original Digital World dark-neon backdrop and icon (zero copyrighted game art)
  - Full keyboard, mouse, and XInput gamepad navigation (D-Pad / A / B)
  - First-run Setup Wizard (browse or auto-scan JP SLPS-03357 / US SLUS-01404 discs)
  - Settings panel (Renderer, Internal Resolution 1x-4x, Aspect Ratio, V-Sync,
    Texture Filtering, Anisotropic Filtering, CRT Filter, PGXP, Audio Buffer,
    Controller Mode, Language EN / 简体中文 / 日本語)
  - Send to Phone (Android ADB build & install), Steam / Desktop Shortcut,
    Zero-game-data Bug Report (.zip), and collapsible Live Log
  - `--play` CLI flag for direct launch from Steam Deck Game Mode

Licensed under Apache-2.0.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from dra_disc import DiscError, probe_disc
from dra_i18n import LANGS, tr
from dra_launcher_config import (
    CHOICES,
    DEFAULTS,
    create_bug_report,
    load_config,
    save_config,
    scan_candidate_discs,
    user_data_dir,
)
from dra_setup import (
    build_meta_path,
    create_shortcut,
    game_binary_path,
    play_game,
    runtime_dir,
)

# Palette: Digital World deep slate + cyber cyan + evolution amber
BG_MAIN = "#0A101E"
BG_CARD = "#111B30"
BG_CARD_HI = "#192847"
BG_INPUT = "#0D1628"
BORDER = "#243B63"
ACCENT_CYAN = "#38C8FF"
ACCENT_AMBER = "#FFA23A"
ACCENT_GREEN = "#5CE08A"
ACCENT_RED = "#FF6B6B"
FG_PRIMARY = "#F0F5FF"
FG_MUTED = "#90A6C8"


class XInputPoller:
    """Lightweight Windows XInput poller for D-Pad / A / B launcher navigation."""

    def __init__(self) -> None:
        self._dll = None
        self._prev = 0
        self.connected = False
        if os.name == "nt":
            for name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
                try:
                    self._dll = ctypes.WinDLL(name)
                    break
                except OSError:
                    pass

    def poll(self) -> List[str]:
        if not self._dll:
            return []
        buf = (ctypes.c_uint16 * 8)()
        # XINPUT_STATE: DWORD dwPacketNumber (4B), WORD wButtons (2B), ...
        raw = (ctypes.c_ubyte * 16)()
        found = False
        buttons = 0
        for idx in range(4):
            if self._dll.XInputGetState(idx, ctypes.byref(raw)) == 0:
                found = True
                buttons = raw[4] | (raw[5] << 8)
                break
        self.connected = found
        edge = buttons & (~self._prev)
        self._prev = buttons
        events: List[str] = []
        if edge & 0x0001:
            events.append("up")
        if edge & 0x0002:
            events.append("down")
        if edge & 0x0004:
            events.append("left")
        if edge & 0x0008:
            events.append("right")
        if edge & 0x1000:
            events.append("accept")
        if edge & 0x2000:
            events.append("back")
        return events


def launch_gui(data_dir: Optional[Path] = None) -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, scrolledtext
    except Exception as exc:
        print(f"Tkinter is unavailable ({exc}). Use CLI: python tools/dra_setup.py --help", file=sys.stderr)
        return 1

    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    d = data_dir or user_data_dir()

    class LauncherApp:
        def __init__(self, root: tk.Tk) -> None:
            self.root = root
            self.cfg: Dict[str, object] = load_config(d)
            self.lang: str = str(self.cfg.get("language", "en"))
            self.pad = XInputPoller()
            self.log_queue: "queue.Queue[str]" = queue.Queue()
            self.task_proc: Optional[subprocess.Popen] = None
            self.game_proc: Optional[subprocess.Popen] = None
            self.log_visible = False
            self.active_page = "home"
            self.menu_buttons: List[tk.Button] = []
            self.menu_index = 0
            self.setting_vars: Dict[str, tk.Variable] = {}
            self.backdrop_img = None
            self.icon_img = None

            self.root.title(self.t("app_title"))
            self.root.geometry("1040x680")
            self.root.minsize(920, 600)
            self.root.configure(bg=BG_MAIN)

            self.header_icon = None
            icon_png = ROOT / "tools" / "launcher_assets" / "icon.png"
            if icon_png.is_file():
                try:
                    self.icon_img = tk.PhotoImage(file=str(icon_png))
                    self.root.iconphoto(True, self.icon_img)
                    self.header_icon = self.icon_img.subsample(5, 5)
                except Exception:
                    pass

            bd_png = ROOT / "tools" / "launcher_assets" / "backdrop.png"
            if bd_png.is_file():
                try:
                    self.backdrop_img = tk.PhotoImage(file=str(bd_png))
                except Exception:
                    pass

            self.canvas = tk.Canvas(self.root, bg=BG_MAIN, highlightthickness=0)
            self.canvas.pack(fill="both", expand=True)
            if self.backdrop_img:
                self.canvas.create_image(0, 0, anchor="nw", image=self.backdrop_img)

            # Main foreground container overlaid on backdrop
            self.frame = tk.Frame(self.canvas, bg=BG_MAIN)
            self.canvas_win = self.canvas.create_window(0, 0, anchor="nw", window=self.frame)
            self.canvas.bind("<Configure>", self._on_resize)

            # Collapsible log drawer
            self.log_frame = tk.Frame(self.root, bg="#060A14", height=160)
            self.log_text = scrolledtext.ScrolledText(
                self.log_frame,
                bg="#060A14",
                fg="#CFE3FF",
                insertbackground=ACCENT_CYAN,
                font=("Consolas", 9),
                relief="flat",
                height=9,
            )
            self.log_text.pack(fill="both", expand=True, padx=10, pady=6)

            self.root.bind("<Up>", lambda _e: self._nav(-1))
            self.root.bind("<Down>", lambda _e: self._nav(1))
            self.root.bind("<Return>", lambda _e: self._activate())
            self.root.bind("<Escape>", lambda _e: self.show_home())
            self.root.protocol("WM_DELETE_WINDOW", self._on_close)

            self.show_home()
            self.root.after(80, self._tick)

        def t(self, key: str, **kw) -> str:
            return tr(self.lang, key, **kw)

        def _on_resize(self, ev) -> None:
            self.canvas.itemconfigure(self.canvas_win, width=ev.width, height=ev.height)

        def _clear(self) -> None:
            for w in self.frame.winfo_children():
                w.destroy()
            self.menu_buttons = []
            self.menu_index = 0

        def _build_meta(self) -> Optional[dict]:
            mp = build_meta_path(d)
            if mp.is_file() and game_binary_path(d).is_file():
                try:
                    return json.loads(mp.read_text(encoding="utf-8"))
                except Exception:
                    return {}
            return None

        def _header(self, parent: tk.Widget) -> None:
            top = tk.Frame(parent, bg=BG_MAIN)
            top.pack(fill="x", padx=28, pady=(22, 10))

            left = tk.Frame(top, bg=BG_MAIN)
            left.pack(side="left", fill="x", expand=True)

            if self.header_icon is not None:
                tk.Label(left, image=self.header_icon, bg=BG_MAIN).pack(side="left", padx=(0, 12))

            titles = tk.Frame(left, bg=BG_MAIN)
            titles.pack(side="left", fill="x", expand=True)
            tk.Label(
                titles,
                text=self.t("app_title"),
                bg=BG_MAIN,
                fg=FG_PRIMARY,
                font=("Segoe UI", 21, "bold"),
                anchor="w",
            ).pack(anchor="w")
            tk.Label(
                titles,
                text=self.t("subtitle"),
                bg=BG_MAIN,
                fg=ACCENT_CYAN,
                font=("Segoe UI", 10),
                anchor="w",
            ).pack(anchor="w", pady=(2, 0))

            # Language quick-switcher pills
            right = tk.Frame(top, bg=BG_MAIN)
            right.pack(side="right", anchor="ne")
            for code, label in LANGS:
                active = code == self.lang
                btn = tk.Button(
                    right,
                    text=label,
                    bg=ACCENT_CYAN if active else BG_CARD,
                    fg="#06101E" if active else FG_MUTED,
                    activebackground=ACCENT_AMBER,
                    relief="flat",
                    padx=10,
                    pady=4,
                    font=("Segoe UI", 9, "bold" if active else "normal"),
                    cursor="hand2",
                    command=lambda c=code: self._set_lang(c),
                )
                btn.pack(side="left", padx=3)

        def _set_lang(self, code: str) -> None:
            self.lang = code
            self.cfg["language"] = code
            save_config(self.cfg, d)
            self.root.title(self.t("app_title"))
            if self.active_page == "settings":
                self.show_settings()
            elif self.active_page == "setup":
                self.show_setup()
            elif self.active_page == "phone":
                self.show_phone()
            else:
                self.show_home()

        def _make_menu_btn(self, parent: tk.Widget, text: str, cmd, primary: bool = False) -> tk.Button:
            bg = ACCENT_AMBER if primary else BG_CARD
            fg = "#09101C" if primary else FG_PRIMARY
            b = tk.Button(
                parent,
                text=text,
                command=cmd,
                bg=bg,
                fg=fg,
                activebackground=ACCENT_CYAN,
                activeforeground="#06101E",
                relief="flat",
                anchor="w",
                padx=18,
                pady=11,
                font=("Segoe UI", 11, "bold" if primary else "normal"),
                cursor="hand2",
            )
            b.pack(fill="x", pady=4)
            self.menu_buttons.append(b)
            return b

        def _highlight_menu(self) -> None:
            for i, b in enumerate(self.menu_buttons):
                is_first = i == 0
                if i == self.menu_index:
                    b.configure(
                        bg=ACCENT_AMBER if is_first else BG_CARD_HI,
                        fg="#09101C" if is_first else ACCENT_CYAN,
                    )
                else:
                    b.configure(
                        bg="#C97D28" if is_first else BG_CARD,
                        fg="#09101C" if is_first else FG_PRIMARY,
                    )

        def _nav(self, delta: int) -> None:
            if self.active_page != "home" or not self.menu_buttons:
                return
            self.menu_index = (self.menu_index + delta) % len(self.menu_buttons)
            self._highlight_menu()

        def _activate(self) -> None:
            if self.active_page == "home" and self.menu_buttons:
                self.menu_buttons[self.menu_index].invoke()

        def show_home(self) -> None:
            self.active_page = "home"
            self._clear()
            self._header(self.frame)

            body = tk.Frame(self.frame, bg=BG_MAIN)
            body.pack(fill="both", expand=True, padx=28, pady=10)

            # Left menu column
            col_l = tk.Frame(body, bg=BG_MAIN, width=360)
            col_l.pack(side="left", fill="y", padx=(0, 22))
            col_l.pack_propagate(False)

            meta = self._build_meta()
            is_running = self.game_proc is not None and self.game_proc.poll() is None

            if is_running:
                self._make_menu_btn(col_l, self.t("menu_stop"), self.stop_game, primary=True)
            else:
                self._make_menu_btn(col_l, self.t("menu_play"), self.play_or_setup, primary=True)
            self._make_menu_btn(col_l, self.t("menu_setup"), self.show_setup)
            self._make_menu_btn(col_l, self.t("menu_settings"), self.show_settings)
            self._make_menu_btn(col_l, self.t("menu_phone"), self.show_phone)
            self._make_menu_btn(col_l, self.t("menu_shortcut"), self.make_shortcut)
            self._make_menu_btn(col_l, self.t("menu_report"), self.make_report)
            self._make_menu_btn(col_l, self.t("menu_log"), self.toggle_log)
            self._make_menu_btn(col_l, self.t("menu_quit"), self._on_close)
            self._highlight_menu()

            # Right status & feature summary card
            col_r = tk.Frame(body, bg=BG_CARD, highlightbackground=BORDER, highlightthickness=1)
            col_r.pack(side="left", fill="both", expand=True)

            if self.task_proc is not None and self.task_proc.poll() is None:
                st_text = self.t("status_building")
                st_col = ACCENT_AMBER
            elif is_running:
                reg = (meta or {}).get("game_id", str(self.cfg.get("region", "jp")).upper())
                st_text = self.t("status_running", region=reg)
                st_col = ACCENT_GREEN
            elif meta is not None:
                reg = meta.get("title") or meta.get("game_id") or "Ready"
                st_text = self.t("status_ready", region=reg)
                st_col = ACCENT_GREEN
            else:
                st_text = self.t("status_not_built")
                st_col = ACCENT_AMBER

            tk.Label(
                col_r,
                text=st_text,
                bg=BG_CARD,
                fg=st_col,
                font=("Segoe UI", 11, "bold"),
                wraplength=480,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=20, pady=(20, 12))

            # Build & active settings summary
            crt_summary = str(self.cfg.get("crt_filter", "raw"))
            if self.cfg.get("scanlines"):
                crt_summary += f" + scanlines ({int(float(self.cfg.get('scanline_strength', 0.45)) * 100)}%)"
            rumble_summary = (
                f"ON ({self.cfg.get('rumble_strength', 100)}%)"
                if self.cfg.get("rumble", True)
                else "OFF"
            )
            summary_rows = [
                (self.t("lbl_region"), (meta or {}).get("game_id", str(self.cfg.get("region", "jp")).upper())),
                (self.t("lbl_renderer"), f"{self.cfg.get('renderer')} · {self.cfg.get('supersample')}x · {self.cfg.get('aspect_ratio')} · {self.cfg.get('antialiasing_mode', 'off')}"),
                (self.t("lbl_crt"), crt_summary),
                (self.t("lbl_tex"), f"{self.cfg.get('texture_filtering')} · AF {self.cfg.get('anisotropic_filtering')}x · V-Sync {self.cfg.get('vsync')}"),
                (self.t("lbl_ctrl"), f"{self.cfg.get('controller_mode')} · Rumble {rumble_summary}"),
                (self.t("lbl_audio_buf"), f"{self.cfg.get('audio_buffer_ms')} ms"),
            ]
            if meta and meta.get("overlay_count"):
                summary_rows.append(
                    ("Static AOT", f"Boot EXE ({meta.get('exe_seeds', 0)} seeds) + {meta.get('overlay_count')} Overlays ({meta.get('overlay_seeds', 0)} seeds)")
                )
            for k, v in summary_rows:
                row = tk.Frame(col_r, bg=BG_CARD)
                row.pack(fill="x", padx=20, pady=4)
                tk.Label(row, text=k, bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 10), width=20, anchor="w").pack(side="left")
                tk.Label(row, text=str(v), bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 10, "bold"), anchor="w").pack(side="left")

            # Quick folder shortcuts (Saves & Keybinds / Runtime)
            qbar = tk.Frame(col_r, bg=BG_CARD)
            qbar.pack(fill="x", padx=20, pady=(14, 4))
            tk.Button(
                qbar,
                text=self.t("btn_open_saves"),
                command=lambda: self._open_folder(runtime_dir(d) / "saves"),
                bg=BG_CARD_HI,
                fg=ACCENT_CYAN,
                relief="flat",
                padx=12,
                pady=6,
                font=("Segoe UI", 9),
                cursor="hand2",
            ).pack(side="left", padx=(0, 8))
            tk.Button(
                qbar,
                text=self.t("btn_open_config"),
                command=lambda: self._open_folder(runtime_dir(d)),
                bg=BG_CARD_HI,
                fg=FG_PRIMARY,
                relief="flat",
                padx=12,
                pady=6,
                font=("Segoe UI", 9),
                cursor="hand2",
            ).pack(side="left")

            # Gamepad footer bar
            self.pad_label = tk.Label(
                col_r,
                text=self.t("pad_connected") if self.pad.connected else self.t("pad_none"),
                bg=BG_CARD,
                fg=ACCENT_CYAN if self.pad.connected else FG_MUTED,
                font=("Segoe UI", 9),
                anchor="w",
            )
            self.pad_label.pack(side="bottom", fill="x", padx=20, pady=16)

        def show_setup(self) -> None:
            self.active_page = "setup"
            self._clear()
            self._header(self.frame)

            card = tk.Frame(self.frame, bg=BG_CARD, highlightbackground=BORDER, highlightthickness=1)
            card.pack(fill="both", expand=True, padx=28, pady=12)

            tk.Label(card, text=self.t("setup_title"), bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=20, pady=(18, 6))
            tk.Label(card, text=self.t("setup_hint"), bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 10), justify="left").pack(anchor="w", padx=20, pady=(0, 14))

            disc_var = tk.StringVar(value=str(self.cfg.get("disc_path", "")))
            row = tk.Frame(card, bg=BG_CARD)
            row.pack(fill="x", padx=20, pady=6)
            entry = tk.Entry(row, textvariable=disc_var, bg=BG_INPUT, fg=FG_PRIMARY, insertbackground=ACCENT_CYAN, relief="flat", font=("Consolas", 10))
            entry.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))

            probe_lbl = tk.Label(card, text="", bg=BG_CARD, fg=ACCENT_GREEN, font=("Segoe UI", 10), justify="left")
            probe_lbl.pack(anchor="w", padx=20, pady=(6, 10))

            def verify_and_show(p_str: str) -> None:
                if not p_str:
                    return
                try:
                    res = probe_disc(Path(p_str))
                    probe_lbl.configure(
                        text=f"OK: {res.region.title} [{res.region.game_id}] ({res.source_kind}) · {res.overlay_count} overlays ({res.overlay_total_bytes:,} B)",
                        fg=ACCENT_GREEN,
                    )
                except Exception as exc:
                    probe_lbl.configure(text=f"Error: {exc}", fg=ACCENT_RED)

            def browse() -> None:
                p = filedialog.askopenfilename(
                    title=self.t("setup_title"),
                    filetypes=[
                        ("PlayStation Disc / PBP", "*.cue *.bin *.iso *.pbp"),
                        ("All Files", "*.*"),
                    ],
                )
                if p:
                    disc_var.set(p)
                    verify_and_show(p)

            def auto_scan() -> None:
                hits = scan_candidate_discs()
                for h in hits:
                    try:
                        probe_disc(h)
                        disc_var.set(str(h))
                        verify_and_show(str(h))
                        return
                    except Exception:
                        continue
                probe_lbl.configure(text=self.t("setup_no_disc"), fg=ACCENT_AMBER)

            tk.Button(row, text=self.t("setup_browse"), command=browse, bg=BG_CARD_HI, fg=FG_PRIMARY, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="left", padx=3)
            tk.Button(row, text=self.t("setup_scan"), command=auto_scan, bg=BG_CARD_HI, fg=ACCENT_CYAN, relief="flat", padx=12, pady=6, cursor="hand2").pack(side="left", padx=3)

            if disc_var.get():
                verify_and_show(disc_var.get())

            def start_build() -> None:
                p_str = disc_var.get().strip()
                if not p_str:
                    messagebox.showwarning(self.t("app_title"), self.t("setup_no_disc"))
                    return
                try:
                    probe_disc(Path(p_str))
                except Exception as exc:
                    messagebox.showerror(self.t("app_title"), str(exc))
                    return
                self._ensure_log_shown()
                self._run_bg_task([
                    sys.executable,
                    str(ROOT / "tools" / "dra_setup.py"),
                    "setup",
                    "--disc", p_str,
                    "--data-dir", str(d),
                ])
                self.show_home()

            btns = tk.Frame(card, bg=BG_CARD)
            btns.pack(side="bottom", fill="x", padx=20, pady=20)
            tk.Button(btns, text=self.t("setup_build"), command=start_build, bg=ACCENT_AMBER, fg="#09101C", font=("Segoe UI", 11, "bold"), relief="flat", padx=18, pady=9, cursor="hand2").pack(side="left", padx=(0, 10))
            tk.Button(btns, text=self.t("back"), command=self.show_home, bg=BG_CARD_HI, fg=FG_PRIMARY, relief="flat", padx=16, pady=9, cursor="hand2").pack(side="left")

        def show_settings(self) -> None:
            self.active_page = "settings"
            self._clear()
            self._header(self.frame)

            card = tk.Frame(self.frame, bg=BG_CARD, highlightbackground=BORDER, highlightthickness=1)
            card.pack(fill="both", expand=True, padx=28, pady=10)

            grid = tk.Frame(card, bg=BG_CARD)
            grid.pack(fill="both", expand=True, padx=22, pady=16)
            self.setting_vars = {}

            fields = [
                ("renderer", self.t("lbl_renderer"), "choice"),
                ("supersample", self.t("lbl_res"), "choice"),
                ("aspect_ratio", self.t("lbl_aspect"), "choice"),
                ("vsync", self.t("lbl_vsync"), "choice"),
                ("texture_filtering", self.t("lbl_tex"), "choice"),
                ("anisotropic_filtering", self.t("lbl_af"), "choice"),
                ("antialiasing_mode", self.t("lbl_aa"), "choice"),
                ("crt_filter", self.t("lbl_crt"), "choice"),
                ("scanlines", self.t("lbl_scanlines"), "bool"),
                ("scanline_strength", self.t("lbl_scanline_str"), "choice"),
                ("window_width", self.t("lbl_width"), "choice"),
                ("geometry_correction", self.t("lbl_pgxp"), "bool"),
                ("pgxp_depth_buffer", self.t("lbl_pgxp_depth"), "bool"),
                ("controller_mode", self.t("lbl_ctrl"), "choice"),
                ("deadzone", self.t("lbl_deadzone"), "choice"),
                ("rumble", self.t("lbl_rumble"), "bool"),
                ("rumble_strength", self.t("lbl_rumble_str"), "choice"),
                ("audio_buffer_ms", self.t("lbl_audio_buf"), "choice"),
                ("skip_launcher", self.t("lbl_skip_launcher"), "bool"),
            ]

            rows_per_col = 10
            for idx, (key, label, kind) in enumerate(fields):
                r = idx % rows_per_col
                c = (idx // rows_per_col) * 2
                tk.Label(grid, text=label, bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 9), anchor="w").grid(
                    row=r, column=c, sticky="w", padx=(0, 10), pady=4
                )
                if kind == "bool":
                    v = tk.BooleanVar(value=bool(self.cfg.get(key, False)))
                    self.setting_vars[key] = v
                    tk.Checkbutton(
                        grid, variable=v, bg=BG_CARD, fg=FG_PRIMARY, selectcolor=BG_INPUT,
                        activebackground=BG_CARD, cursor="hand2",
                    ).grid(row=r, column=c + 1, sticky="w", padx=(0, 28), pady=4)
                else:
                    opts = [str(x) for x in CHOICES[key]]
                    v = tk.StringVar(value=str(self.cfg.get(key, DEFAULTS[key])))
                    self.setting_vars[key] = v
                    om = tk.OptionMenu(grid, v, *opts)
                    om.configure(bg=BG_INPUT, fg=FG_PRIMARY, activebackground=BG_CARD_HI, activeforeground=ACCENT_CYAN, relief="flat", highlightthickness=1, highlightbackground=BORDER, width=13, font=("Segoe UI", 9))
                    om["menu"].configure(bg=BG_INPUT, fg=FG_PRIMARY)
                    om.grid(row=r, column=c + 1, sticky="w", padx=(0, 28), pady=4)

            tk.Label(
                card,
                text=self.t("crt_gl_hint"),
                bg=BG_CARD,
                fg=ACCENT_CYAN,
                font=("Segoe UI", 9),
                anchor="w",
            ).pack(fill="x", padx=22, pady=(0, 4))

            def do_save() -> None:
                for key, var in self.setting_vars.items():
                    raw = var.get()
                    if key in ("anisotropic_filtering", "window_width", "audio_buffer_ms", "deadzone", "rumble_strength"):
                        self.cfg[key] = int(float(raw))
                    elif key in ("supersample", "scanline_strength"):
                        self.cfg[key] = float(raw)
                    elif key == "geometry_correction":
                        self.cfg[key] = bool(raw)
                        self.cfg["perspective_texturing"] = bool(raw)
                        self.cfg["pgxp_color_correction"] = bool(raw)
                    elif key in ("scanlines", "pgxp_depth_buffer", "rumble", "skip_launcher"):
                        self.cfg[key] = bool(raw)
                    else:
                        self.cfg[key] = raw
                save_config(self.cfg, d)
                self._append_log(self.t("saved_ok") + "\n")
                self.show_home()

            def do_reset() -> None:
                lang = self.lang
                disc = self.cfg.get("disc_path", "")
                reg = self.cfg.get("region", "jp")
                self.cfg = dict(DEFAULTS)
                self.cfg["language"] = lang
                self.cfg["disc_path"] = disc
                self.cfg["region"] = reg
                save_config(self.cfg, d)
                self.show_settings()

            btns = tk.Frame(card, bg=BG_CARD)
            btns.pack(side="bottom", fill="x", padx=22, pady=16)
            tk.Button(btns, text=self.t("save"), command=do_save, bg=ACCENT_AMBER, fg="#09101C", font=("Segoe UI", 10, "bold"), relief="flat", padx=16, pady=8, cursor="hand2").pack(side="left", padx=(0, 8))
            tk.Button(btns, text=self.t("reset"), command=do_reset, bg=BG_CARD_HI, fg=FG_MUTED, relief="flat", padx=14, pady=8, cursor="hand2").pack(side="left", padx=(0, 8))
            tk.Button(btns, text=self.t("back"), command=self.show_home, bg=BG_CARD_HI, fg=FG_PRIMARY, relief="flat", padx=14, pady=8, cursor="hand2").pack(side="left")

        def show_phone(self) -> None:
            self.active_page = "phone"
            self._clear()
            self._header(self.frame)

            card = tk.Frame(self.frame, bg=BG_CARD, highlightbackground=BORDER, highlightthickness=1)
            card.pack(fill="both", expand=True, padx=28, pady=12)
            tk.Label(card, text=self.t("menu_phone"), bg=BG_CARD, fg=FG_PRIMARY, font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=20, pady=(18, 8))
            tk.Label(card, text=self.t("phone_hint"), bg=BG_CARD, fg=FG_MUTED, font=("Segoe UI", 10), wraplength=760, justify="left").pack(anchor="w", padx=20, pady=(0, 14))

            def start_push() -> None:
                disc = str(self.cfg.get("disc_path", "")).strip()
                if not disc or not Path(disc).is_file():
                    messagebox.showwarning(self.t("app_title"), self.t("setup_no_disc"))
                    self.show_setup()
                    return
                self._ensure_log_shown()
                self._run_bg_task([
                    sys.executable,
                    str(ROOT / "tools" / "dra_setup.py"),
                    "phone",
                    "--disc", disc,
                    "--data-dir", str(d),
                ])
                self.show_home()

            btns = tk.Frame(card, bg=BG_CARD)
            btns.pack(side="bottom", fill="x", padx=20, pady=20)
            tk.Button(btns, text=self.t("phone_start"), command=start_push, bg=ACCENT_AMBER, fg="#09101C", font=("Segoe UI", 11, "bold"), relief="flat", padx=18, pady=9, cursor="hand2").pack(side="left", padx=(0, 10))
            tk.Button(btns, text=self.t("back"), command=self.show_home, bg=BG_CARD_HI, fg=FG_PRIMARY, relief="flat", padx=14, pady=9, cursor="hand2").pack(side="left")

        def play_or_setup(self) -> None:
            if not game_binary_path(d).is_file():
                self.show_setup()
                return
            self._ensure_log_shown()
            cmd = [sys.executable, str(ROOT / "tools" / "dra_setup.py"), "play", "--data-dir", str(d)]
            self._append_log("$ " + " ".join(cmd) + "\n")
            self.game_proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
            )
            threading.Thread(target=self._pump_proc, args=(self.game_proc,), daemon=True).start()
            self.show_home()

        def stop_game(self) -> None:
            if self.game_proc and self.game_proc.poll() is None:
                self.game_proc.terminate()
            self.game_proc = None
            self.show_home()

        def make_shortcut(self) -> None:
            p = create_shortcut(d)
            messagebox.showinfo(self.t("app_title"), self.t("shortcut_ok", path=p))

        def make_report(self) -> None:
            p = create_bug_report(d)
            messagebox.showinfo(self.t("app_title"), self.t("report_ok", path=p))

        def _open_folder(self, folder: Path) -> None:
            folder.mkdir(parents=True, exist_ok=True)
            if os.name == "nt":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(folder)])
            else:
                subprocess.Popen(["xdg-open", str(folder)])

        def toggle_log(self) -> None:
            if self.log_visible:
                self.log_frame.pack_forget()
                self.log_visible = False
            else:
                self.log_frame.pack(fill="x", side="bottom")
                self.log_visible = True

        def _ensure_log_shown(self) -> None:
            if not self.log_visible:
                self.toggle_log()

        def _append_log(self, text: str) -> None:
            self.log_text.insert("end", text)
            self.log_text.see("end")

        def _pump_proc(self, proc: subprocess.Popen) -> None:
            if proc.stdout:
                for line in proc.stdout:
                    self.log_queue.put(line)
            rc = proc.wait()
            self.log_queue.put(f"[process exited with code {rc}]\n")

        def _run_bg_task(self, cmd: List[str]) -> None:
            if self.task_proc and self.task_proc.poll() is None:
                return
            self._append_log("$ " + " ".join(cmd) + "\n")
            self.task_proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1
            )
            threading.Thread(target=self._pump_proc, args=(self.task_proc,), daemon=True).start()

        def _tick(self) -> None:
            drained = False
            while True:
                try:
                    line = self.log_queue.get_nowait()
                    self._append_log(line)
                    drained = True
                except queue.Empty:
                    break
            if drained and self.active_page == "home":
                if self.task_proc and self.task_proc.poll() is not None:
                    self.task_proc = None
                    self.show_home()
                elif self.game_proc and self.game_proc.poll() is not None:
                    self.game_proc = None
                    self.show_home()

            for ev in self.pad.poll():
                if ev == "up":
                    self._nav(-1)
                elif ev == "down":
                    self._nav(1)
                elif ev == "accept":
                    self._activate()
                elif ev == "back" and self.active_page != "home":
                    self.show_home()
            if self.active_page == "home" and hasattr(self, "pad_label") and self.pad_label.winfo_exists():
                self.pad_label.configure(
                    text=self.t("pad_connected") if self.pad.connected else self.t("pad_none"),
                    fg=ACCENT_CYAN if self.pad.connected else FG_MUTED,
                )
            self.root.after(80, self._tick)

        def _on_close(self) -> None:
            if self.game_proc and self.game_proc.poll() is None:
                self.game_proc.terminate()
            self.root.destroy()

    root = tk.Tk()
    LauncherApp(root)
    root.mainloop()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--play", action="store_true", help="Launch the game directly (Steam Deck Game Mode)")
    ap.add_argument("--launcher", action="store_true", help="Force opening the launcher UI even if skip_launcher is enabled")
    ap.add_argument("--data-dir", type=Path, default=None)
    args, rest = ap.parse_known_args()

    d = args.data_dir or user_data_dir()
    cfg = load_config(d)
    if (args.play or (cfg.get("skip_launcher") and not args.launcher)) and game_binary_path(d).is_file():
        return play_game(data_dir=d, extra_args=rest)
    return launch_gui(data_dir=args.data_dir)


if __name__ == "__main__":
    raise SystemExit(main())
