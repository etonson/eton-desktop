# eton-desktop

把 GNOME 桌面調成液態玻璃／毛玻璃風格的個人設定工具。所有設定都寫在版控裡的 profile，可以重複套用，也能還原成套用前的狀態。

適用環境：Ubuntu GNOME（Shell 46–51）、Wayland，以一般使用者身分執行，不需要 sudo。

## 架構

```
config/
  sources.json   外部素材的來源：Tela 圖示（固定 commit）、Blur my Shell（固定版本與 sha256）
  profile.json   要寫入的 GSettings 值：{ schema: { key: GVariant 文字 } }
extensions/
  panel-text@eton-desktop/  只有 CSS 的小擴充：淺色玻璃頂欄改用深色文字
scripts/
  install.sh     下載並驗證 sources.json 裡的素材，安裝到 ~/.local/share，最後呼叫 settings.py apply
  settings.py    讀 profile.json、驗證、寫入 GSettings、備份與還原
tests/
  test_settings.py  驗證 profile.json 與目前安裝的 schema 相符
```

流程：

1. `install.sh` 下載 Tela 圖示主題和 Blur my Shell 擴充套件，比對 commit／sha256／metadata 後安裝（只裝在使用者目錄）。
2. `settings.py apply` 先用 schema 驗證 profile 裡**每一個**值（key 存在、型別正確、在允許範圍、未被鎖定），全部通過才開始寫入。
3. 第一次寫入某個 key 前，會把原本的值存到 `~/.local/state/eton-desktop/previous-settings.json`。之後重複套用只會補記新加入的 key，不會覆蓋最初的原始值，所以 `restore` 永遠回到第一次套用之前的狀態。

## 使用方法

新機器建議用 [eton-ansible](https://github.com/etonson/eton-ansible) 的 `workspace.yml` 一鍵部署：它會把本 repo 鎖定在 `desktop_version` 指定的 commit，素材未安裝或版本不符時跑 `install.sh`，否則只跑 `settings.py apply`。homelab 不會部署。手動使用方式如下：

```sh
./scripts/install.sh            # 第一次安裝：下載素材＋套用 profile
./scripts/install.sh --check    # 只檢查環境

./scripts/settings.py apply --dry-run   # 預覽會寫入哪些值
./scripts/settings.py apply             # 套用 profile.json；已一致時印出 Already up to date. 且不寫入
./scripts/settings.py status            # 顯示目前值與備份位置
./scripts/settings.py restore           # 還原成第一次套用前的設定

# 修改 profile.json 裡的單一值（只改檔案，要再 apply 才會生效）
./scripts/settings.py set org.gnome.shell.extensions.blur-my-shell.applications opacity 200
./scripts/settings.py apply
```

`set` 的值是 GVariant 文字格式：數字直接寫（`200`、`0.75`），字串要加單引號（`"'prefer-dark'"`），字串陣列寫成 `"['a', 'b']"`。

也可以直接編輯 `config/profile.json`，改完再跑 `apply`。大部分變更會立刻生效；已經開著的視窗沒變化的話，關掉再重開即可。

## 參數說明

### 桌面外觀：不由 profile 管理

明暗模式（`color-scheme`）、GTK 主題、強調色和圖示主題都交給系統「外觀」設定，自己手動選，profile 不寫入。目前用的是淺色 `Yaru-olive`，加上自行安裝的 `Frost` 圖示（不在 `sources.json` 裡）。下面的玻璃效果會跟著明暗自動切換，所以換成深色也不用改 profile。

`install.sh` 還是會安裝 Tela 圖示，想用的話可以在「外觀」裡選。`restore` 會用最早的備份，也就是第一次套用前的深色模式加 `Yaru-prussiangreen-dark`，連明暗和圖示一起還原。

### Shell 元件：液態玻璃（Blur my Shell v78）

| 元件 | `pipeline` | 樣式 | 說明 |
|---|---|---|---|
| `panel`（頂欄） | `'pipeline_liquid_glass'` | `style-panel = 4`（自動） | `force-light-text = false`，文字顏色跟著系統主題 |
| `dash-to-dock`（Dock） | `'pipeline_liquid_glass'` | `style-dash-to-dock = 3`（自動） | |
| `popup`（彈出選單） | `'pipeline_liquid_glass'` | `style-popup = 3`（自動） | |
| `overview`（概覽） | `pipeline-auto-mode = true` | `style-components = 4`（自動） | 全螢幕不需要折射，用一般模糊，淺色和深色各一條 |

`pipeline_liquid_glass` 是 Blur my Shell v78 內建的效果組合，包含亮度和飽和度調整、邊緣折射、光澤與內陰影，以及細微雜訊，參數全部用上游預設值。這三個元件都是 static blur（只模糊桌布），所以 GPU 負擔很低。想調整折射強度或光澤，可以在 Blur my Shell 設定的 Pipelines 頁面複製一份再修改，再把 `pipeline` 指向新的 id。

「自動」樣式在 Yaru 主題下會依明暗疊上一層半透明的白或黑。

Ubuntu 的 Yaru shell 主題不論明暗，頂欄文字一律是白色（`#f2f2f2`），所以淺色模式下會變成白字壓在白玻璃上。`extensions/panel-text@eton-desktop` 這個擴充只有一份 `stylesheet.css`，只在頂欄帶有 Blur my Shell 的 `.light-panel` class 時，把文字、圖示和工作區圓點改成 Yaru 淺色版的 `#222222`；錄影／分享指示燈維持白字。深色模式和概覽畫面都不受影響。`install.sh` 會把它複製到 `~/.local/share/gnome-shell/extensions/`，`settings.py apply` 負責啟用，`restore` 會停用它。第一次安裝後需要登出再登入，GNOME 才會載入。

想要更通透，可以把 `style-panel` 改成 `0`（透明），但桌布太亮或太花時，頂欄文字會不好讀。

Dock 模糊在 v76 曾經關閉：v76 在登入時會強制提早排版，讓「顯示應用程式」清單整個空白（[aunetx/blur-my-shell#1159](https://github.com/aunetx/blur-my-shell/issues/1159)）。v78 已包含修正（[#1168](https://github.com/aunetx/blur-my-shell/pull/1168)，`components/dock/stage_update.js` 把更新延後到 Mutter 的 laters 全部跑完之後），所以重新打開。如果再出現應用程式清單空白、系統紀錄有 `this._pages[pageIndex] is undefined`，就把 `dash-to-dock blur` 改回 `false`。

### 應用程式視窗毛玻璃（`org.gnome.shell.extensions.blur-my-shell.applications`）

| key | 目前值 | 說明 |
|---|---|---|
| `blur` | `true` | 開啟視窗模糊 |
| `enable-all` | `false` | 只模糊白名單裡的 App |
| `whitelist` | 終端機（Ptyxis、GNOME Terminal、WezTerm）、Nautilus、Chrome、Firefox | 視窗 WM_CLASS，不分大小寫，可用 `*` 萬用字元 |
| `opacity` | `190` | 視窗不透明度，0–255；越低越通透 |
| `dynamic-opacity` | `true` | 視窗操作中時自動變得比較不透明 |
| `pipeline-auto-mode` | `true` | 淺色模式用 `pipeline_default_light`，深色模式用 `pipeline_default` |

視窗刻意不用液態玻璃：折射和光澤會干擾終端機與網頁文字的閱讀。

舊版 profile 裡的 `sigma`、`brightness` 在 Blur my Shell 的 schema 中標示為「Deprecated, only read for migration」，寫入後並不會生效，所以已經移除。模糊程度改由 pipeline 決定。

這組值會套用到白名單裡的所有 App，無法個別設定。

要找某個 App 的 WM_CLASS，可以看它 `.desktop` 檔裡的 `StartupWMClass`，或用 Blur my Shell 設定中白名單旁的「挑選視窗」按鈕。

Blur my Shell 的 schema 沒有宣告數值範圍，所以 `opacity` 與各個樣式 enum 只會檢查型別，不會檢查範圍。請自己保持在上表的合理區間。

## 測試

```sh
python3 -m unittest discover tests
```

測試會讀取目前安裝的 schema，驗證 `profile.json` 的每個值，以及 `set` 的行為。沒有安裝 Blur my Shell 的機器上，相關測試會自動略過。
