# 数码宝贝格斗进化 Recomp（Digimon Rumble Arena Recomp）— Windows · Linux / Steam Deck · Android 原生移植版

<p align="center">
  <img src="tools/launcher_assets/icon.png" width="128" alt="Digimon Rumble Arena Recomp 图标">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b> · <a href="README.ja.md">日本語</a>
</p>

> **关注作者 X (Twitter): [@aoxzh](https://x.com/aoxzh)** 获取更新进度与更多原生重编译移植作品。

**在 Windows、Linux / Steam Deck 和 Android 上原生运行 PS1 经典格斗游戏《数码宝贝格斗进化》（日版 `SLPS-03357` *Digimon Tamers: Battle Evolution*）与美版 *Digimon Rumble Arena*（`SLUS-01404`）。**

本作通过静态重编译技术，将 PS1 主程序 **以及 `A.VFS` 中的全部 13 个场景代码 Overlay**（`movie.bin`、`title.bin`、`game.bin`、`st00.bin`–`st09.bin`）提前翻译为 C 并编译为本机 x86-64 / ARM64 程序。**没有任何模拟器参与，无需零售 BIOS，本仓库不含任何游戏版权文件**——请使用您合法持有的游戏镜像（支持 `.bin/.cue`、`.iso` 及未加密 PSX2PSP `.pbp`）。

<p align="center">
  <img src="docs/images/gameplay-title.png" width="49%" alt="Digimon Rumble Arena Recomp — 无头原生帧缓冲截图（标题界面）">
  <img src="docs/images/gameplay-battle.png" width="49%" alt="Digimon Rumble Arena Recomp — 无头原生帧缓冲截图（3D 瀑布洞窟对战：亚古兽 vs 巴达兽）">
</p>

<p align="center">
  <img src="docs/images/android-launcher.png" width="32%" alt="Android ARM64 启动器（全新 D-Ark 图标与完整分辨率/CRT/震动设置）">
  <img src="docs/images/android-battle-crt.png" width="32%" alt="Android 折叠屏 Vulkan 2x 实机 3D 战斗（索尼特丽珑 Trinitron CRT 滤镜 + 扫描线 + 折叠屏手柄）">
  <img src="docs/images/android-quick-settings.png" width="32%" alt="游戏内快捷菜单实时切换 CRT 滤镜、扫描线与 DualShock 震动">
</p>

---

## 核心特性

- **100% 静态重编译覆盖（主程序 + 全部 13 个 `A.VFS` Overlay）**：自动解包 `A.VFS` (`VFS2`/`ZP00`+zlib) 中的全部 13 个动态代码模块并静态链接进可执行文件（日版 `2,163` 主程序函数 + `26,651` Overlay 函数入口 / 美版 `26,516` Overlay 函数入口，`0` 条未支持指令），PC 与安卓首帧起即全速原生运行。
- **日版 + 美版双版本自动识别**：同时支持日版 `SLPS-03357`（《数码宝贝格斗进化》）与美版 `SLUS-01404`（*Digimon Rumble Arena*），自动校验 SHA-1，直接兼容 `.bin/.cue`、`.iso` 与未加密 `.pbp`。
- **桌面端 & 安卓端图形启动器（含折叠屏深度适配）**：
  - 桌面启动器支持 Windows、Linux 和 Steam Deck，支持手柄（十字键 / A / B）+ 键鼠导航、中英日三语切换、首次导入镜像自动构建、一键打开存档/键位目录、下次自动直启、`--play` 直进 Steam 游戏模式、一键打包零游戏文件 Bug 报告，以及 USB/无线 ADB **一键推送到安卓手机**。
  - 安卓端内置全新 D-Ark 暴龙机自适应图标与完整设置启动器，虚拟手柄 (`VirtualPadView`) 深度适配常规手机与 **三星 Galaxy Z Fold 等折叠屏大屏**，支持 L1/R1/L2/R2、中英日快捷设置面板、游戏内实时切换 CRT/扫描线，接上蓝牙或 USB 手柄自动隐藏。
- **全平台画质增强、CRT 滤镜与 DualShock 震动**：
  - 支持 1x–4x 内部分辨率超采样、4:3 / 16:9 / 21:9 比例、FXAA / FXAA HQ 抗锯齿、各向异性过滤、PGXP 几何与深度缓冲校正、120Hz 高刷屏 59.94Hz 精准帧步调。
  - **CRT / Trinitron 索尼特丽珑光栅 / Composite 复合滤镜 + 可调扫描线**：桌面端默认通过 OpenGL 原生着色器渲染，Android Vulkan 端通过零回读硬件加速 `CrtOverlayView` 实时叠层渲染。
  - **真 DualShock 手柄震动 & 手机马达联动**：默认开启 DualShock 模拟模式，支持震动开关、25%–100% 震动强度与摇杆死区调节；Android 端通过 JNI 实时轮询游戏双马达并驱动手机线性马达震动。

---

## 快速开始

### 方式一：下载 Release 发行包（推荐）

1. 在 [GitHub Releases](https://github.com/aoxzh/digimon-rumble-arena-recomp/releases) 下载对应平台包：
   - **Windows x64**：`DigimonRumbleArenaRecomp-<ver>-windows-x64.zip`
   - **Linux / Steam Deck**：`DigimonRumbleArenaRecomp-<ver>-linux-x86_64.tar.gz`
   - **Android ARM64**：`DigimonRumbleArenaRecomp-<ver>-android-arm64.apk`
2. 解压后运行启动器：
   - **Windows**：双击 `scripts/launch-windows.bat`
   - **Linux / Steam Deck**：运行 `./scripts/launch-linux.sh`（Steam 游戏模式可加 `--play`）
3. 点击 **导入镜像 / 一键构建**，选择你自己的日版或美版镜像，等待构建完成后点击 **开始游戏**。

### 方式二：从源码构建

```bash
git clone https://github.com/aoxzh/digimon-rumble-arena-recomp.git
cd digimon-rumble-arena-recomp

# 拉取固定版本的 psxrecomp 并应用本项目优化补丁
python3 tools/dra_fetch_framework.py

# 解包镜像、全量静态重编译主程序 + 13 个 Overlay 并构建原生程序
python3 tools/dra_setup.py setup --disc "/path/to/DigimonTamers.cue"

# 启动游戏（或运行 python3 tools/dra_launcher.py 打开图形启动器）
python3 tools/dra_setup.py play
```

---

## 致谢与开源协议

- **本仓库全部原创代码**（镜像 / `PBP` / `A.VFS` 解包器、13 Overlay 全量静态 AOT 管线、桌面与安卓启动器、虚拟手柄、补丁集、CI 工作流与文档）采用 **[Apache License 2.0](LICENSE)** 协议开源。
- **特别致谢 [`RetroPortingToolKit/psxrecomp`](https://github.com/RetroPortingToolKit/psxrecomp)**（Matthew Stanley 及所有贡献者）：本项目基于 `psxrecomp` 的 PS1 静态重编译器与硬件运行时构建（构建时自动拉取，不直接包含在本仓库中）。`psxrecomp` 采用 **PolyForm Noncommercial License 1.0.0** 非商业协议，链接了 `psxrecomp` 的编译产物须遵守其非商业条款。
- **OpenBIOS**（MIT 协议）与 **SDL3**（zlib 协议）均保留各自原协议，详见 [NOTICE](NOTICE) 与 [docs/LICENSING.md](docs/LICENSING.md)。

## 法律声明

本项目为独立、非商业的爱好者静态重编译工程，与万代南梦宫、东映动画、本乡昭由、Hudson Soft 及索尼互动娱乐无任何关联。**本仓库及 Release 均不包含任何游戏镜像、游戏代码或零售 BIOS**，请仅使用您合法拥有的正版备份。
