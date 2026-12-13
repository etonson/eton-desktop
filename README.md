# eton-desktop

以**策略模式（Strategy Pattern）**管理 Ubuntu GNOME 桌面外觀的個人設定工具。所有模式都定義在版控目錄 `modes/` 裡，透過單一主入口 `./eton-desktop` 即可列出、切換、套用與還原，並直接搭配 `eton-ansible` 部署。

適用環境：Ubuntu GNOME（Shell 46–51）、Wayland，以一般使用者身分執行，不需要 `sudo`。

## 內建模式（Strategies）

| 模式名稱 | 預設 | GNOME 明暗與圖示 | Shell／視窗模糊 | 桌布 | WezTerm 配色 |
|---|---|---|---|---|---|
| `forest-glass` | 是 | 不接管（跟隨系統設定） | 頂欄／Dock／彈出選單用 `pipeline_liquid_glass`（自動明暗）＋ 森林松霧兩層 Design Tokens 毛玻璃 CSS；概覽與白名單視窗用一般毛玻璃 | 不接管 | 輸出 Forest Glass Everforest（`#1E2320`，`opacity = 0.96`） |
| `liquid-glass` | — | 不接管（跟隨系統設定） | 頂欄／Dock／彈出選單用 `pipeline_liquid_glass`（自動明暗）＋ 中性淺色頂欄深色字（`#222222`）；概覽與白名單視窗用一般毛玻璃 | 不接管 | 不接管（清除外部覆寫） |
| `forest-retreat` | — | 深色（`prefer-dark`）＋ `Tela-dark` | 一般深色毛玻璃（`pipeline_default`，`style-* = 2`） | 霧湖松林（Rowan Heuvel，SHA256 驗證） | 輸出 Everforest Dark Medium（`opacity = 0.96`） |
| `classic-dark` | — | 深色（`prefer-dark`）＋ `Tela-dark` | 一般深色毛玻璃（`pipeline_default`，`style-* = 2`） | 不接管 | 不接管（清除外部覆寫） |

切換模式時，引擎會追蹤上一個模式管理過的 GSettings、擴充套件與 WezTerm 主題檔：
- 新模式不再管理的設定（例如從 `forest-retreat` 切回 `liquid-glass` 時的 `color-scheme`、`icon-theme`、桌布）會自動還原成第一次套用前的備份值。
- 原始備份存放在 `~/.local/state/eton-desktop/previous-settings.json`（只補記首次動到的 key，不會覆蓋原始值，並相容舊版 `format: 1` 備份）。

## 目錄結構

```text
eton-desktop/
├── eton-desktop                    # 單一 CLI 主入口
├── desktop/                        # 策略模式核心引擎
│   ├── cli.py                      # 命令列介面
│   ├── engine.py                   # Context：套用、切換、還原、狀態、檢查
│   ├── strategy.py                 # ModeStrategy 介面、FileModeStrategy、ModeRegistry
│   ├── theme.py                    # 純 Python 兩層 Design Tokens 解析與選擇器展開器（無 Sass 依賴）
│   ├── sources.py                  # 共用素材檢查與安裝（config/sources.json 與本地擴充）
│   ├── gsettings.py                # GSettings schema 驗證與讀寫
│   ├── backup.py                   # 初始設定備份與 active-mode 狀態
│   └── paths.py                    # XDG 路徑集中管理
├── themes/                         # 共用 GNOME Shell 元件 CSS 樣板（不寫死色碼）
│   └── shell/
│       ├── frosted-glass/          # 完整毛玻璃元件（panel / overview / popups / dock）
│       └── light-panel-text/       # 中性淺色頂欄深色字樣板
├── modes/                          # 各模式策略（每個資料夾即一個策略）
│   ├── forest-glass/               # mode.json + gsettings.json + palette.json + wezterm.lua + README.md
│   ├── liquid-glass/               # mode.json + gsettings.json + palette.json
│   ├── forest-retreat/             # mode.json + gsettings.json + wezterm.lua + assets/
│   └── classic-dark/               # mode.json + gsettings.json
├── config/
│   └── sources.json                # 鎖定版本的外部素材（Tela 圖示 commit、Blur my Shell v78 + sha256）
├── extensions/
│   └── panel-text@eton-desktop/    # 本地樣式擴充：apply 時由 theme.py 渲染該模式 CSS 至安裝目錄
└── tests/
    └── test_desktop.py             # 策略註冊、模式切換、備份相容與實機 schema 驗證測試
```

## 使用方法

### 搭配 `eton-ansible`（推薦）

[eton-ansible](https://github.com/etonson/eton-ansible) 的 `playbooks/workspace.yml` 會在 `vars/default.yml` 鎖定 `desktop_version` 與 `desktop_mode`（預設 `liquid-glass`），呼叫：

```sh
./eton-desktop apply <desktop_mode> --install
```

部署時也可直接覆蓋模式，無需改檔：

```sh
ansible-playbook playbooks/workspace.yml -e desktop_mode=forest-retreat
```

當素材、設定與目前模式已一致時，主入口會印出 `Already up to date.` 且不寫入任何檔案，讓 Ansible 能正確回報 `changed: false`。

### 手動操作

```sh
./eton-desktop list                         # 列出所有可用模式（標記 active / default）
./eton-desktop check                        # 檢查 GNOME 工作階段與必要指令

./eton-desktop install                      # 安裝預設模式所需素材並套用
./eton-desktop install forest-retreat       # 安裝指定模式所需素材並套用

./eton-desktop apply --dry-run              # 預覽套用內容（不寫入）
./eton-desktop apply forest-glass           # 切換為森林毛玻璃模式（預設）
./eton-desktop apply liquid-glass           # 切換為中性液態玻璃模式
./eton-desktop apply forest-retreat --install  # 若缺素材自動補裝並切換
./eton-desktop render-css forest-glass      # 預覽由兩層 Design Tokens 渲染出的 GNOME Shell CSS
./eton-desktop status                       # 顯示目前啟用模式、各 key 實際值與備份位置
./eton-desktop restore                      # 還原成第一次套用前的原始系統狀態

# 修改指定模式的單一 GSettings 值（只改該模式的 gsettings.json，再 apply 生效）
./eton-desktop set liquid-glass org.gnome.shell.extensions.blur-my-shell.applications opacity 200
./eton-desktop apply liquid-glass
```

`set` 的值使用 GVariant 文字格式：數字直接寫（`200`、`0.75`），字串加單引號（`"'prefer-dark'"`），字串陣列寫成 `"['a', 'b']"`。

## WezTerm 獨立主題檔整合

為了不直接修改被 symlink 到 `eton-dotfiles` 的 `~/.config/wezterm/wezterm.lua`，帶有 WezTerm 配色的模式（如 `forest-retreat`）會將主題輸出至：

```text
~/.local/state/eton-desktop/wezterm-theme.lua
```

切到未設定 WezTerm 的模式或執行 `restore` 時，該檔案會被自動移除。只要在 `eton-dotfiles/wezterm/wezterm.lua` 回傳 `config` 之前加入一次下列片段，就能自動套用並在切換模式時即時生效（檔案不存在時靜默略過）：

```lua
local state_home = os.getenv("XDG_STATE_HOME") or (wezterm.home_dir .. "/.local/state")
local ok, theme = pcall(dofile, state_home .. "/eton-desktop/wezterm-theme.lua")
if ok and type(theme) == "table" then
  for k, v in pairs(theme) do
    config[k] = v
  end
end
```

## 新增自訂模式

只要在 `modes/<your-mode>/` 下新增 `mode.json` 與 `gsettings.json`（可選附 `wezterm.lua` 與 `assets/` 桌布），`ModeRegistry` 就會自動掃描載入，不需要修改核心程式碼；若有特殊邏輯，也可以繼承 `desktop.strategy.ModeStrategy` 並透過 `ModeRegistry.register()` 註冊。

## 技術備註

- **兩層 Design Tokens（無 Sass 依賴）**：GNOME Shell（St / Cogl）不支援瀏覽器的 CSS Custom Properties（`var(--...)`）與 CSS Color 4 斜線語法。[desktop/theme.py](desktop/theme.py) 讀取各模式的 `palette.json`（`primitives` 基礎色票 → `semantics` 語意角色），展開 [themes/shell/](themes/shell/) 裡的 `@expand` 選擇器群組，在 `apply` 時直接輸出標準 `rgba(r, g, b, a)` 到 `~/.local/share/gnome-shell/extensions/panel-text@eton-desktop/stylesheet.css`，不改動 git 工作樹，完全相容 `eton-ansible`。
- **森林毛玻璃（`forest-glass`）設計與元素說明**：完整色彩系統（Deep pine glass、Morning mist、Mist white text、Deep pine ink、Frosted rim、Fern sage accent）與各 UI 元件結構（Desktop/Overview Top Bar、App Grid & Folders、Search & Results、Quick Settings & Popups、Dock）見 [modes/forest-glass/README.md](modes/forest-glass/README.md)。
- **液態玻璃（`liquid-glass`）**：與 `forest-glass` 同樣使用 Blur my Shell v78 的 `pipeline_liquid_glass`（static blur）並自動跟隨系統明暗，但只套用中性的淺色頂欄深色字（`#222222`）。
- **Dock 模糊修正**：Blur my Shell v76 曾因提早排版導致「顯示應用程式」空白（[aunetx/blur-my-shell#1159](https://github.com/aunetx/blur-my-shell/issues/1159)），v78 已納入 [#1168](https://github.com/aunetx/blur-my-shell/pull/1168) 修正。
- **白名單視窗模糊**：四個模式皆僅對終端機（Ptyxis、GNOME Terminal、WezTerm）、Nautilus、Chrome 與 Firefox 套用一般毛玻璃（`opacity = 190`、`dynamic-opacity = true`），避免折射干擾閱讀。
- **森林靜居桌布來源**：Rowan Heuvel 霧湖松林照片之授權、原始連結與 SHA256 見 [modes/forest-retreat/assets/SOURCE.md](modes/forest-retreat/assets/SOURCE.md)。

## 測試

```sh
python3 -m unittest discover tests -v
```

測試涵蓋模式自動探索、策略擴充、模式切換與還原、v1 備份相容、冪等性與 dry-run；若本機已安裝 Blur my Shell，也會對所有模式的 `gsettings.json` 進行實機 schema 驗證。
