# Lab Control 0.0.15

CCU QEL 實驗室的儀器控制與量測程式：調整電磁鐵電流（一對 Yokogawa 電供控制一組電磁鐵）→ VNA 或 SHFQC 量測 → 存成 xarray .nc 檔（0.0.20 起不再輸出 Labber）。
操作邏輯參考 Labber Measurement Editor；量測流程用可自由拖動、連線的**流程圖**設計。

> 版本規則：`X.Y.Z` 純數字，每次發佈遞增最後一位（0.0.10 → 0.0.11），不再使用字母字尾。
> 0.0.1a、0.0.1b 在 Lab APP 上分別發佈為 v0.0.1、v0.0.2；0.0.9 的修正版改稱 0.0.10；本版 0.0.15。
> 每一版的說明在 `docs/releases/`，完整歷史在 `CHANGELOG.md`。

---

## 一、使用者

### 1. 開啟

在 Lab APP「程式庫」選 **Lab Control** →「啟動」（或桌面捷徑）。

第一次開啟會自動建立設定資料夾 **`C:\Users\even9\LAB`**，放入預設設定檔。之後升級版本**不會覆寫**你改過的檔案；新版新增的設定項目會自動帶預設值。

### 2. 設定資料夾（所有設定都在這裡）

```
C:\Users\even9\LAB\
  settings.yaml       App 設定：存檔位置、格式、預設值、單位、規則、估時…
  instruments.yaml    儀器清單：位址、型號、安全限制、參數覆寫、電磁鐵組
  templates\          範本方案（編輯器「範本」選單）
  schemes\            你存的量測方案
  experiments\        YAML 實驗設定（命令列用）
  plugins\            自訂儀器 driver / 自動判斷 hook（丟 .py 即載入）
  logs\               錯誤記錄 labcontrol.log
```

編輯器右上角「設定 ▾」可以直接開啟資料夾與設定檔。改 `settings.yaml` 後按「重新載入設定」；改 `instruments.yaml` 請重新開啟程式。
想放在別的位置：設定環境變數 `LAB_CONTROL_HOME`。

**常改的設定**

| 想改的東西 | 檔案 → 位置 |
|---|---|
| 資料存到哪裡、資料夾 / 分檔命名規則 | `settings.yaml` → `data:` |
| 存檔格式、量測者、標籤 | `settings.yaml` → `data.default_formats`、`data.user`、`data.tags`（舊的 `labber.user`、`labber.tags` 也認得） |
| 移到起點 / 停靠速率、重試次數、錯誤時暫停或中斷 | `settings.yaml` → `run_defaults:` |
| 新方塊的初始值（例如 DC set 100 → 150 mA、步進 0.5） | `settings.yaml` → `editor.new_blocks:` |
| 單位選單、小數位數、方塊顏色 | `settings.yaml` → `editor:` |
| 哪些量測不能同時用（預設 VNA 與 SHFQC） | `settings.yaml` → `rules.exclusive_measure_kinds` |
| 開啟時預設模擬模式 | `settings.yaml` → `app.simulate` |
| 儀器位址、電流上下限、斜坡速率、單次跳動上限 | `instruments.yaml` → 各儀器 `source:` |
| 某個儀器參數的上下限 / 預設值 / 名稱 / 能否掃描 | `instruments.yaml` → 該儀器 `parameters:`（見 `docs/DRIVER_GUIDE.md` §4） |
| 電磁鐵組由哪兩台電供組成 | `instruments.yaml` → `magnet_A` / `magnet_B` 的 `sources:` |

### 3. 主視窗

```
┌──────────────────────────────┬──────────────────────────────┐
│ 量測方案                      │ VNA 即時量測                   │
│ （存檔的儀器設定 ｜ 流程圖）     │ （連上就一直讀，RF 開或關都讀）   │
├──────────────────────────────┼───────────────┬──────────────┤
│ 檔案設置                      │ 電磁鐵控制       │ VNA 參數設置   │
└──────────────────────────────┴───────────────┴──────────────┘
獨立視窗：🎛 儀器參數、📡 即時數據（把右邊三格拿到大視窗）、📈 量測監控（開始量測時自動彈出）
```

**頻域 | 時域**（工具列右上，明暗切換的右邊）：兩個領域各有自己的介面，量測中不能切。

- 頻域以 VNA 為主，時域以 SHFQC+ 為主；即時圖、參數設置、範本、量測方塊能選的儀器都跟著換。
- 兩邊的量測方案、未儲存的修改、復原紀錄各自保留；開啟方案檔時依方案用的儀器自動切過去。
- 時域的即時圖右上角有 **S21 | 時域**：S21 = 掃頻（跟 VNA 一樣的用法）；時域 = 送一個脈衝、記錄收到的波形。
  只換畫面上看的；量測要存哪一種，在流程圖量測方塊的「量測通道」勾選 S21 / WAVE（可以兩種都勾）。
- 脈衝波形可以自己編（方波、高斯、公式、匯入 CSV…，最多 4096 點 = 2.048 µs），存在方案與資料檔裡。
- 看時域時，圖上那排格式鍵換成振幅、I、Q、功率、相位、IQ 平面、FFT、瞬時頻率、累積積分；「τ 衰減擬合」直接給壽命與 Q。

**🎓 新手教學**（設定 ▾）：在畫面上一步一步標出要看的地方，有「第一次量測」與「SHFQC+ 時域量測」兩套。

**存檔的儀器設定**（流程圖左邊）：這次量測會寫進檔案的儀器設定值。上面是方案裡設定的值，直接改就是改方案；
「另外 N 項」是量測時一起存的儀器目前值（唯讀）。

**🎛 儀器參數**（工具列按鈕；= Labber 的 Channels）：列出所有儀器可用的參數。

- 拖到流程圖就建立節點：電源 / 電磁鐵組 / 儀器參數 → Step 節點（放下後會開 Step 設定視窗），量測通道（如 S21）→ 量測節點。
- 雙擊或「加到流程」：接在選取的節點後面（選取的是掃描節點且迴圈內還空著 → 放進迴圈）。
- 「取值」讀儀器目前的值；「設定值…」立刻寫入儀器（電源超過單次跳動上限會自動斜坡）；「連線儀器」唯讀連線，不改變輸出。
- 預設只顯示**已連線**儀器的常用參數；取消「只顯示已連線」「只顯示常用」可看到全部（例如編輯方案時）。

**左上 量測方案（流程圖）**：

- 節點可自由拖動。從節點的圓點拉線到另一個節點就連起來；拉到空白處會跳出選單直接新增並連上。
- 掃描節點有兩個出口：**每一點 ⟲**（接迴圈內容，例如內圈掃描或量測）與 **完成後**（迴圈結束後做的事）。
- 迴圈範圍自動畫框，框越外面 = 迴圈越外層（等同手繪流程圖的括號）。
- **Data 節點**決定分檔：接在某個迴圈的「每一點」裡 → 那個迴圈每個值存一個檔；不放 Data → 整個量測一個檔。
- 雙擊節點開設定：Step 節點 = Labber 的 Step setup（單一值 / 範圍、起訖或中心寬度、步進或點數、線性 / 對數、
  每步等待、來回掃、掃完後回到第一點 / 停在最後 / 到指定值），右側預覽所有 step 值並檢查安全上下限。
- 右鍵：編輯、切換掃描 / 固定值、複製、中斷連線、刪除。Delete 刪除選取；Ctrl + 滾輪縮放；中鍵拖曳平移。
- 沒接到「開始」的節點不會執行（檢查會提醒）。
- 可以放多個 Data 節點（例如外圈每個值一個檔＋另外一個完整檔）；第二個以後的 Data 雙擊設定檔名與格式。
- 掃描兩台交錯的電磁鐵組時，Step 設定可以勾「電流異步」：每一點只有一台前進「每台步進」（與舊 sweep_main 相同）。
- 「範本 ▾」：單張、2D、2D 電流異步、N 層量測等。

**獨立視窗**：關掉只是收起來，工具列按鈕再打開。

- **📡 即時數據**（主視窗右邊三格；按工具列按鈕拿到獨立視窗，關掉就放回去。本機或「執行於」的量測節點都可以）：
  - 即時曲線連上儀器就一直讀（`live.auto_read`），不會改 RF 開關；量測中暫停，量完自動恢復。遠端節點不自動讀，要自己勾「循環」；
  - 電源群組卡片：拖曳合併 / 拆開、M1–M3 記憶（0.05 mA/s 斜坡回去）、兩台時 ± 微調、目標 + 速率、輸出開關；
  - VNA：S11 / S12 / S21 / S22、頻率 / 點數 / 功率 / IF / 平均 / 掃描時間、RF 開關；
  - 曲線：dB / Linear / Real / Imag / Phase / Unwrap / IQ，分開（九宮格）或疊圖（左右兩軸）；
    拖曲線 = 上下移動、在軸上拖曳 = 縮放該軸、雙擊 = 加 marker（可多個，下方列出讀數）。
- **📈 量測監控**（按「▶ 開始量測」後彈出）：開始 / 暫停 / 退回 / 停止、手動步進、進度與剩餘時間。
  - **🎯 條件觸發**：自動掃描中符合條件（例如 S21 任一點 > −20 dB 而且 Polar 離原點 < 1 µ）→ 自動進入手動步進（可設定量滿 N 筆或離開目標後自動結束、回到自動掃描）/ 暫停 / 停止，可響提示音。在「執行」分頁或量測監控的「條件…」設定；寫法見 `labcontrol/measure/conditions.py`。
  - 左邊通道表：各掃描軸目前值與位置、量測通道最新結果（點選切換顯示的通道）；
  - 右邊：最新曲線（dB / 相位 / 實部 / 虛部）與 2D 影像（外圈每換一個值重畫）。
  - 量測中關掉視窗，量測照常進行；量完的結果在視窗裡保留到下一次量測。

**左下 檔案設置**：檔名、資料根目錄、資料夾規則、同名處理、格式（NetCDF .nc / HDF5 原生）、量測者、標籤、註解，
下方即時顯示實際存檔路徑與分檔結果。「執行」分頁：每點量測前等待、移動 / 停靠速率、錯誤處理、自動暫停；
「檢查與估時」分頁：所有錯誤與警告（點一下跳到對應節點）、總點數、預估時間。空白欄位使用 `settings.yaml` 的預設值。

**讀 .nc 檔**（0.0.20）：

```python
import xarray as xr
ds = xr.open_dataset("run.nc", engine="h5netcdf")      # 複數資料需要 engine="h5netcdf"
ds["S21"].sel(Average_Current=158.61, method="nearest").plot()
abs(ds["S21"]).plot()                                   # 2D：軸名、刻度、單位自動帶上
ds.attrs["tags"], ds.attrs["project"], ds.attrs["user"]
```

- 每個掃描軸是一個座標，用顯示單位（例如 mA；`attrs["si_scale"]` 是換回 SI 的倍率）。
- 每個通道是一個變數，複數直接存。
- 沒量到的點是 NaN；`timestamp`、`retained` 是每點的時間與手動保留點。
- 點不在掃描格子上時，改成一維 `point`，各軸的實際值是沿 `point` 的座標。
- `attrs["labcontrol"]` 是完整的量測方案（JSON），拖回量測模塊可以套用同樣的設定。
- Lab Control 自己讀：`from labcontrol.data.readers import open_dataset`。

### 4. 儀器伺服器（連線、直接控制、驅動測試）

主視窗工具列「🖧 儀器伺服器」，或 `python main.py --server` 只開伺服器。對應 Labber 的 Instrument Server：

- **儀器清單**：`instruments.yaml` 的所有儀器與狀態（已連線 / 未連線 / 量測使用中 / 測試中 / 停用 / 錯誤）。
- **新增儀器**：選驅動、名稱、位址；「掃描 VISA」會用 `*IDN?` 辨識並建議驅動；電源可設安全上下限與斜坡。
  新增 / 移除 / 停用都會寫回 `instruments.yaml`（保留註解，原檔先備份到 `LAB/logs/backup/`），主視窗的儀器參數列表同步更新。
- **連線**只讀狀態、不改變輸出；**控制視窗**（雙擊儀器）可讀取全部、寫入變更、設定電源輸出（自動斜坡、可中止）、
  開關輸出、斜坡歸零後關閉、取得 VNA trace、看收發紀錄與指令耗時、手動送 SCPI。量測中的儀器只能讀。
- **驅動測試**：逐項讀取 / 寫回相同值 / 量測一次 / 小幅度輸出，每一步查錯誤佇列；報告存在 `LAB/logs/`。
  上機步驟見 `docs/INSTRUMENT_TEST.md`。

主視窗與儀器伺服器共用同一組連線（同一台儀器只開一次 VISA）。

### 5. 遠端量測（其他電腦控制量測電腦）

- 量測電腦：工具列「🛰 量測節點」（或 `settings.yaml remote.node_enabled: true`、`python main.py --node`）。
- 其他電腦：工具列「執行於」選節點 → 儀器列表換成節點的儀器 → ▶ 開始量測在節點上執行，量測監控視窗即時顯示、可暫停 / 停止；
  結束後量測檔經 Hub 自動下載到自己的資料夾。（自己這台的「執行於」不會列出自己的節點。）
- 中間是 NAS 上的 **Lab Control Hub**（網站，`http://192.168.50.2:8765/`；VPN：100.114.33.20）：網頁可以看所有電腦與量測進度、
  下載量測檔。安裝見 `deploy/hub/README.md`；每台電腦在「設定 ▾ → Hub 連線設定…」填 Hub 的 token（不是 NAS 帳密）。
- 任何人用新版開啟時，會自動請較舊的節點更新（量測中等結束，新版從 Hub 下載）。詳見 `docs/REMOTE.md`。
- **儀器跨電腦管理**：儀器伺服器以群組顯示，每台量測節點一個群組，另有「未歸屬」。
  - Hub 記錄每台儀器掛在哪台電腦；
  - 兩台電腦都連得到的網路儀器要拖到某個群組才能連線（其他電腦自動中斷）；
  - 每組都有全部連線 / 全部斷線；
  - 在任何電腦都能命令量測節點連線，並直接控制它的 DC 與 VNA。
- **Lab Control Monitor**（Lab APP 程式 `LabControlMonitor`）：看所有節點與儀器、控制儀器。
  「Hub 控制台」選新版 zip →「更新網站」（每一步即時顯示），也可以完全重建、重新啟動、停止、啟動。

### 5a. 量子工程平台（0.0.26 起：獨立程式，不用啟動器）

Lab Control 是量子工程平台的「量測」程式。平台用論文庫的帳號登入，和讀檔程式（LabLogViewer）、論文庫共用標籤與數據目錄。
架構、安裝與 API 見 [docs/PLATFORM.md](docs/PLATFORM.md)。

- 安裝：Windows 到 `http://192.168.50.2:8765/get/setup` 下載「一鍵安裝」（量測＋讀檔一起從 NAS 裝好）；
  Mac 在終端機貼 `curl -fsSL http://192.168.50.2:8765/get/mac | bash`（從 NAS 裝好量測＋讀檔）。
  只有第一次從網頁下載。之後站長一發佈新版，程式右下角就跳出更新通知（推播），按「立即更新」程式自己下載、重新開啟
  （量測中不更新）。「設定 ▾ → 版本檢查…」看目前版本、Hub 上的最新版、更新內容，也可以關掉推播。
- 功能更新包（0.0.27）：只改程式碼的新版只下載約 1 MB 的程式碼，幾秒就更新，不用換整個 .exe；
  新版開不起來會自動退回上一版。需要新套件時才下載整個 .exe / .dmg。
- 打包（站長）：`packaging/build_windows.bat`、`packaging/build_macos.command`（雙擊），產生的檔拖進平台網頁「控制台」→「全部發佈」。
  只改程式碼時不用重新打包：發佈 `tools/make_release.py` 做的 `LabControl_v<版本>.zip` 就好。
- 登入：工具列「平台 ▾ → 登入」（論文庫帳號；下次開啟會記得）。
- 量測電腦：「設定 ▾ → 量測電腦：開機自動開啟並上線」；Hub token 在「設定 ▾ → Hub 連線設定…」。
- 標籤：「檔案設置 → 標籤」是所有模塊共用的標籤，也寫進 .nc 檔的屬性 `tags`。
  「🏷 標籤與論文」可以從共用標籤勾選，並看每個標籤在論文庫裡的論文，點一下就開。
- 論文庫專案：「檔案設置 → 論文庫專案」挑選論文庫的專案，或「＋ 新專案…」直接建立。
  量完的數據歸到這個專案，標籤記到專案；資料夾規則可以用 `{project}`。
  「平台 ▾ → 用讀檔程式開啟專案」：NAS 的專案資料夾看得到就直接開，看不到就同步到本機再開。
- 存好的檔：
  - 會上傳到平台的數據目錄（「平台 ▾」可以關掉）；
  - 「檔案設置 → 已存的數據」可以拖到讀檔程式，或按「用讀檔程式開啟」（直接開這台電腦裝好的 LabLogViewer；
    裝在別的位置：`settings.yaml app.reader_path`）。
- 平台網頁的「在讀檔程式開啟 / 套用設定到量測 / 開啟專案」會送到你電腦上開著的 Lab Control 處理。
- 套用設定：把數據檔拖進 Lab Control 視窗，確認後套用（可以復原）。來源可以是檔案總管、LabLogViewer、平台網頁。
  - Lab Control 存的檔：還原整個方案；
  - 一般 Labber 檔：套用 VNA 設定與掃描範圍。

### 5b. 發佈：網頁控制台

平台網頁「控制台」：把檔案拖進來（可以一次多個）→「全部發佈」。
- 認得：Hub、論文庫（完整包 / 部分更新包）、Lab Control 與 LabLogViewer 的 .exe / .dmg、模塊 zip 與更新包。
- Hub 與論文庫網站由 NAS 上的控制代理更新：備份、建置、確認版本，失敗自動換回。
- .exe / .dmg / `LabControl_v*.zip` 發佈後，各電腦的 Lab Control 與 LabLogViewer 幾秒內收到推播，量測節點也會更新。

### 6. 淺色 / 深色模式

- 工具列右上 **🌙 / ☀** 一鍵切換（主視窗與儀器伺服器都有），所有視窗、流程圖、圖表即時換色。
- 「設定 ▾ → 外觀」可選 **淺色 / 深色 / 跟隨系統**（跟隨 Windows 的深色設定，系統切換時自動跟著變）。
- 選擇會寫回 `settings.yaml` 的 `app.theme`（`light` | `dark` | `system`），下次開啟沿用；`python main.py --theme dark` 只影響這次。

### 7. 模擬模式

沒有接儀器也能操作：`settings.yaml` 設 `app.simulate: true`，或命令列 `python main.py --sim`。工具列會顯示橘色「模擬模式」。

### 8. 命令列（進階）

```bash
python main.py [方案.scheme.yaml] [--sim] [--lab 其他 instruments.yaml]
python -m labcontrol init                    # 建立 / 補齊 LAB 資料夾
python -m labcontrol check                   # 連線所有儀器（唯讀）並顯示狀態
python -m labcontrol get DC3.level
python -m labcontrol set DC3.level 0.1586    # 超過 max_jump 自動走斜坡
python -m labcontrol run LAB\schemes\xxx.scheme.yaml
python -m labcontrol unlock VNA1             # VNA 卡住時恢復
python -m labcontrol resources               # 掃描 VISA 資源並用 *IDN? 辨識
python -m labcontrol test DC1 --write-same   # 驅動測試（報告存到 LAB/logs）
python -m labcontrol nodes [--update]        # 列出 Hub 上的量測節點與電腦（--update 請較舊的節點更新）
python -m labcontrol hub                     # 在這台電腦執行 Lab Control Hub（沒有 NAS Docker 時）
python -m labcontrol node                    # 不開視窗，以量測節點執行
python -m labcontrol.apps.web.server         # 網頁電源面板（port 在 settings.yaml web:）
```

---

## 二、開發者

### 1. 專案結構（符合 Lab APP 發佈格式）

| 檔案 | 內容 |
|---|---|
| `main.py` | 主程式（`.entry`） |
| `requirements.in` / `requirements.txt` | 套件清單（開發另有 `requirements-dev.txt`） |
| `.python-version` | 3.12 |
| `.entry` / `.readme` / `.icon` | `main.py` / `README.md` / `assets/icon.ico` |
| `labcontrol/` | 程式碼（`__init__.py` 內 `__version__`、`APP_NAME`） |
| `labcontrol/defaults/` | 第一次啟動複製到 LAB 資料夾的預設檔 |
| `labhub/` | Lab Control Hub（NAS 中繼網站，只用標準函式庫；`__version__` 與 Lab Control 相同） |
| `deploy/hub/` | Hub 的 Docker 設定（`docker-compose.yml`）與安裝說明 |
| `labmonitor/`、`monitor_main.py` | Lab Control Monitor（只用 PyQt6；`tools/make_release.py` 產生 Lab APP 程式資料夾）；`labmonitor/style.py` 是共用外觀 |
| `labcontrol/apps/qt/live/` | 即時監控（電源群組卡片、VNA） |
| `tools/make_release.py` | 產生三個發佈檔（Lab Control、Monitor、Hub） |
| `docs/releases/vX.Y.Z*.md` | 每一版的版本說明 |
| `CHANGELOG.md` | 歷史修改紀錄 |

程式碼裡**不寫死**任何實驗室專屬的值：可調的值一律從 `labcontrol.settings.setting("...")` 讀（預設值在 `labcontrol/defaults/settings.yaml`），儀器相關的值一律在 driver 的參數表或 `instruments.yaml`。

### 2. 發佈新版本（每一版都要做）

1. 修改程式；新增儀器請依 `docs/DRIVER_GUIDE.md`。
2. 更新版本號：`labcontrol/__init__.py`、`labhub/__init__.py`、`labmonitor/__init__.py` 的 `__version__` 與 `pyproject.toml` 的 `version`。
3. 新增 `docs/releases/v<版本>.md`（可複製上一版的格式），並在 `CHANGELOG.md` 最上面加一段。
4. 確認沒有程式檔被 git 排除：`git status --ignored`（Ignored 清單不能出現 `labcontrol/` 底下的檔案；0.0.1a 就是因此啟動失敗）。
5. 測試：`pip install -r requirements-dev.txt`，`pytest`（Windows PowerShell 直接執行即可；Linux 無螢幕時加 `QT_QPA_PLATFORM=offscreen`）。
6. Lab APP →「發佈」：專案資料夾選本資料夾、程式名稱 `LabControl`、主程式 `main.py`、說明文件 `README.md`、圖示 `assets/icon.ico`、Python 3.12。
   - 版本號與 `labcontrol/__init__.py` 的 `__version__` 一致（純數字，可以用 Lab APP 的「+修正」遞增）。
   - 「版本說明」貼上 `docs/releases/v<版本>.md` 的「摘要」段落。
7. 已發佈的版本不能覆寫；發現問題就發佈下一個版本號。

### 3. 文件

- `docs/DRIVER_GUIDE.md` — 儀器 driver 撰寫規範（新增儀器必讀）
- `docs/INSTRUMENT_TEST.md` — 上機測試指南（用儀器伺服器驗證驅動）
- `docs/REMOTE.md` — 遠端量測（Lab Control Hub、量測節點、監控網頁、自動更新、安全）
- `deploy/hub/README.md` — 在 NAS 安裝 / 更新 Hub
- `deploy/monitor/README.md` — （選用）把 Monitor 打包成單一 exe
- `docs/ARCHITECTURE.md` — 架構、事件、如何擴充
- `docs/MIGRATION.md` — 舊程式對照、行為差異、上機前檢查
- `docs/ROADMAP.md` — 版本規劃
- `CHANGELOG.md`、`docs/releases/` — 版本紀錄
