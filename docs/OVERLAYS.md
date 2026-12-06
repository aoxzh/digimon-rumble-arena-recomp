# A.VFS (`VFS2`/`ZP00`) & 13-Overlay Static AOT Pipeline

In *Digimon Rumble Arena* (`SLUS-01404`) and *Digimon Tamers: Battle Evolution* (`SLPS-03357`), roughly 75–80% of the game's MIPS code does **not** reside in the boot executable (`SLPS_033.57` / `SLUS_014.04`). Instead, it lives inside the disc's `A.VFS` archive under `/bin/*.bin` and is decompressed at runtime by the CPU into two fixed RAM overlay windows:

| Overlay | Purpose | JP (`SLPS-03357`) Load VA | JP Inflated Size | US (`SLUS-01404`) Load VA | US Inflated Size |
|---|---|---:|---:|---:|---:|
| `movie.bin` | MDEC/STR movie player | `0x800643E0` | 10,564 B | `0x800643C0` | 10,564 B |
| `title.bin` | Boot logo, title, menus, char/stage select, options | `0x800643E0` | 94,052 B | `0x800643C0` | 90,752 B |
| `game.bin` | Core battle engine & fighter logic | `0x800643E0` | 455,740 B | `0x800643C0` | 456,508 B |
| `st00.bin`–`st09.bin` | All 10 arena stages | `0x800D3820` | 4,080–27,388 B | `0x800D3B00` | 4,080–27,388 B |

## Container Format (`VFS2` + `ZP00`)

`tools/dra_disc.py` implements an original clean-room parser for `A.VFS`:
1. **Header (`0x000`)**: `magic = "VFS2"`, `u32 entry_count`, `u32 data_base_sector`, `u32 toc_zlib_len`.
2. **TOC (`0x800`)**: standard `zlib` stream inflating to `entry_count * 12` bytes of directory/file descriptors followed by a NUL-terminated ASCII string table.
   - Each 12-byte descriptor is `(u32 offset_or_rel_sector, u32 count_or_comp_size, u32 flags_and_name_off)`.
   - Bit `0x08000000` marks a directory; otherwise the entry is a file starting at sector `(rel_sector + data_base_sector) * 2048`.
3. **Member Payload (`ZP00`)**: `magic = "ZP00"`, `u32 uncompressed_size`, followed by a standard `zlib` stream.

## Why Static AOT Beats Runtime Interpretation

Previously, recompiling only the boot EXE forced all 13 overlays onto the runtime `dirty_ram` interpreter — causing severe CPU load on Android (which lacks a runtime host compiler) and audio underruns on Steam Deck until hundreds of runtime shards accumulated.

With `tools/dra_disc.py` + `psxrecomp/tools/compile_overlays.py --static`:
- All 13 overlays are extracted from the player's own disc, seeded with direct `JAL` targets + GCC 2.95.2 stack prologues + cross-module calls (`EXE -> overlay`, `game.bin -> st00..st09`) + aligned jump/dispatch pointer tables.
- All 13 overlays compile with **0 failures** and **0 unsupported MIPS instructions** into `overlays_static.c` + `overlays_static_0000..0012.c` (`26,651` JP / `26,516` US exact function identities).
- CMake links all 14 static overlay translation units directly into `DigimonRumbleArena` (Windows/Linux) and `libDigimonRumbleArena.so` (Android) via `GAME_OVERLAY_STATIC_C`, giving **native execution from frame 1** on every platform.
