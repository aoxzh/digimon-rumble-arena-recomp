# Playing Guide

## First Launch & Memory Card Prompt

On first boot with a blank memory card (`saves/card1.mcd`), the game checks for existing save data and displays:
- **JP**: `『デジモンテイマーズ バトルエボリューション』のデータがみつかりませんでした。`
- **US**: `"DIGIMON RUMBLE ARENA" data not found.`

This is standard PlayStation behavior — press **Cross (✕ / A)** to dismiss and proceed to the title screen and mode select menu.

## Controls

### Gamepad (Auto-Bound on Windows, Linux, Steam Deck, Android)
- **D-Pad / Left Stick**: Move
- **A / Cross (✕)**: Confirm / Jump
- **B / Circle (◯)**: Cancel / Special
- **X / Square (□)**: Attack
- **Y / Triangle (△)**: Guard / Throw
- **L1 / R1**: Evolution / Special triggers
- **Start / Select**: Pause / Menu

On **Steam Deck**, the built-in controller binds automatically via SDL3 HIDAPI (`p1_device = "auto"`). Use **Create Steam / Desktop Shortcut** in the launcher to generate a `--play` entry for Steam Game Mode.

### Android Touch Controls (`VirtualPadView`)
- Appears automatically when no physical Bluetooth/USB gamepad is connected; hides automatically the instant a physical gamepad is detected.
- Tap the top-right menu button on the overlay to adjust **opacity**, **button scale**, **haptic vibration**, **D-Pad vs. left analog stick**, or **quit**.

## Troubleshooting

Click **Bug Report (.zip)** inside the desktop launcher to generate a diagnostic archive containing your `launcher_config.json`, `game.toml`, system info, and runtime logs — with **zero** copyrighted game files attached.
