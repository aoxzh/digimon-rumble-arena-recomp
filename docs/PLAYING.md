# Playing Guide

## First Launch & Memory Card Prompt

On first boot with a blank memory card (`saves/card1.mcd`), the game checks for existing save data and displays:
- **JP**: `『デジモンテイマーズ バトルエボリューション』のデータがみつかりませんでした。`
- **US**: `"DIGIMON RUMBLE ARENA" data not found.`

This is standard PlayStation behavior — press **Cross (✕ / A)** to dismiss and proceed to the title screen and mode select menu.

## Controls

### Gamepad & DualShock Rumble (Windows, Linux, Steam Deck, Android)
- **D-Pad / Left Stick**: Move
- **A / Cross (✕)**: Confirm / Jump
- **B / Circle (◯)**: Cancel / Special
- **X / Square (□)**: Attack
- **Y / Triangle (△)**: Guard / Throw
- **L1 / R1 / L2 / R2**: Evolution / Special triggers
- **Start / Select**: Pause / Menu
- **Controller Mode**: Defaults to **DualShock Analog** (`default_mode = "analog"`) so PS1 DualShock vibration motors work out of the box. You can adjust **Rumble On/Off**, **Rumble Strength (25%–100%)**, and **Stick Deadzone** in the launcher settings.

On **Steam Deck**, the built-in controller binds automatically via SDL3 HIDAPI (`p1_device = "auto"`). Use **Create Steam / Desktop Shortcut** in the launcher to generate a `--play` entry for Steam Game Mode.

### Video, Resolution & CRT Filters
- **Internal Resolution**: 1x–4x supersampling (`supersample`), Aspect Ratio (`4:3`, `16:9`, `21:9`), Texture Filtering (`nearest`, `bilinear`, `xbr`), Anisotropic Filtering (1x–16x), V-Sync (`on`/`off`/`adaptive`/`vrr`), and PGXP geometry + depth correction.
- **CRT Filters & Scanlines**: Choose **RAW**, **CRT**, **Trinitron** (RGB aperture grille), or **Composite**, plus independent **Scanlines** and **Scanline Strength** (`0.25`–`0.85`).
  - On **Desktop (Windows / Linux)**, CRT shaders, Scanlines, and **FXAA / FXAA HQ** anti-aliasing run natively in the OpenGL renderer (selected by default).
  - On **Android (Vulkan)**, CRT / Trinitron / Composite and Scanlines run via a lightweight hardware-accelerated overlay (`CrtOverlayView`) with zero frame-readback overhead, switchable live mid-game!

### Android Touch Controls & Foldable Support (`VirtualPadView`)
- Automatically adapts to both standard 20:9 phones and near-square foldable inner screens (such as **Samsung Galaxy Z Fold** devices), including seamless resize when folding/unfolding.
- Includes **D-Pad / Left Analog Stick**, **Face buttons**, **L1/R1/L2/R2**, **START/SELECT**, and real-time **DualShock game rumble** routed to the phone's linear vibration motor.
- Automatically hides whenever a Bluetooth or USB controller is connected.
- Tap the top-center menu icon on the overlay to live-toggle **CRT Filter**, **Scanlines**, **Game Rumble**, **Touch Haptics**, **Left Stick**, **Opacity**, **Button Size**, or **Quit**.

## Troubleshooting

Click **Bug Report (.zip)** inside the desktop launcher to generate a diagnostic archive containing your `launcher_config.json`, `game.toml`, system info, and runtime logs — with **zero** copyrighted game files attached.
