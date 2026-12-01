# Picolauncher
launcher tool for PicoDrive
# PicoDrive Multi-Page Launcher (PicoDrive 多頁式遊戲啟動器)

A lightweight, dynamic, multi-page GUI launcher built in Python for **PicoDrive** (tested with **`PicoDrive-win32-2.05-7cbcd41`**, sourced from the official repository: [https://github.com/notaz/picodrive](https://github.com/notaz/picodrive)). It automatically scans your ROM directories, generates configuration templates, supports custom top-3 ranking, and provides full keyboard and Xbox 360 controller navigation.

專為 **PicoDrive** 模擬器（搭配 **`PicoDrive-win32-2.05-7cbcd41`** 版本測試，模擬器來源：[https://github.com/notaz/picodrive](https://github.com/notaz/picodrive)）打造的輕量化動態多頁式圖形啟動器。程式可自動掃描 ROM 目錄、建立設定檔範本、支援前三名固定排序（`Rank`），並完整支援鍵盤與 Xbox 360 手把操作。

## ✨ Features / 核心特色

* **Hero Showcase & Multi-Page Library / 首頁雙欄精選與無限分頁清單**
  * **Page 1 (Hero Mode)**: Displays up to 2 featured games side-by-side with large posters and descriptions.
  * **Page 2+ (List Mode)**: Displays up to 10 games per page (`1`–`0`) with a live poster preview and description panel, supporting unlimited pages via `Page Up` / `Page Down`.
  * **首頁（精選雙海報模式）**：並排展示最多 2 款主打遊戲的大尺寸封面與介紹，帶來街機般的視覺衝擊。
  * **第 2 頁起（多頁清單模式）**：每頁最多顯示 10 款遊戲（對應數字鍵 `1`–`0`），右側即時預覽封面與說明，透過 `Page Up` / `Page Down` 無上限換頁。

* **Dynamic ROM Scanning / 動態目錄掃描與多格式支援**
  * Automatically scans subdirectories (prioritizing `.cue`) and root files inside `rom\`.
  * Supported extensions: `.cue`, `.bin`, `.32x`, `.md`, `.smd`, `.gen`, `.68k`, `.sms`, `.iso`, `.chd`, `.zip`.
  * Automatically skips companion `.bin` files in the root folder when a matching `.cue` file exists.
  * 自動掃描 `rom\` 下的子目錄（優先載入 `.cue`）與根目錄檔案。
  * 支援副檔名：`.cue`、`.bin`、`.32x`、`.md`、`.smd`、`.gen`、`.68k`、`.sms`、`.iso`、`.chd`、`.zip`。
  * 當根目錄同時存在同名的 `.cue` 與 `.bin` 時，會自動略過伴隨的 `.bin` 避免重複列出。

* **Auto-Generated `.ini` & `Rank` Pinning / 自動建立設定檔與 `Rank` 置頂機制**
  * Automatically creates a `.ini` template for newly added ROMs (`title:`, `Rank:`, `Description:`).
  * Pin your top 3 favorite games by setting `Rank:1`, `Rank:2`, or `Rank:3`. Duplicate ranks are automatically cleared from later-discovered `.ini` files.
  * 初次偵測到新遊戲時，自動產生對應的 `.ini` 檔（內含 `title:`、`Rank:`、`Description:`）。
  * 設定 `Rank:1`、`Rank:2`、`Rank:3` 可鎖定前三名固定排序（1、2 登上首頁，3 排在第 2 頁首位）；若發現重複的 `Rank`，程式會自動清除後發現者的 `Rank` 數值並寫回檔案。

* **Zero-Dependency Xbox 360 Controller Support / 原生 XInput 手把支援**
  * Built directly on Windows `XInput` via Python `ctypes`—no third-party gamepad libraries required.
  * 透過 Python 內建 `ctypes` 直接呼叫 Windows `XInput`，無需額外安裝套件即可使用 Xbox 360 手把操作。

## 📁 Directory & Naming Rules / 目錄結構與命名規範

Place `picolauncher.py` (or the compiled `.exe`) in the same root directory as `PicoDrive.exe` (`PicoDrive-win32-2.05-7cbcd41`). Both subdirectory ROMs and root-level ROMs follow a unified naming rule where the cover image (`.jpg`) and metadata file (`.ini`) match the ROM's filename stem.

請將 `picolauncher.py`（或打包後的 `.exe`）放在與 `PicoDrive.exe`（`PicoDrive-win32-2.05-7cbcd41`）相同的根目錄下。無論是子目錄內的 ROM 或是放在 `rom\` 根目錄的 ROM，皆採用統一規則：**封面圖（`.jpg`）與設定檔（`.ini`）的主檔名必須與該 ROM 檔案相同**。

```text
PicoDrive/
├── PicoDrive.exe                      # PicoDrive-win32-2.05-7cbcd41
├── picolauncher.py
└── rom/
    ├── TenchioKurau/                  # Subdirectory (CD/CUE games) / 子目錄（適合 CD/CUE 遊戲）
    │   ├── DynastyWars_32xM.cue       # ROM file (prioritized) / 優先載入的 ROM 檔
    │   ├── DynastyWars_32xM.bin
    │   ├── DynastyWars_32xM.jpg       # Cover poster (matches .cue name) / 封面圖（與 .cue 同名）
    │   └── DynastyWars_32xM.ini       # Metadata file (auto-created if missing) / 設定檔（若無會自動建立）
    ├── TenchioKurau2/
    │   ├── WoF_32xM.cue
    │   ├── WoF_32xM.jpg
    │   └── WoF_32xM.ini
    ├── Bubble Bobble MD ( V 1.0 ).bin # Root-level ROM / 直接放在 rom\ 下的單檔 ROM
    ├── Bubble Bobble MD ( V 1.0 ).jpg # Cover poster / 對應封面圖
    └── Bubble Bobble MD ( V 1.0 ).ini # Metadata file / 對應設定檔
```

> **Note on Filename Collisions / 同名衝突處理說明**：
> If two root-level ROMs share the same base name with different extensions (e.g., `Game.bin` and `Game.32x`), the launcher automatically uses the full filename including extension (`Game.32x.jpg` and `Game.32x.ini`) to prevent conflicts.
> 若 `rom\` 根目錄下有兩個主檔名相同但副檔名不同的遊戲（例如 `Game.bin` 與 `Game.32x`），啟動器會自動改用含副檔名的命名（`Game.32x.jpg` 與 `Game.32x.ini`）加以區隔。

## 📝 `.ini` Configuration Format / `.ini` 設定檔格式

When you launch the program for the first time with new ROMs, it generates `.ini` files in `UTF-8` encoding with the following structure:

首次執行啟動器並掃描到新遊戲時，程式會自動建立 `UTF-8` 編碼的 `.ini` 檔案，格式如下：

```DynastyWars_32xM.ini```
title:吞食天地 (Dynasty Wars)
Rank:1
Description:於 1989 年推出的清版動作街機遊戲，改編自本宮宏志的同名漫畫，劇情涵蓋黃巾之亂到討伐董卓。
```
```WoF_32xM.ini```
title:天地を喰らうII 赤壁の戦い
priority:2
Description:於 1992 年推出的大型電玩橫向捲軸清版動作遊戲，改編自本宮宏志漫畫《吞食天地》，劇情涵蓋博望坡之戰到赤壁之戰。
```

* **`title:`** *(also accepts `tittle:`)*: Display name shown in the launcher. Defaults to the ROM filename. / 啟動器內顯示的遊戲名稱，預設為 ROM 檔名。
* **`Rank:`** *(also accepts `rank:`, `priority:`, `order:`)*: Set `1`, `2`, or `3` to pin the game to the top 3 slots. Leave blank for standard alphabetical sorting. / 填入 `1`、`2` 或 `3` 可固定排在前三順位；留空則依預設順序排列。
* **`Description:`**: Game summary (supports multi-line text; recommended to place at the bottom of the file). / 遊戲介紹文字（支援多行內容，建議置於檔案最後方）。

## 🎮 Controls / 操作方式

### Keyboard & Mouse / 鍵盤與滑鼠

| Action / 功能 | Hero Page (Page 1) / 首頁 | List Pages (Page 2+) / 清單頁 |
| :--- | :--- | :--- |
| **Select Game / 切換選擇** | `←` / `→` or Single-Click / 單擊 | `↑` / `↓` or Single-Click / 單擊 |
| **Instant Launch / 快捷鍵啟動** | `1` or `2` / 數字鍵 `1`、`2` | `1` – `9`, `0` (10th item) / 數字鍵 `1`–`0` |
| **Launch Selected / 啟動選中遊戲** | `Enter` or Double-Click / 雙擊 | `Enter` or Double-Click / 雙擊 |
| **Switch Page / 切換頁面** | `Page Up` / `Page Down` (or Top Buttons) | `Page Up` / `Page Down` (or Top Buttons) |
| **Exit Launcher / 離開啟動器** | `Esc` | `Esc` |

### Xbox 360 Controller (XInput) / Xbox 360 手把操作

| Input / 按鍵 | Action / 功能 |
| :--- | :--- |
| **D-Pad / Left Stick** (`十字鍵 / 左搖桿`) | Move selection (supports hold-to-repeat) / 移動選擇項目（支援長按連發） |
| **A / Start** | Launch selected game / 啟動目前選取的遊戲 |
| **LB / LT** | Previous page / 上一頁 |
| **RB / RT** | Next page / 下一頁 |

## 🚀 Requirements & Running / 執行環境與打包

### Prerequisites / 環境需求

* **OS**: Windows (required for `PicoDrive-win32-2.05-7cbcd41` and `XInput` controller support)
* **Emulator**: `PicoDrive-win32-2.05-7cbcd41` ([https://github.com/notaz/picodrive](https://github.com/notaz/picodrive))
* **Python**: Python 3.8+
* **Dependency**: `Pillow` (for poster image resizing)

```bash
pip install pillow
```

### Run Directly / 直接執行

```bash
python picolauncher.py
```

### Build Standalone `.exe` (Optional) / 打包成獨立執行檔（選用）

If you want to package the launcher into a single `.exe` using **PyInstaller**, run the following command in the root directory:

若希望使用 **PyInstaller** 打包為單一 `.exe` 執行檔，請在根目錄執行以下指令：

```bash
python -m PyInstaller --onefile --noconsole --name="PicoLauncher" picolauncher.py
```

Move `dist\PicoLauncher.exe` back to the same folder as `PicoDrive.exe` before running.
打包完成後，將 `dist\PicoLauncher.exe` 移回與 `PicoDrive.exe` 同一層目錄即可執行。
