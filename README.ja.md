# デジモンテイマーズ バトルエボリューション Recomp（Digimon Rumble Arena Recomp）— Windows · Linux / Steam Deck · Android ネイティブ移植版

<p align="center">
  <img src="tools/launcher_assets/icon.png" width="128" alt="Digimon Rumble Arena Recomp アイコン">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <b>日本語</b>
</p>

> **作者の X (Twitter): [@aoxzh](https://x.com/aoxzh)** で進捗や最新リリースを発信しています。

**PS1 名作対戦アクション『デジモンテイマーズ バトルエボリューション』（日本版 `SLPS-03357`）および北米版『Digimon Rumble Arena』（`SLUS-01404`）を、Windows・Linux / Steam Deck・Android 上でネイティブ動作させる静的再コンパイル移植プロジェクトです。**

ブート実行ファイルだけでなく、**`A.VFS` に格納された全 13 個のコードオーバーレイ**（`movie.bin`、`title.bin`、`game.bin`、`st00.bin`–`st09.bin`）をすべて事前に C へ静的再コンパイルし、x86-64 / ARM64 ネイティブバイナリへビルドします。**エミュレーター不使用、市販 BIOS 不要、ゲームデータ一切不含**。ご自身で所有するディスクイメージ（`.bin/.cue` / `.iso` / 非暗号化 PSX2PSP `.pbp`）をご用意ください。

<p align="center">
  <img src="docs/images/gameplay-title.png" width="49%" alt="Digimon Rumble Arena Recomp — ネイティブフレームバッファ（タイトル画面）">
  <img src="docs/images/gameplay-battle.png" width="49%" alt="Digimon Rumble Arena Recomp — ネイティブフレームバッファ（3D バトル画面：アグモン vs パタモン）">
</p>

<p align="center">
  <img src="docs/images/android-launcher.png" width="32%" alt="Android ARM64 ランチャー（D-Ark アイコン＆映像・CRT・振動設定）">
  <img src="docs/images/android-battle-crt.png" width="32%" alt="Android 折りたたみ端末 Vulkan 2x 実機 3D バトル（Trinitron CRT フィルター＋走査線＋仮想パッド）">
  <img src="docs/images/android-quick-settings.png" width="32%" alt="ゲーム内クイック設定（CRT・走査線・DualShock 振動リアルタイム切替）">
</p>

---

## 主な特徴

- **全 13 オーバーレイを含む 100% 静的 AOT カバレッジ**：`A.VFS` (`VFS2`/`ZP00`+zlib) から全 13 オーバーレイを自動展開し静的リンク（日本版ブート EXE 2,163 関数 + オーバーレイ 26,651 関数エントリ / 北米版 26,516 関数エントリ、未対応命令 0）。
- **日本版 (`SLPS-03357`)・北米版 (`SLUS-01404`) 両対応**：SHA-1 検証付きの自動判別。`.bin/.cue`、`.iso`、非暗号化 `.pbp` をそのまま読み込み可能。
- **デスクトップ＆Android ランチャー（折りたたみスマホ対応）**：
  - コントローラー操作対応のデスクトップランチャー（英語・中国語・日本語）、セーブ/キー設定フォルダ直開き、次回自動起動、Steam Deck Game Mode (`--play`) ショートカット生成、USB/ADB 経由での **Android 端末へ送信** 機能を搭載。
  - Android ランチャー＆折りたたみ大画面（Galaxy Z Fold など）対応の仮想パッド（L1/R1/L2/R2、透過度・サイズ・ゲーム振動・CRT/走査線リアルタイム切替・スティック切替・物理コントローラー接続時の自動非表示）。
- **ネイティブ高画質・CRT フィルター・DualShock 振動**：OpenGL / Vulkan、1x–4x 内部解像度スケール、4:3 / 16:9 / 21:9、FXAA / FXAA HQ、異方性フィルタリング、PGXP ジオメトリ＆深度補正、**CRT / Trinitron / Composite フィルター＆走査線**（デスクトップ OpenGL シェーダー + Android Vulkan 向け軽量 `CrtOverlayView`）、**DualShock 振動＆Android ハプティクス連携**（強度 25%–100% 調整・デッドゾーン設定）、120Hz 環境での 59.94Hz ペーシング。

---

## クイックスタート

```bash
git clone https://github.com/aoxzh/digimon-rumble-arena-recomp.git
cd digimon-rumble-arena-recomp

# psxrecomp を取得し、最適化パッチを適用
python3 tools/dra_fetch_framework.py

# 所有ディスクからブート EXE + 全13オーバーレイを静的再コンパイル＆ビルド
python3 tools/dra_setup.py setup --disc "/path/to/DigimonTamers.cue"

# 起動（GUI ランチャーは python3 tools/dra_launcher.py）
python3 tools/dra_setup.py play
```

リリースアーカイブは [GitHub Releases](https://github.com/aoxzh/digimon-rumble-arena-recomp/releases) から Windows / Linux / Android 向けパッケージを取得できます。

---

## 謝辞とライセンス

- **本リポジトリのオリジナルコード**は **[Apache License 2.0](LICENSE)** で公開されています。
- **謝辞：[`RetroPortingToolKit/psxrecomp`](https://github.com/RetroPortingToolKit/psxrecomp)**（Matthew Stanley 氏およびコントリビューターの皆様）。本プロジェクトはビルド時に取得する `psxrecomp`（**PolyForm Noncommercial License 1.0.0**）の静的再コンパイラおよび PS1 ランタイムに支えられています。`psxrecomp` をリンクしたビルド成果物には同非商用ライセンスが適用されます。
- **OpenBIOS**（MIT）、**SDL3**（zlib）。詳細は [NOTICE](NOTICE) および [docs/LICENSING.md](docs/LICENSING.md) をご覧ください。
