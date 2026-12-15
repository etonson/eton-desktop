# Forest Frosted Glass（森林毛玻璃）— `forest-glass` 模式設計說明

專為 Ubuntu（Yaru 主題）搭配 **Blur my Shell** 擴充套件設計的 GNOME Shell 毛玻璃外觀模式。透過低飽和度的深松綠與晨霧半透明白，在背景模糊（Blur / Liquid Glass）效果下營造出通透、柔和且具備高對比層次感的「森林毛玻璃」桌面體驗。

本模式的 Shell CSS 由兩層 Design Tokens（[palette.json](palette.json)）搭配共用元件樣板（[themes/shell/frosted-glass/](../../themes/shell/frosted-glass/)）經由 [desktop/theme.py](../../desktop/theme.py) 編譯輸出。

---

## 設計特色

- **雙重光影適配**：支援淺色（Morning Mist）與深色（Deep Pine）面板、Dock 與快速設定彈窗切換，自動跟隨系統明暗。
- **高對比易讀性**：為總覽（Overview）模式下的應用程式標籤加上深色微透膠囊底色，即使搭配明亮桌布也能清晰辨識文字。
- **細膩的玻璃質感**：運用極細的半透明高光邊框（Frosted Rim）與大圓角（`24px`），模擬真實毛玻璃元件的邊緣反光與立體感。
- **全域元件覆蓋**：完整美化頂部狀態列、總覽畫面、搜尋框與搜尋結果、App 資料夾與展開彈窗、翻頁箭頭、快速設定選單（Quick Settings）以及 Ubuntu Dock / Dash to Dock。

---

## 色彩系統（Color Palette & Design Tokens）

對應定義於 [palette.json](palette.json) 的 `primitives`（基礎色票）與 `semantics`（語意角色）：

| 色彩名稱 | Token / 色碼與 RGBA | 視覺定位與應用元件 |
|---|---|---|
| **Deep pine glass（深松毛玻璃）** | `pine_900` `#121F18` / `rgba(18, 31, 24, 0.60–0.88)`（右鍵選單 `0.96`） | 深色桌面頂部列（`0.88`）、深色日曆／通知彈窗（`0.88`）、總覽頂部列（`0.72`）、搜尋框、搜尋結果、資料夾展開彈窗、深色快速設定與深色 Dock 背景 |
| **Deep pine capsule（深松膠囊底）** | `pine_950` `#0F1A14` / `rgba(15, 26, 20, 0.41)` | 總覽 App 網格標籤微透膠囊底色 |
| **Moss olive folder（苔蘚橄欖資料夾）** | `moss_olive` `#56584A` / `rgba(86, 88, 74, 0.41)` | 總覽 App 資料夾卡片底色（懸停切換為 `pine_800` `0.64`、按下為 `pine_700` `0.72`） |
| **Morning mist（晨霧半透明白）** | `mist_100` `#EEF4EF` / `rgba(238, 244, 239, 0.66–0.88)`（右鍵選單 `0.96`） | 桌面淺色頂部列（`0.88`）、淺色日曆／通知彈窗（`0.88`）、淺色快速設定選單（`0.78`）、淺色 Dock（`0.66`）背景 |
| **Mist white text（霧白文字）** | `ink_light` `#F3F7F2` / `white` `#FFFFFF` | 深色毛玻璃背景上的主要文字與圖示 |
| **Deep pine ink（深松墨綠文字）** | `ink_dark` `#16241C` | 淺色晨霧背景上的文字與圖示，取代生硬純黑 |
| **Frosted rim（毛玻璃高光邊框）** | `mist_200` `rgba(232, 244, 235, 0.16–0.36)` / `white` `0.48–0.52` | 模擬玻璃邊緣反光線條，增強卡片與按鈕立體感 |
| **Fern sage accent（蕨葉鼠尾草綠）** | `accent_fern` `#B7D19A` / `accent_sage` `rgba(167, 192, 128, 0.68)` | 搜尋框聚焦外框、資料夾分頁指示點、執行中程式指示點與按下外框 |
| **Light dock dot（淺色 Dock 指示點）** | `slate_teal` `#405758` | 淺色 Dock 執行中程式圓點 |

---

## 樣式結構與元素一覽

元件樣板拆分於 [themes/shell/frosted-glass/](../../themes/shell/frosted-glass/)，所有色碼與透明度皆透過語意 Token 注入：

| 元件模組 | 樣板檔案 | 涵蓋元素與視覺設計 |
|---|---|---|
| **Desktop Top Bar（桌面頂部列）** | [01-panel.css.tmpl](../../themes/shell/frosted-glass/01-panel.css.tmpl) | `.light-panel` 獨立淺色晨霧玻璃底色（`glass_light_panel` `0.88`）與深松墨綠文字（`#16241C`），以及 `.dark-panel` 獨立深色松霧玻璃底色（`glass_dark_panel` `0.88`）與白字；皆具底部微細分隔線與內陰影 hover/active 回饋，並保留螢幕錄影／分享指示器高對比。 |
| **Overview Top Bar（總覽頂部列）** | [01-panel.css.tmpl](../../themes/shell/frosted-glass/01-panel.css.tmpl) | 進入總覽時自動切換為獨立煙燻松綠深色玻璃（`glass_dark_overview_panel` `0.72`）、純白文字與柔和文字陰影，相容 Blur my Shell 的 `bms-panel-overview-light-theme` 狀態。 |
| **Overview App Grid & Folders（總覽應用網格與資料夾）** | [02-overview.css.tmpl](../../themes/shell/frosted-glass/02-overview.css.tmpl) | 跨 `light` / `dark` / `transparent` 三種概覽模式展開：App 標籤深松膠囊底色（`rgba(15, 26, 20, 0.41)`、`6px` 圓角）、`24px` 圓角懸停/選取卡片、苔蘚橄欖資料夾卡片、以及 `0.80` 高可讀性資料夾展開彈窗與蕨葉綠分頁指示點。 |
| **Overview Search & Paging（搜尋框、結果與翻頁箭頭）** | [02-overview.css.tmpl](../../themes/shell/frosted-glass/02-overview.css.tmpl) | `999px` 膠囊狀搜尋欄（`0.70` 深松玻璃、聚焦時切換蕨葉綠外框）、`0.80` 深色玻璃搜尋結果面板與霧白輔助描述字，以及左右翻頁箭頭（`< / >`）毛玻璃按鈕。 |
| **Quick Settings, Date/Notifications & Popups（快速設定、日曆／通知與右鍵選單）** | [03-popups.css.tmpl](../../themes/shell/frosted-glass/03-popups.css.tmpl) | 支援深淺雙模式的 `24px` 圓角卡片：快速設定（淺色 `0.78`／深色 `0.68`）、獨立的頂部日曆／通知彈窗（`glass_light_datemenu` `0.88`／`glass_dark_datemenu` `0.88`，提升疊在視窗上方的可讀性），以及高不透明度（`0.96`）的 Dock App 右鍵選單。 |
| **Dock（Ubuntu Dock / Dash to Dock）** | [04-dock.css.tmpl](../../themes/shell/frosted-glass/04-dock.css.tmpl) | 覆蓋單螢幕、總覽與多螢幕 Dock 容器：淺色晨霧玻璃（`0.66`＋石板青執行點）與深色松綠玻璃（`0.60`）。 |

---

## 環境需求與套用方式

### 1. 透過 `eton-desktop` 套用（推薦，不需安裝 User Themes）

- **桌面環境**：Ubuntu GNOME（Shell 46–51、Yaru 主題、Wayland）
- **必要擴充套件**：`blur-my-shell@aunetx`（v78，由 `eton-desktop` 自動安裝與設定）＋ 本地樣式擴充 `panel-text@eton-desktop`

```sh
./eton-desktop apply forest-glass --install
```

`eton-desktop` 會自動：
- 套用 [gsettings.json](gsettings.json) 裡的 Blur my Shell `pipeline_liquid_glass` 設定（Panel / Dock / Popup 自動跟隨明暗，Overview 與白名單應用程式使用一般毛玻璃）；
- 依 [palette.json](palette.json) 渲染 CSS 至 `~/.local/share/gnome-shell/extensions/panel-text@eton-desktop/stylesheet.css` 並即時重載擴充套件；
- 輸出 WezTerm Everforest 配色至 `~/.local/state/eton-desktop/wezterm-theme.lua`。

### 2. 調整色票或預覽渲染結果

只需修改 [palette.json](palette.json) 中的色票或語意透明度，再執行：

```sh
./eton-desktop render-css forest-glass     # 預覽編譯後的完整 GNOME Shell CSS
./eton-desktop apply forest-glass          # 即時渲染並重載樣式
```

### 3. 匯出為獨立 GNOME Shell 主題（搭配 User Themes / GNOME Tweaks）

若想在未安裝 `eton-desktop` 的環境透過 **User Themes** 擴充套件獨立使用，可直接匯出渲染結果：

```sh
mkdir -p ~/.local/share/themes/Forest-Frosted-Glass/gnome-shell
# 如需保留系統 Yaru 基礎元件樣式，可先複製基底再附加：
# cp /usr/share/gnome-shell/theme/Yaru/gnome-shell.css ~/.local/share/themes/Forest-Frosted-Glass/gnome-shell/gnome-shell.css
./eton-desktop render-css forest-glass >> ~/.local/share/themes/Forest-Frosted-Glass/gnome-shell/gnome-shell.css
```

接著在 **GNOME Tweaks（調校）→ 外觀 → Shell** 選擇 `Forest-Frosted-Glass`，並在 **Blur my Shell** 中開啟 Panel、Overview、Dash/Dock 與 Applications/Popups 模糊即可。
