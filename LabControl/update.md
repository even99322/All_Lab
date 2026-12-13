# 更新紀錄（1.0.41，已改版本號，尚未發佈）

> 基礎版本：GitHub main 的 **1.0.40**（`LabControl/母版`，commit `fb14d8c`）→ 這次的改動標為 **1.0.41**。
> 2026-12-13 已改 `labcontrol/__init__.py`、`labmonitor/__init__.py`、`pyproject.toml`，並寫好 `CHANGELOG.md` 與 `docs/releases/v1.0.41.md`。**還沒發佈**。
> 所有驗證都用模擬儀器或假連線，沒有連接任何實機。測試：`tests/test_1041_features.py`。

| # | 項目 | 主要檔案 |
|---|---|---|
| 1 | 📱 QR code 標示：標題寫這台是哪台量測電腦（`core/nodes.display_name`）；每個 QR code 標網路（Wi-Fi / 有線），系統對外連線用的那個標「⭐ 建議掃這個」排第一 | `apps/qt/live/phone_dialog.py`、`apps/web/server.py`（`lan_interfaces`） |
| 2 | ▶ 開始量測時以流程圖為主：一定比對、只寫訊息（一樣 / 不同 / 流程圖沒指定而沿用的項目）；背景量測不再比對 | `measure/procedure.py`、`measure/experiment.py`、`drivers/rohde_schwarz/vna.py`（`settings_not_given`） |
| 3 | 📱 手機 ⏻ ON / OFF：每次先跳確認；`POST /api/power`（隨機碼、量測中 409）；跟電腦 ⏻ 同一套 `source_resume` | `apps/web/server.py`、`apps/web/templates/yoko_panel.html` |
| 4 | ⭐ 依星號產生組合（A：只看目前這個點） | `apps/qt/workbench/qc_window.py` |
| 5 | 🩺 排錯模式（`measure.troubleshoot`，預設關）：每點時間分解、多開非量測 port（打訊號）、量測沒選到的 port 在接收（只告知、不幫使用者關）、特別慢的點、數據異常；metadata `troubleshoot` | `measure/troubleshoot.py`、`measure/runner.py`、`core/timing.py`、VNA / 模擬 VNA 的 `troubleshoot_info` |
| 6 | 🧪 模擬模式、🩺 排錯模式的開關放在「設定 ▾」 | `apps/qt/workbench/window.py` |
| 7 | 🔔 提示音加 6 個音檔（使用者提供，`LabControl/音檔/`；台灣警報音依使用者 2026-12-13 決定不放進公開 repo）：Windows `winsound.PlaySound`、macOS `afplay`、Linux `paplay`/`aplay`，背景執行緒播；找不到音檔或播放程式退回系統提示音 | `apps/qt/sound.py`、`apps/qt/sounds/*.wav`、`measure/conditions.py`（`SOUNDS`）、`pyproject.toml`、`packaging/build_app.py` |
| 8 | 🧪 模擬模式量完不存檔（一般存檔、分段存檔、逐點備份、多組合匯出都不寫；`data.save_when_simulated: true` 才存，測試用這個） | `measure/experiment.py`（`saves_data`）、`defaults/settings.yaml`、`tests/conftest.py` |
| 9 | ⚡ 量測監控合併重畫（Windows 測試時修正，2026-12-13 合併回來）：模擬手動循環每秒約 30 筆，以前每筆整張重畫 → 視窗沒有回應；改成最多每 0.1 秒畫最新一筆（越慢間隔越長，最長 1 秒），沒畫到的熱圖欄照樣填，開始 / 退回 / 結束時先畫完 | `apps/qt/workbench/monitor_panel.py`、`tests/test_1041_monitor_coalesce.py` |
| 10 | 🔔 匯入自己的提示音（只收 WAV，複製到 `LAB/sounds/`，樣式 `user:<檔名>`）：「條件…」的「📂 匯入…」/「🗑」，「設定 ▾ → 🔔 提示音…」可試聽、改名、刪除；音檔不見時改用系統提示音 | `apps/qt/sound.py`、`apps/qt/sound_dialog.py`、`apps/qt/trigger_dialog.py`、`apps/qt/workbench/window.py`、`measure/conditions.py` |
| 11 | 🌗 Solara 每個時段的辨識度：清晨 / 黃昏原本座標軸 2.6 : 1、強調色 1.4 : 1、曲線 2.3 : 1 → 前景色自動推到文字 ≥ 4.5、曲線 / 強調色 ≥ 3（`solara/colors.readable`）；QC、EP、磁場校正的圖改成跟著背景（`theme.follow_plots`），條件試算換色時重畫；QC 清單、EP、公式列的紅 / 橘 / 藍 / 灰狀態文字改用 `theme.ink()`（對比 ≥ 4.5），QC 清單換色時重算。每 15 分鐘一個時段逐一檢查 6 個視窗（共 96 個時段）全部通過 | `apps/qt/solara/colors.py`、`apps/qt/theme.py`、`workbench/qc_window.py`、`live/ep_window.py`、`fieldcal_dialog.py`、`workbench/heat_cuts.py`、`trigger_dialog.py` |

第 3 點推翻 1.0.36（2026-12-07）「手機上不能開關」的決定：使用者 2026-12-13 要求加上，並且降電流前一定要先確認。

### 第 3 點的兩個問題（使用者 2026-12-13 問）

- **會不會把 server 收到的都移過去？** 只在打開「📱 手機控制」那一刻，把這台電腦儀器伺服器裡**已連線**的電源（不含電磁鐵組本身）放上手機；之後才連線的要關掉開關再打開。另一台量測電腦的電源不會出現。
- **改名有沒有影響？** 改名要先中斷連線，改完以新名字重新載入 → 手機上那台會消失，要重新連線並重開開關、重新掃 QR code（隨機碼會換）。「上次關閉」的值依儀器位址記，改名不會不見；流程圖、範本、群組裡的舊名稱改名時一起改。

---

# 更新紀錄（1.0.36）

> 基礎版本：1.0.35 → **1.0.36**（2026-12-09 已改 `labcontrol/__init__.py`、`labmonitor/__init__.py`、`pyproject.toml`，
> 並寫好 `CHANGELOG.md` 與 `docs/releases/v1.0.36.md`）。**還沒發佈、還沒上傳 GitHub**。
> 所有驗證都用模擬儀器或假連線，沒有連接任何實機。

---

## 1. VNA 偏移量記錄（只讀）

量測開始時，ZNA 的兩種偏移量會跟功率、IF 頻寬一起寫進資料檔的儀器設定：

| 參數 | 讀法（SCPI） | 和存檔資料的關係（ZNA 手冊 Data flow） |
|---|---|---|
| `port_delays` | `SENS<ch>:CORR:EDEL<port>?`（每個 port） | port offset 在 SDATa **之前** → **已包含**在存的複數資料裡 |
| `trace_offsets` | `DISP:CAT?` → `DISP:WIND<w>:TRAC:CAT?` → `DISP:WIND<w>:TRAC<n>:Y:OFFS?` | trace 的 Shift Response 在 SDATa **之後** → 只影響 ZNA 畫面，資料**不含** |

- 只查詢，不改儀器任何設定。模擬 VNA 會給出同樣格式的值（都是 0）。
- 檔案：`labcontrol/drivers/rohde_schwarz/vna.py`、`labcontrol/drivers/sim/sim.py`
- 測試：`tests/test_drivers.py`（假連線，確認寫入指令 0 條）、`tests/test_runner.py`（模擬量測寫進檔案）

## 2. QC 挑選視窗：進階「多組合匯出」

同一個點保留了好幾筆暫存，想要的不只一筆時使用。**一般用法完全不變**：沒勾「進階」就跟以前一樣，每點挑一筆、存一個檔。

**操作：**
1. QC 視窗右下勾「**進階：多組合匯出**」，會打開另一個「**組合清單**」視窗（可拖到旁邊或第二個螢幕；
   之後用「組合清單…（N）」按鈕再打開）。**QC 視窗本身的版面與三張圖的大小跟原本一樣**。
2. 中間的 trace 清單每筆前面多一個勾選框。把這個點要的幾筆勾起來，在組合清單按「**依勾選產生組合**」，勾幾筆就新增幾個組合（其他點沿用上一個組合）。
3. 也可以在組合清單直接按「＋ 新增組合（複製上一列）」，再改不一樣的格子；可刪除、上下移。
   - 跟前面重複的組合以紅框標示，存檔時自動略過。
4. 每一列 = 一個檔。其他點、設定、掃描軸、量測方案都一樣，只有保留多筆的點用的筆不同。
5. 按「完成 QC：依組合存檔（N 個）」時，會列出所有預計的檔名讓你確認；檔名有問題（已存在、不合法字元、重複）會先擋下來。

**命名（不分檔時）：**

| 方式 | 例子 |
|---|---|
| 接續編號（預設） | 已有 `A_1`、`A_2` → `A_3`、`A_4`、`A_5`、`A_6`（跟平常同名自動加編號一樣；連 `A` 都沒有時第一個是 `A`） |
| 自訂起始號 | 從 `_10` 開始：`A_10`、`A_11`…（已存在的號碼跳過） |
| 加上組合內容 | `A_點1第4筆_點2第2筆` |
| 自訂樣板 | 欄位：`{name}` 原檔名、`{n}` 組合序號、`{picks}` 組合內容、`{date}` 今天（YYYYMMDD） |
| 每個組合自己打檔名 | 組合清單多一欄「檔名」 |

**分檔（每段一個檔）時：** 平常的分檔照舊；每一段只多存「跟第一個組合不同」的變化，命名接在後面：
- 段落標籤是 p 編號（重複掃描）：接在最後一段後面繼續編號，例如 `p1`～`p5` 之後是 `p6`、`p7`…
- 段落標籤是數值：同一個標籤後面加編號，例如 `A_53mA_2`、`A_53mA_3`

**其他：**
- 每個檔的 `labcontrol` 屬性都記錄「第幾個組合、每個點用第幾筆」（分檔時還記錄是哪一段的變化）。
- 背景量測只在第一個組合做一次；後面的組合用同一個背景去背，**不會再動儀器**。實驗記錄整次只記一筆。
- 原始檔 `.lm.h5` 不變，所有暫存照樣保留。
- 多組合的檔名萬一在存檔時才出問題，會自動改用目前的選擇存一個檔，**數據不會遺失**。
- 檔案：`labcontrol/measure/combinations.py`（新）、`labcontrol/measure/experiment.py`、`labcontrol/apps/qt/workbench/qc_window.py`、`labcontrol/apps/qt/workbench/monitor_panel.py`、`labcontrol/data/dataset.py`

## 3. QC 挑選視窗：Transform、y²、公式

顯示選項放在最上面「判定條件」那一行原本空著的右邊，**不多佔高度**（只改上方 Magnitude 圖的顯示；QC 判定與存檔都用原始數據）：
- **Transform**：Mag (dB)（原本的）／**Linear Mag**
- **y²**：把目前 Transform 的結果平方（Linear Mag + y² = |S|²）
- **公式**：`ƒ x=[    ] y=[    ] [啟用]`。打字時，預覽浮在輸入框下方（不佔版面，離開輸入框就消失）；公式有錯時輸入框變紅，預覽顯示原因。順序：Transform → y² → 公式。
  - 公式引擎**直接從讀檔程式（LabLogViewer）複製**（`analysis/safe_expr.py`、`analysis/formula.py`），寫法完全一樣：
    LaTeX（`\frac{x}{10^9}`、`\sqrt{y}`、`\log_{10}|y|`）、讀檔程式寫法（`x^2`、`|y|`、`20log10(y)`）、Python（`x**2`、`np.log10(y)`）。
  - 預覽：有 matplotlib 時排版成數學式，沒有時用一般文字（`√`、`log₁₀`、上標）。
  - 視窗窄時輸入框也較窄，長公式會捲動，完整內容看浮動預覽；視窗加寬時輸入框跟著變寬。
- 為了放進同一行，按鈕文字縮短：「⭐ 與全達標的置頂」→「⭐/置頂」（完整說明在滑鼠提示）。
- **三張圖的大小（同一個 1400×880 視窗）**：原版 783×246 → 新版 804×246（高度相同、寬 +21）；打開進階也不變。
- 這些顯示設定下次打開 QC 視窗會沿用。
- 檔案：`labcontrol/apps/qt/formula_widgets.py`（新）、`labcontrol/analysis/formula.py`（新）、`labcontrol/analysis/safe_expr.py`（新）

## 4. 流程圖：▶ 預覽執行

流程圖工具列多了「**▶ 預覽執行**」、「⏸」與速度（慢／中／快）：
- 光點沿連線走，輪到的節點發光，剛走過的節點慢慢變暗（看得出軌跡）。
- 迴圈旁顯示目前第幾圈（例如 `⟲ 3 / 41`）；巢狀迴圈時外圈每走一步，內圈完整繞一輪。
- 點數多的迴圈播前 3 圈和最後 1 圈，中間快轉，計數器照樣顯示真實圈數。
- 滑鼠停在按鈕上會顯示整個方案的點數與預估時間（與工具列右邊的「預估」同一個計算）。
- **只是動畫**：不會連接或控制任何儀器，也不會改方案；一改方案預覽就停止。
- 檔案：`labcontrol/scheme/preview.py`（新）、`labcontrol/apps/qt/workbench/graph_view.py`

## 5. 量完一次量測 → 讀檔程式的寵物經驗值

量測結束、存好檔之後，送給讀檔程式（LabLogViewer）的訊息多帶一段「這次量測」的資訊，讀檔程式依此給寵物經驗值
（計算方式在讀檔程式的說明「桌面寵物」）。

| 情況 | 送出的訊息 | 經驗值 |
|---|---|---|
| 本機量測、自動開檔 | `{"cmd": "open", "path": …, "measurement": {…}}` | 100% |
| 關掉自動開檔、或分檔量測 | `{"cmd": "exp", "measurement": {…}}`（**只記經驗，不開視窗**） | 100% |
| 遠端量測：量測的電腦（節點） | `{"cmd": "exp", …}` | 20% |
| 遠端量測：發起的電腦 | 下載完開檔時一起送；沒下載 / 下載失敗 / 上傳失敗時改送 `exp` | 80% |

- `measurement` 內容：`run_id`、`minutes`（第一點到最後一點的時間，**扣掉暫停**）、`fraction`（完成點數 ÷ 預計點數）、`share`、`paths`。
  同一個 `run_id` 只算一次。
- 讀檔程式沒開：以 `--pet-exp '<json>'` 啟動；沒有要開的檔時記完就結束，不開視窗。
- 遠端：節點在 `remote.files` 事件裡多帶 `pet`（run_id、minutes、fraction）；上傳失敗或關掉上傳時也會送一個沒有檔案的事件，發起端照樣拿到 80%。
- 量測時暫停的總秒數記在數據的 `paused_seconds`（只是記錄，不影響數據）。
- 不想送：`settings.yaml` 設 `lablogviewer.pet_exp: false`。寵物經驗值出任何錯都不影響量測與存檔。
- 檔案：`labcontrol/integrations/lablogviewer.py`、`labcontrol/measure/runner.py`、`labcontrol/apps/qt/workbench/monitor_panel.py`、
  `labcontrol/remote/node.py`、`labcontrol/apps/qt/workbench/remote_mixin.py`
- 讀檔程式那邊（LabLogViewer/main）：`app/pet/progress.py`、`store.py`、`manager.py`、`hooks.py`、`main.py`、說明 `help/zh|en/settings-pet.md`

## 6. 條件觸發：符合條件自動進入手動步進（可自動結束）

自動掃描中，每一點**量完第一筆**就檢查你設的條件；成立時依設定動作：

| 觸發後 | 說明 |
|---|---|
| **進入手動步進**（預設） | 停在這一點循環量測；跟平常的手動步進一樣，之後一直手動，要自己取消勾「手動步進」才回到自動 |
| 　└ 保留此點所有暫存 | 觸發時幫你勾上（量測監控裡還是可以取消） |
| 　└ **自動結束**（原本規劃的「單點多掃」，已併入） | 量滿 N 筆，或「離開條件」連續 M 筆成立就結束這一點；結束後選**回到自動掃描**或**保持手動**；上限 N 筆 / T 秒；按「✅ 記錄並下一點」可提早結束 |
| 暫停 / 停止 | 觸發的那一點存好後暫停 / 停止 |

**條件**（可以加很多條）：

- 量：Magnitude (dB)、Lin Mag、Phase、Unwrap Phase、Real、Imag、**Polar 距離**（到中心 (Re, Im) 的距離，圓形範圍）、Delay
- 看哪裡：整條曲線任一點 / 每一點、指定頻率、頻率範圍內、最小值、最大值、平均
- 比較：`>` `<` `≥` `≤`、在範圍內 / 範圍外（`下, 上`）、≈（`目標 ± 容許差`）；數值可帶單位：`-20 dB`、`1 µ`、`5.12 GHz`、`45°`
- 組合：全部成立 / 任一成立；可要求「必須在同一個頻率點成立」；連續 N 筆成立才觸發（避免雜訊誤觸發，確認用的那幾筆也保留）
- 例：`S21 Magnitude 任一點 > -20 dB` **而且** `S21 Polar 距離 (0,0) 任一點 < 1 µ`

**介面：**
- 「檔案設置 › 執行」多一列「🎯 條件觸發」：啟用、設定…、目前條件的摘要；設定跟著量測方案存。
- 設定視窗：條件表（每條即時顯示最新一筆的值與 ✓ / ✗）、組合、觸發後；右邊「用最新一筆試算」（Polar 放大到中心並畫出圓）；
  「存成預設」寫到 `settings.yaml` 的 `run_defaults.triggers`。
- 量測監控：控制列「🎯 條件觸發：開 / 關」「條件…」（量測中修改立刻生效，並寫回方案）；觸發狀態列（等待中顯示最新一筆的值、
  觸發後顯示第幾點與數值、自動結束中顯示進度）；曲線上畫門檻線與觸發頻率、Polar / Smith 上畫圓。
- 提示音：叮咚 / 嗶 / 系統提示音，可設次數、可試聽。Windows 用內建的 winsound，其他系統用系統提示音。
- 「檢查與估時」：條件寫錯、或用到這個方案沒量的通道 → 列為錯誤。
- 觸發時自動勾上的「手動步進」不會帶到下一次量測；你自己勾的照舊保留。
- 遠端量測（執行於其他量測電腦）：觸發狀態會傳回來，量測中也可以改條件。

**資料：** 觸發的點在 `notes["trigger"]` 記下動作、條件、當時的值與頻率、結束方式（量滿 / 離開目標 / 上限 / 手動）、筆數。

- 設定寫法（實驗 YAML / 方案的 `run.triggers`）：見 `labcontrol/measure/conditions.py` 開頭說明。預設關閉，舊方案不受影響。
- 檔案：`labcontrol/measure/conditions.py`（新）、`labcontrol/measure/runner.py`、`labcontrol/scheme/compile.py`、
  `labcontrol/remote/codec.py`、`node.py`、`client.py`、`labcontrol/defaults/settings.yaml`、
  `labcontrol/apps/qt/trigger_dialog.py`（新）、`labcontrol/apps/qt/sound.py`（新）、
  `labcontrol/apps/qt/workbench/files_panel.py`、`monitor_panel.py`、`window.py`、`remote_mixin.py`
- 之後再做（已寫進 `docs/ROADMAP.md`）：Hub 手機推播多一類「量測觸發」。
- **還沒在實驗室的 Windows 電腦實際聽過提示音**（開發機是 macOS）。

## 7. 從讀檔程式拖數據過來：成功率、標籤、拖放記錄

起因：從讀檔程式（LabLogViewer）把數據拖到量測程式，常常是「不能放」游標、沒反應。

**原因（從程式碼查到）與修正：**

| 原因 | 修正 |
|---|---|
| 讀檔程式判斷「檔案不存在」時什麼都不帶（Windows 超過 260 字的路徑也會被判成不存在） → 量測程式沒有可用的路徑 → 不能放 | 讀檔程式用長路徑判斷；真的找不到時，在讀檔程式狀態列說明，不再沒反應 |
| 放下後才在背景讀拖進來的資料（跨程式拖放的資料只在放下那一刻有效） → 偶爾「沒有可用的數據檔」 | 放下時就先取出路徑與標籤 |
| 開檔加檔案鎖：讀檔程式正在寫標籤、Labber 開著檔案時打不開（已用兩個程序實測：加鎖 → unable to lock） | 不加鎖、只試一次；失敗說明原因（檔案不存在／被其他程式使用／沒有權限／不是數據檔） |
| 讀檔程式拖的是「目前選取的那一列」，不一定是按住的那一列 | 拖滑鼠按下的那一列（一次一個檔） |

**標籤：** 拖過來有標籤就**取代**這次量測的標籤（「檔案」分頁的標籤欄），沒有就不動。
- 優先用讀檔程式帶來的標籤（它畫面上看到的，包含還沒寫進檔案的）；沒帶時從檔案讀：
  `.nc` 讀根目錄 `tags`，Labber 讀 `/Tags` 群組（原本讀錯位置，幾乎都讀不到）。
- 確認視窗會先寫「標籤會換成：…」。

**拖放記錄 `LAB/logs/drop.log`：** 每次拖進來、放下各記一行（滑鼠移動不記；同一次拖曳只記一次），例如：

```
2026-12-06 19:21:06 drop 主視窗 formats=[x-lablogviewer-measurement-drag,uri-list,text,x-qel-data] path=…/0908 X2 Flux-dep.nc exists=yes ext=.nc → 開成方案「…」 tags=2
2026-12-06 19:25:40 enter 主視窗 formats=[x-lablogviewer-measurement-drag] path=— exists=— ext=— → 拒絕：沒有檔案路徑（讀檔程式找不到這個檔案）
```

- 量測程式完全沒有記錄 → 拖曳根本沒送到（例如其中一個程式用「以系統管理員身分執行」，Windows 會擋掉）。
- 超過 1 MB 換新檔，只留一個舊檔。記錄失敗不影響拖放。

- 使用者決定：舊的 Labber 檔維持原本的做法（不另外「用這個檔建立新方案」）。
- **「標籤與論文」視窗多一區「📘 讀檔程式的標籤（這台電腦）」**（使用者 2026-12-06 核定）：
  - 依讀檔程式的分類（Project、Level、Board Design、Data Analysis、Other）列出；**Project、Level 單選**（勾了新的，同分類舊的自動取消），其他多選。
  - 只讀這台電腦讀檔程式的 `state/tags.json`（位置照讀檔程式的規則：指標檔 → 預設資料夾 → 舊版位置），**不會改讀檔程式的任何檔案**；
    右上角寫出讀的是哪個檔。有選論文庫專案時排在專案標籤後面、平台共用標籤前面。
  - 找不到清單：那一區變灰並說明原因，標籤照樣可以勾、可以手打。
  - 搜尋框也會找到第三層的標籤；視窗的 OK / Cancel 改成「確定 / 取消」。
  - 量完存的檔帶這些標籤，讀檔程式掃描時會採用檔案裡的標籤，所以會同步回去。
  - 檔案：`labcontrol/integrations/llv_tags.py`（新）、`labcontrol/apps/qt/platform_ui.py`（`TagPickerDialog`）；
    測試 `tests/test_136_viewer_tags.py`（6 項）；`tests/test_platform_lc.py` 配合多出的一區調整等待條件；
    `tests/conftest.py` 讓測試不讀使用者真正的讀檔程式標籤。
- 檔案：`labcontrol/apps/qt/drop_log.py`（新）、`labcontrol/apps/qt/platform_ui.py`、`labcontrol/apps/qt/workbench/window.py`、
  `labcontrol/integrations/file_settings.py`；讀檔程式：`app/gui/measurement_transfer_ui.py`、`app/gui/browser_window.py`、
  `app/localization/ui_strings.py`
- 測試：`tests/test_136_drop.py`（9 項：能不能放的各種情況、放下後資料被清掉照樣成功、標籤取代 / 沒有就不動、
  .nc 與 Labber 標籤位置、別的程序開著檔案時讀得到、失敗與拒絕都寫進記錄、同一次拖曳只記一次）；
  讀檔程式 `tests/test_v22_drag_to_labcontrol.py`（5 項）。`tests/test_0031.py` 配合 `drop()` 多一個「拖進哪個視窗」參數調整。另外用兩個程式各自的程式碼做了一次交接：
  讀檔程式（PySide6）產生的拖曳資料交給量測程式（PyQt6）→ 接受、開成方案、標籤換成讀檔程式的。
  **還沒有用滑鼠在兩個視窗之間真的拖過**，也還沒在實驗室的 Windows 電腦試。

## 8. 外觀：經典與 Solara｜日影兩種風格（第一階段）

**兩種風格，只能在「設定 → 外觀」換**（使用者 2026-12-06 決定）：

| 風格 | 三種模式 | 存在 settings.yaml |
|---|---|---|
| 經典（原本的樣子） | 淺色、深色、跟隨系統 | `app.theme` |
| Solara｜日影 | 淺色（日光，09:00）、深色（月光，22:30）、時刻變換（跟著現在的時間） | `app.solara` |

- 風格存在 `app.style`（`classic` / `solara`，預設 classic）；兩種風格各自記得自己的模式。
- **工具列按鈕**（原本的 🌙 / ☀）顯示**目前**的模式，按一下在目前風格的三種之間輪流：
  經典 🌙 深色 → 🖥 跟隨系統 → ☀ 淺色 → 🌙…；Solara 🌙 深色 → 🌗 時刻變換 → ☀ 淺色 → 🌙…。
  滑鼠提示寫目前的模式、按了會換成什麼（時刻變換還寫現在是晨光 / 正午 / 夕陽…）。儀器伺服器視窗的按鈕一樣。
- **不做** Solara 的粒子開關（量測程式只用這顆按鈕）。
- Solara 的光源、時刻、天空光層從讀檔程式複製過來改成 PyQt6（`labcontrol/apps/qt/solara/`：`light.py`、`engine.py`、
  `skywash.py`，新的 `colors.py` 把 Solara 顏色表對到量測程式的顏色名稱）。
  - 介面、流程圖的畫布與節點跟著光影；**數據圖也跟著變色**（使用者決定）：底色 = 畫布色往文件色 10%（比背景亮一點），座標軸用次要文字色；曲線顏色與成功 / 警告 / 錯誤的顏色不變。經典風格的圖表照原本。
  - 主視窗、即時數據、量測監控各有一層天空光（白天的光暈、傍晚的橘光、晚上的月亮與星星），數據圖的位置挖空不蓋（圖表本身已經跟著變色）。
  - 時刻變換重新上色整個程式約 1–2 秒（無視窗測試環境量到 1.8–2.2 秒），所以跟讀檔程式一樣：
    **至少隔 10 分鐘、等 15 秒沒有操作**才換；一直在操作最晚 45 分鐘也會換。天空光層照常每分鐘慢慢移動。
    量測在背景執行緒，重新上色不影響量測。
- 順便修正（經典也會發生）：熱圖讀值、曲線上方的小標題換外觀時沒有跟著換色。
- **第二階段（使用者 2026-12-06 要求，只有 Solara 有；經典照原本）**：
  - 控制項：從讀檔程式移植 `SolaraStyle`（`labcontrol/apps/qt/solara/style.py`、`paint.py`、`geometry.py`）——
    按鈕凸起（影子跟著光源方向與時間）、輸入框 / 下拉選單 / 數字框凹下去、選中的分頁凸起、主要按鈕用強調色、
    勾選框 / 圓形選項 / 進度條 / 滑桿 / 清單選中列（G3 膠囊）都用 Solara 的畫法，全部是 G3 連續圓角。
    工具列上的按鈕平常是平的，滑鼠移上去才浮起來。自己設了底色的按鈕（綠色「開始量測」、模擬模式標籤）照原本。
  - 量測程式多加的：凹槽與凸起按鈕外圍一圈很淡的 G3 細邊（月光下也看得出哪裡能輸入、能按）。
  - **分頁列 = 凹槽挖孔、選中的凸起**（使用者 2026-12-06 圈「檔案設置」的分頁要求，相關的一起）：所有分頁列
    （檔案設置、量測監控、其他視窗）整條是一條凹槽，選中的分頁在槽裡凸起，滑鼠移過的淡淡浮起。
    圖表格式列（量測監控、即時數據的 dB Mag / Phase / Smith / Polar…，一次只能選一個）也一樣：
    格式鍵放進 `solaraSegmented` 容器，Solara 時容器畫凹槽、選中的格式凸起、其他是平的；經典不畫任何東西、間距照舊。
  - Solara 用自己的 stylesheet（`labmonitor/style.py` 的 `qss(..., solara=True)`）：大小、邊距跟原本一樣，
    控制項底色透明讓 Solara 畫在下面；清單、群組、分頁、選單、文字框加圓角；捲軸維持原本細的樣子（顏色跟著 Solara）。
  - 換色掃光轉場（`transition.py`、`motion.py`）：舊畫面先蓋著，換好後一道柔光沿光源方向掃過（約 1.1 秒）；
    系統開「減少動態效果」時直接換。切換模式、切換風格、時刻變換的自動重新上色都會有。
  - 修正：主視窗外框的 stylesheet 沒有選擇器，會把底色套到所有子元件，蓋掉 Solara 畫的凹槽；Solara 時改成只套外框
    （經典照原本，畫面逐像素比對跟改之前一樣）。
  - 修正：Qt 有 stylesheet 時 `app.style()` 會被包一層，原本每次換色都重裝 SolaraStyle（慢、切回經典拆不掉）；改成自己記住。
  - 修正（錄 GIF 時發現）：換模式時光源滑行約 1 秒，這段時間凹槽 / 凸起用滑行中的顏色畫，跟已換好的 stylesheet 對不上（深色背景上出現淺色輸入框、文字看不見）；改成跟讀檔程式一樣用「已套用」的顏色畫，滑行只改光的方向與影子。
- 讀檔程式 Solara 還有、這裡沒搬的：G3 外框模組（容器改用 stylesheet 圓角近似）、玻璃捲軸、粒子開關（使用者決定不要）。
- 檔案：`labcontrol/apps/qt/theme.py`、`labcontrol/apps/qt/solara/`（新：light、engine、skywash、colors、style、paint、geometry、transition、motion）、
  `labcontrol/apps/qt/workbench/window.py`、`labmonitor/style.py`（自訂顏色、Solara stylesheet）、
  `labcontrol/defaults/settings.yaml`；測試 `tests/test_136_solara.py`（9 項）；
  `tests/test_workbench.py::test_light_dark_theme_switch` 改成新的按鈕行為（顯示目前模式、三種輪流）。
- 還沒在 Windows 實機看過；Lab Control Monitor（另一個程式）維持經典。

## 9. 同名檔案的編號從 _2 開始（跳過 _1）

以前遇到同名檔案會存成 `CPAEP_1`，跟原本的 `CPAEP` 分不清哪個才是第一個；現在沒有編號的 `CPAEP` 就是第 1 個，
重複存從 `_2` 開始（括號模式同樣從 `(2)` 開始）。下拉選單本來就寫「加 _2、_3…」，現在程式與說明一致。

| 資料夾裡已有 | 再存 `CPAEP` | 以前 | 現在 |
|---|---|---|---|
| `CPAEP` | | `CPAEP_1` | `CPAEP_2` |
| `CPAEP`、`CPAEP_2` | | `CPAEP_3` | `CPAEP_3` |
| `CPAEP`、`CPAEP_1`（以前存的） | | `CPAEP_2` | `CPAEP_2` |

- QC「依組合存檔」的接續編號模式一樣：`A`、`A_2`、`A_3`…（自訂起始號、自訂樣板照使用者設定，不受影響）。
- 沒改：檔名結尾原本就有的數字仍會被當成編號往下接（`sample_5` 重複存 → `sample_6`），使用者 2026-12-06 決定先只跳過 _1。
- 程式：`labcontrol/data/naming.py` `unique_filename`、`labcontrol/measure/combinations.py` `next_sequential`；
  測試 `test_data`、`test_qc_combinations`、`test_runner` 的預期檔名跟著改。

## 10. 電源：關閉時記住、開啟時升回去；📱 手機控制；VNA 設定被改過會改回（1.0.36）

### 電源「關閉時記住、開啟時升回去」（即時數據的電源卡片；手機網頁只顯示，不能按）
- 卡片標題下面一列：**⏻ 輸出 ON / OFF**、**電流 / 電壓**（源功能，只在輸出關閉時能換）、斜坡狀態。
- 輸出開著時按 ⏻：記住目前的值、源功能、量程 → 斜坡降到 0 → 關閉輸出；卡片顯示「上次關閉：+104.009 mA（12-07 14:20）」。
- 輸出關著時按 ⏻：先問「上次關閉前是 104.009 mA，要開啟並升回去嗎？」（開啟並升回 / 開啟（維持 0）/ 取消）
  → 依目標值自動挑最小夠用的量程 → 開輸出 → 斜坡升回去。
- 「前往」目標超過目前量程：輸出關著 → 自動換到夠用的量程；輸出開著 → 擋下來並說明（量程只在輸出關閉時換）。
- 速率：卡片的速率欄；空白 = 10 mA/s（settings.yaml `live.power_rate_mA_s`；跟實驗室筆記本 ccukit
  `sweep(目標, 0.05, 0.5e-3)` 一樣：每 0.05 秒 0.5 mA），都不超過「全域最大調整速率」。中途按「■ 停止」= 停在那裡、不關輸出。
- 記憶存在 `LAB/source_resume.json`，依「儀器位址（含序號）＋ 通道」記；遠端節點（經 Hub）也有同樣的指令。
- 修正：電源連線時輸出狀態還沒讀過的話，以前卡片一直顯示「輸出 OFF」；現在每次輪詢都讀。

### 📱 手機控制
- 電源面板最上面「📱 手機控制」開關：打開 → 這台電腦開網頁面板（埠 `web.port`，預設 5000），跳出**內網網址的 QR code**
  （每個內網 IP 一個；VPN、外網不做）。「QR code」按鈕可以再看一次；關掉開關 = 停止網頁。
- 網頁只列這台電腦儀器伺服器裡**已連線**的電源（不掃描 USB）；操作經過 LabControl 同一份儀器連線，不再跟量測搶 USB
  （筆記本的 `VI_ERROR_NCIC` 就是兩個程式搶同一台）。量測中被用到的電源：看得到、不能改（409）。
- 網址帶隨機碼（每次打開開關換一組），第一次開頁面後記在手機的 cookie；沒有碼 → 403。
- **手機上不能開 / 關輸出**（使用者決定：容易按錯、危險）：網頁每台電源只顯示「輸出 ON / OFF」（斜坡中顯示「降到 0 後關閉… / 升回中…」）
  與「上次關閉：+104.009 mA」；伺服器也沒有開關輸出的網址。開關請在電腦上的 ⏻ 按鈕。
- QR code 是程式自己產生的（`labcontrol/core/qr.py`，不用額外套件、打包大小不變）；用 macOS 內建的 CoreImage 解碼驗證過版本 1–10。

### VNA：手動步進中途在前面板改設定（1.0.38 第 18 節改成只在開始量測時檢查）
- 流程圖的 VNA 設定在按「開始量測」（流程圖或量測監控）時送一次。之前在 ZNA 前面板 go to local 改過（例如 501 點、平均關），
  開始時一定會被改回流程圖的設定。
- 現在開始量測時：套用前先回讀 VNA 的點數、起訖頻率、IF 頻寬、功率、平均，套用後比；不一樣 → 量測監控寫一行
  「⚠️ VNA1 的設定跟流程圖不同（點數 501 → 2001、平均 關 → 4 次），開始量測時已改成流程圖的設定」。
- 量測途中（包括手動步進的「單次量測 / 循環量測」）**不回讀**：在前面板改的設定會沿用到這次量測結束。
  不要開始時的提示：settings.yaml `measure.verify_instrument_settings: false`（設定照樣會套用）。

### 即時數據版面整理
- 電源欄預設 500 像素寬、拖過的寬度記在這台電腦（`LAB/live_prefs.json` 的 `dc_width`）；視窗變寬時多出來的給 VNA。
  以前 VNA 工具列一長串操作說明把右邊撐到 1500 像素，左邊電源欄被擠到約 360 像素、卡片被切掉、出現橫向捲軸。
- VNA 的操作說明收進「？ 操作說明」（滑鼠移上去看）；S 參數按鈕加寬（S21 看得完整）；工具列「排列」與「範圍 / marker」中間加分隔線。
- 電源卡片：標題只留名稱與台數（拖曳說明只在最下面一次）；M1–M3 改成「目前值」下面一列橫排；
  ＋ / － 欄窄一點，步進小於 1 mA 用 µA 顯示（1 µA、10 µA、100 µA、1 mA、10 mA）；最上面「最大速率」縮短、📱 手機控制靠右。
- 只改排版，功能不變。注意：VNA 區最小約 1000 像素（格式按鈕那一列），視窗小於約 1500 像素時電源欄會比 500 窄。

### 程式與測試
- 新增：`labcontrol/core/source_resume.py`、`labcontrol/core/qr.py`、`labcontrol/apps/qt/live/phone_dialog.py`。
- 修改：`core/grouping.py`（GroupRamp `then`、來源多 func/range/has_output）、`remote/backend.py`、`remote/node.py`
  （power_off / power_on / remembered / prepare_range）、`apps/qt/live/dc_panel.py`、`apps/qt/live/panel.py`、`apps/qt/live/vna_panel.py`、`apps/web/server.py`
  （PanelServer、lan_ips、隨機碼、/api/power_state 只讀）、`apps/web/templates/yoko_panel.html`、
  `drivers/rohde_schwarz/vna.py`（settings_readback / settings_mismatch）、`measure/procedure.py`、`measure/procedures.py`、
  `defaults/settings.yaml`。
- 測試（全部離線：假儀器 = 真驅動 + 模擬 SCPI，暫時的 LAB 資料夾）：`tests/test_1036_vna_verify.py`（3）、
  `tests/test_1036_power_resume.py`（5）、`tests/test_1036_phone.py`（4）；`test_live_gui` 的步進文字改成 1 µA。
- 沒做：網頁面板的版面（bootstrap 從網路載入）跟以前一樣；實驗室若沒有外網，手機上的版面會比較陽春（功能照常）。
  沒在實驗室的真儀器、真手機上試過。

## 11. 量測範本的預設步進（1.0.36）
- 「2D電流異步」：每台步進從 0.01 mA 改成 0.001 mA（平均電流每點走 0.0005 mA；150 → 152 mA 共 4001 點，估時約 10 倍）。
- 「flux」：步進從 1 mA 改成 0.1 mA（0 → 200 mA 共 2001 點，估時會變長約 10 倍）。
- 兩個範本都加上 `template_rev: 1`：啟動時 LAB/templates 裡的舊版會搬到 `舊範本_rev0/`，換成新版；
  專案裡存過的舊版範本，下次從範本選單載入時也改用新版（舊設定不沿用，與 2D 範本改版時相同）。
- 修改：`defaults/templates/03_2d_async.scheme.yaml`、`defaults/templates/06_flux.scheme.yaml`；
  測試 `tests/test_1036_templates.py`（2）、`tests/test_scheme.py`（異步 401 → 4001 點、flux 201 → 2001 點）。

## 12. 量測監控：「結束量測」移到最右邊（1.0.36）
- 手動步進時「⏹ 停止」原本緊鄰「⏪ 退回」，正下方又是「⏹ 停止循環」，很容易按錯而結束整個量測。
- 改成：第一列最右邊（分隔線之後、狀態標籤之前）的紅色「⏹ 結束量測」；按下去跟以前一樣直接結束（已量到的點照常存檔），不跳確認框。
- 手動步進的循環按鈕：開著時顯示「⏸ 暫停循環」（原本「⏹ 停止循環」），畫面上只剩一個「結束」。
- 修改：`apps/qt/workbench/monitor_panel.py`。測試：量測監控相關的測試檔都通過（`test_measure_ui_0028` 是原本就有的失敗）。

## 13. 修好 4 個原本就失敗的測試（1.0.36）
| 測試 | 原因 | 修法 |
|---|---|---|
| `test_104` | Hub 數據索引用的讀檔程式核心複本（`labhub/llvcore/`）還是 1.0.10，讀檔程式已是 1.1.0 | 執行 `tools/sync_llvcore.py` 同步：4 個檔有改（多讀檔案的註解、網路快取上限可在讀檔程式設定；Hub 沒有讀檔程式的設定，照預設 5 GB） |
| `test_105` | 單獨跑時循環 import：`index_routes` → `server` → `data_routes` 要從還沒載完的 `index_routes` 拿函式 | `labhub/data_routes.py` 改成呼叫時才拿（程式行為不變） |
| `test_139_versions` | 版本紀錄工具只認 GitHub 上的資料夾結構（`<repo>/LabControl/CHANGELOG.md`），實驗室電腦多一層版本資料夾 | `tools/version_history.py` 兩種結構都找得到（各程式的 README 在 `main/` 或最新版本資料夾）；打包 Hub 時的版本紀錄也因此不會是空的 |
| `test_measure_ui_0028` | **不是存檔壞掉**：量完存 `.nc` 在背景進行，第一次要載入存檔套件約 1 秒多，測試只等 0.5 秒就找檔案 | 測試改成等到檔案出現（最多 30 秒）。之前懷疑的 h5py 問題排除 |

- 另外發現：測試會讀預設的 Hub 位址，**真的去連實驗室的 Hub**（開著 VPN 時連得上）。`tests/conftest.py` 改成指到本機不存在的位址，測試完全離線。
- 只改測試與工具，量測程式本身的行為沒變（`data_routes.py` 只是載入方式）。

## 14. 📖 說明（1.0.36）
- 入口：「設定 ▾」選單最上面「📖 說明…」，或按 **F1**。視窗不擋主視窗，可以邊看邊操作；大小依螢幕（約 70% 寬、80% 高），可以自己拉。
- 左邊：搜尋框（搜全部章節的內文，Enter 跳下一個符合處）＋章節清單；右邊：排版過的內容（表格有框線、程式碼有底色）。
- 下方「📋 複製這一章（Markdown）」「📋 複製全部（Markdown）」：把 Markdown 原文放進剪貼簿，開頭加一段給 AI 的說明
  （Lab Control 版本、這是什麼程式、說明沒寫的不要猜），貼給自己的 AI 再問問題。
- 內容是文字檔 `labcontrol/help/*.md`（15 章，檔名排序 = 章節順序）：快速開始、主視窗與流程圖、量測範本、檔案設置、
  執行設定與條件觸發、量測監控、QC 挑選視窗、即時數據、儀器與儀器伺服器、遠端量測與 Hub、和讀檔程式搭配、外觀、
  常用的 settings.yaml、疑難排解、1.0.36 新功能。改說明只要改文字檔。暫時沒有圖片。
- 打包：`pyproject.toml` 的 package-data 與 `packaging/build_app.py` 的 add-data 都加了 `help/`。
- 程式：`labcontrol/apps/qt/help_dialog.py`（新）、`labcontrol/apps/qt/workbench/window.py`（選單、F1）。
- 測試：`tests/test_1036_help.py`（4）：15 章都在且夠長、**說明裡寫的按鈕名稱在程式裡都還存在**（改按鈕名稱會提醒改說明）、
  視窗與兩個複製按鈕、搜尋、設定選單第一項。主視窗相關測試（test_workbench、test_136_solara、test_platform_lc、test_0031、
  test_136_trigger_ui、test_measure_ui_0028）都通過。

## 15. 修正：遠端量測結束後量測電腦偶爾閃退；測試卡住；測試碰到真的讀檔程式（1.0.36）
- **閃退（真的程式問題，第 5 節寵物經驗值帶進來的）**：量測節點存完檔後，在背景執行緒用 Qt 的本機連線（QLocalSocket）
  送寵物經驗值給讀檔程式。Qt 物件不能在沒有事件迴圈的執行緒用，之後主執行緒處理它留下的事件時當機。
  - 實測（測試 `test_remote::test_gui_run_on_node` 單獨跑）：修正前 10 次閃退 5 次；只關掉節點背景執行緒那一次送出 → 8 次 0 次閃退；
    只關掉主執行緒那一次 → 8 次閃退 6 次。在背景執行緒建立後立刻刪掉 socket 沒有用。
  - 修正：有視窗的程式在主執行緒先準備好一個轉送器（`lablogviewer.use_gui_thread()`，主視窗建立時呼叫）；
    節點改呼叫 `notify_exp_any_thread()`：不在主執行緒時排到主執行緒送，不等結果，量測與存檔不受影響。沒有視窗的節點照原本。
  - 修正後同一個測試 15 次全部通過；新增 `tests/test_pet_exp.py::test_exp_from_background_thread_goes_through_main_thread`。
- **測試卡住（測試本身的問題）**：上面那個測試失敗時量測還在跑，收尾關視窗跳出「量測進行中，確定要中斷並關閉？」，
  無視窗環境沒人按 → 永遠卡住、連失敗原因都印不出來（之前卡 7 小時就是這個）。`tests/conftest.py` 收尾時先停掉所有量測、
  問句一律回答「是」。
- **測試碰到真的讀檔程式（測試本身的問題）**：測試量完會照 `~/.qel/lablogviewer/app.json` 真的啟動使用者的讀檔程式並送寵物經驗值。
  `tests/conftest.py` 改成連線名稱用測試專用的、啟動只記錄不執行。
- 程式：`labcontrol/integrations/lablogviewer.py`、`labcontrol/remote/node.py`、`labcontrol/apps/qt/workbench/window.py`。

## 16. 修正：VNA 量測設定視窗換「頻率設定」會閃退；兩個測試的假儀器 / 版面問題（1.0.36）
- **閃退（真的程式問題，原本就有）**：流程圖雙擊 VNA 量測節點 → 「頻率設定」從「起點 / 終點」換成「中心 / span」（或換回來）時，
  程式在下拉選單自己的訊號裡重建表單，把正在發訊號的下拉選單立刻刪掉 → 用到已釋放的記憶體。Mac 上每次都當，Windows 看運氣。
  - 修正：重建表單時先把舊的元件拿出來、藏起來，等這個事件結束再刪（`labcontrol/apps/qt/workbench/dialogs.py`）。
  - `tests/test_live_0030.py`：原本每次當掉 → 9 項全部通過（連跑 3 次）。
- **`test_server` 2 項失敗（測試的假儀器太舊）**：假 ZNA 不認得第 1 節加的偏移量查詢（`EDEL`、`DISP:CAT?`、trace 的 `Y:OFFS?`）。
  `labcontrol/testing/fake_scpi.py` 補上（都回 0，跟模擬 VNA 一樣）→ 8 項全部通過。

## 17. Windows 實機測試後的修正：⏻ 開啟電流的量程、預覽停止後不能重新開始（1.0.36）
在實驗室 Windows 電腦測 1.0.36 時改的（`lab all/control windows.zip` 裡的「更改說明_1.0.36_Windows修正.md」），2026-12-09 合併回來，版本號不變。
- **⏻ 開啟電流輸出，量程沒換對**：電流卡片其實是虛擬電源（「電流源1」= DC6 + DC7 `virtual.interleaved_pair`），
  以前挑量程 / 設源功能只處理實體電源，虛擬電源整個跳過；而且開啟時挑「最小夠用」的量程，從 0 開啟就停在 1 mA 檔（上限 1.2 mA），
  之後量測超過量程，輸出開著又不能換（log：「DC9.ch1 設定 0.00199 超出目前量程可輸出範圍 ±0.0012」）。
  - 修正（`labcontrol/core/source_resume.py`）：`_physical()` / `_physical_sources()` 找出虛擬電源背後每一台實體電源（可巢狀），
    量程和源功能設在實體上；`_working_range()`：⏻ 開啟時用連線時的工作量程（`instruments.yaml` `on_connect.range`，
    否則 `server.yokogawa_current_range`，預設 0.2 A），目標更大才往上；電壓預設 `keep` → 跟以前一樣最小夠用。「前往」的規則不變。
  - 實驗室 GS210 實測：⏻ 開啟後 200 mA 檔，可正常量測。已經在輸出開著時停在小量程的，要先 ⏻ 關閉再 ⏻ 開啟一次。
- **流程圖「▶ 預覽執行」停止後不能重新開始**：預覽中方案改動 → 流程圖重建（`scene.clear()`）把光暈 / 光點 / 圈數刪掉，
  `stop()` 碰到已刪除的物件 `RuntimeError` 中斷、狀態沒重設，之後每次 ▶ 都卡住。另外播完後 `singleShot(1500, stop)` 會停掉 1.5 秒內新開始的預覽。
  - 修正（`labcontrol/apps/qt/workbench/graph_view.py` `FlowPreview`）：每個圖形分開 try/except，`finally` 一定重設狀態並送出已停止；
    播完後的延遲清除改成可取消的 `end_timer`（這 1.5 秒也算預覽中，⏸ 無作用）。
- 合併後在 Mac 全套 80 個測試檔跑過：只有 `test_122` 略過（沒裝 cryptography），其他全部通過。
- 測試：`tests/test_1036_power_resume.py`（6 項，含虛擬電源 `magnet_A` 兩台都換到 200 mA）、新增 `tests/test_1036_preview_restart.py`（3 項）。

## 18. 修正：1.0.36 同樣參數量測時間約變兩倍 → VNA 設定只在開始量測時檢查（1.0.38）
- **狀況**：實驗室實測，同樣的方案 1.0.36 量測時間約是 1.0.35 的兩倍。
- **原因**：第 1 節的「VNA 設定被改過會改回」寫成**每一筆量測之前**都回讀 VNA 設定（`TraceSweep.measure()` 一開始呼叫 `ensure_setup()`），
  每筆多 7 個查詢（`SWE:POIN?`、`FREQ:STAR?`、`FREQ:STOP?`、`BAND?`、`SOUR:POW?`、`AVER?`、`AVER:COUN?`），自動掃描也一樣。
  掃描快（點數少、IF 頻寬大）時，這 7 趟 LAN 來回跟原本量一筆的時間差不多，所以總時間約變兩倍。
- **修正**（使用者決定）：只在**開始量測當下**檢查（流程圖或量測監控按「開始量測」）。
  - `labcontrol/measure/procedure.py` `apply_setup()`：套用前回讀一次，套用後比，不同就記一行提示；拿掉 `ensure_setup()`。
  - `labcontrol/measure/procedures.py`：`measure()` 不再呼叫檢查；每一筆只剩掃描與讀資料，跟 1.0.35 一樣。
  - `labcontrol/drivers/rohde_schwarz/vna.py`：`settings_mismatch()` 換成 `settings_changed_from(before)`（只比開始前後）。
  - 量測途中在前面板改的設定**不會**自動改回（以前會）。
- **port 延遲 / trace 偏移（第 9 節的偏移量記錄）**：只在開始量測時讀一次寫進資料檔（`runner.py` 的 `station.snapshot()`），
  量測途中不讀。4-port、4 條 trace 約 11 個查詢，一次不到一秒。
- 測試：`tests/test_1036_vna_verify.py` 改寫成 5 項（開始時改回並提示、相同時不提示、**每一筆不回讀設定**、途中改的不改回、可關閉）。

## 19. 修正：量測途中 VNA 點數變了，整次量測存檔失敗（1.0.38）
- **狀況**：量測監控 Lin Mag / dB / Phase 整排空白（座標停在 0–1），只有 Polar 有圖、2D 圖一片同色；量完存不了檔。
- **原因**：一筆 trace 的點數跟這次量測的頻率軸（開始時讀的）不同：
  - 存檔：`Dataset.column()` 用 `np.stack` 疊所有筆 → `all input arrays must have the same shape`；
    全部都不同時 → netCDF `conflicting sizes for dimension 'Frequency'`。失敗只寫進 log 檔，量測監控看不到。
  - 畫圖：pyqtgraph `setData` 的 x、y 長度不同會丟例外，第一條失敗後整排不更新；Polar 不用頻率軸所以有圖。
  - 什麼時候會發生：量測途中在 ZNA 前面板改點數（第 18 節後途中不再改回），或開始時讀到的頻率軸跟之後的數據不同。
- **修正**：
  - `labcontrol/measure/procedures.py` `TraceSweep._same_points()`：每一筆比對點數（只比長度，不送查詢）。不同 →
    改回流程圖的設定重量一次；還沒有任何數據時重新讀頻率軸（一致就改用新的）；都不行 → `InstrumentError`，
    那一筆不收，Runner 重試一次後自動暫停並說明，之前的數據照常存檔。
  - 量測監控（`monitor_panel.py`）：頻率軸重新讀過就跟著換；點數不同的一筆不畫。`live/canvas.py`：x、y 長度不同的那條不畫，其他條照常。
- 測試：`tests/test_1038_points_guard.py`（途中改點數 → 改回並能存檔；改不回 → 不收、前面的照常存檔；開始時頻率軸過時 → 重新讀；點數相同時不多送查詢）。

## 20. 修正：EP n 擬合的運行邏輯（1.0.38）
檢查 `labcontrol/analysis/ep/power.py`、`background.py`、`apps/qt/workbench/ep_panel.py`（目前上線的部分），用合成資料確認後修：
- **背景端點**：背景與數據同一個範圍、點數不同時，端點常差 1e-6 Hz 等級的浮點誤差 → 整條 `BG_OOB`、擬合不了。
  改成端點容許背景頻點間隔的 1%（容許範圍內用端點值）；真的沒涵蓋仍拒絕、不外推。
- **谷底找錯**：背景有近零的頻點（那點不可用、NaN）時，3 點中位數平滑把 NaN 擴散到鄰點，`argmin` 挑到 NaN →
  谷底跑到別處、n 變成上限 12（合成資料：f0 5.020815 GHz，正確是 5.0248）。改成不可用的點不參與平滑。
- **n 碰到邊界的提醒**：以前 `p[2] in (0.2, 12)` 用等號比，最佳化結果不會剛好等於邊界 → 永遠不提醒。改成容許 1e-3。
- **視窗關著仍在算**：關掉視窗只是隱藏，量測監控每一筆照樣存原始 trace（最多 5000 條）並擬合，量測中白吃 CPU 與記憶體
  （即時數據那條有檢查，量測監控那條沒有）。改成視窗開著才收。
- **頻率軸**：改從 dataset 讀（第 19 節重新讀頻率軸後也跟得上）；點數跟頻率軸不同的一筆不擬合、記在「跳過」。
- 速度：2001 點每條約 0.02–0.1 s（擬合範圍越窄越慢，因為谷底附近要多試初值），即時監控夠用。
- 測試：`tests/test_1037_ep_fit.py` 新增 3 項、`tests/test_1037_ep_window.py` 加「視窗關著不收」。
- **還沒改、待決定**：背景插值預設是「實部 / 虛部」；寬範圍、點數少、線長的背景（每點相位差大）會在去背後留下漣波
  （合成：背景 301 點、每點 0.38 rad → 1.8%），「振幅 / 相位」沒有這個問題。另外背景沒有完全涵蓋數據時整條不擬合
  （可以改成只用涵蓋到的頻點）；原始 trace 最多留 5000 條（2001 點約 240 MB）。

## 21. 條件觸發：切回自動掃描後先不觸發（冷卻）（1.0.38）
- **需求**（使用者）：a、b、c、d 連續符合條件，a 觸發手動步進，在 b 按回自動掃描 → c 又馬上觸發。要可以指定之後 x 點不觸發、過了自動恢復，可開關。
  使用者選 A + B 兩種都放；「自動結束後回到自動掃描」也套用。
- **設定**：「條件…」→「觸發後」→「進入手動步進」底下勾「切回自動掃描後先不觸發」（預設關）：
  - **接下來 x 點不觸發**（count，預設 5）；
  - **直到遇到條件不成立的點**（leave）：條件還成立就繼續跳過，第一個不成立的點之後恢復。
  - 方案 YAML：`triggers.cooldown: {enabled: true, until: count | leave, points: 5}`（關著也存，下次打開還在）。
- **什麼時候開始**：手動步進中你按回自動（`set_manual(False)`，從手動變自動的那一刻）；或「自動結束」後回到自動掃描。
- **冷卻中**：每一點照樣算條件（量測監控看得到數值），不執行動作、不響提示音；條件成立時量測訊息寫「條件成立，冷卻中不觸發」；
  數據 `notes["trigger_cooldown"] = {until, left, condition_ok}`。量測中改設定關掉冷卻 → 立刻恢復。
- **程式**：`labcontrol/measure/conditions.py`（`TriggerSpec.cooldown / cooldown_until / cooldown_points`、`cooldown_text()`）、
  `labcontrol/measure/runner.py`（`_start_cooldown()`、`_cooling()`、事件 `trigger.cooldown`）、
  `labcontrol/apps/qt/trigger_dialog.py`（設定列）、`labcontrol/apps/qt/workbench/monitor_panel.py`（觸發列「冷卻中，剩 N 點」）。
- 測試：`tests/test_1038_trigger_cooldown.py`（設定讀寫、沒開冷卻時會一再觸發、固定 x 點、直到條件不成立、自動結束後也冷卻、量測中關掉冷卻）。

## 目前狀態（2026-12-10 整理）
- **版本**：1.0.36、1.0.37 已發佈（`labcontrol-v1.0.36`、`labcontrol-v1.0.37`）。第 18–21 節是 **1.0.38**（還沒發佈，沒有建標籤）：
  `CHANGELOG.md`、`docs/releases/v1.0.38.md` 已寫好。Hub 沒有改（1.0.51）。
- **測試**：macOS 上全套測試通過（`test_122` 沒裝 cryptography 時略過）。
- **還沒在實驗室實機試過**：1.0.38 的量測速度、量測中改點數、條件觸發冷卻、EP n 擬合；以及 1.0.36 的遠端量測閃退修正、
  條件觸發提示音（Windows）、從讀檔程式拖數據、📱 手機控制、Solara 外觀、📖 說明視窗、VNA 量測設定視窗。
- **沒改、等決定**：分檔檔名預設 `nodot`（50 mA 寫成 `50000mA`），可改 `data.label_style: plain`；
  EP 背景插值預設「實部 / 虛部」（見第 20 節）。

## 測試

用暫存環境（`requirements-dev.txt` 的套件）、模擬儀器、無視窗模式執行；Hub 位址指到本機不存在的服務，
**沒有連接任何實機或實驗室伺服器**。測完暫存環境已刪除，專案裡沒有留下快取檔。

- 新增 `tests/test_qc_combinations.py`：**11 項全部通過**
  （五種命名、檔名問題、組合補齊與重複、流程圖預覽、公式三種寫法、模擬量測的多組合匯出、
  分檔接續命名 p4／p5、QC 顯示 Transform／y²／公式、QC 視窗勾選產生組合）。
- 受影響的既有測試：`test_drivers`、`test_runner`、`test_102`、`test_scheme`、`test_graph`、`test_vna_4port`、
  `test_106`、`test_107`、`test_101`、`test_131`、`test_workbench` **全部通過**。
- 原本就有的問題（**與這次修改無關**，用沒改過的 `v1.0.35-viewer-snapshot` 跑出一樣的結果）：
  - `test_measure_ui_0028::test_typed_file_name_counts_without_enter` 失敗；
  - `test_live_0030::test_measure_dialog_center_span_and_current` 在 macOS 無視窗模式下當掉（Segmentation fault）。
- 測試中發現並修正：「依勾選產生組合」用數字當 dict 關鍵字參數會出錯；組合有重複時「完成 QC」按鈕的數量算錯；
  同時打開公式與組合清單時圖被壓扁（最後改成：公式收進最上面那一行、組合清單另開視窗，圖與原版一樣大）；
  深色主題下重複組合的底色讓字看不清楚（改成紅框）。
- 最後一次執行：QC、工作台、流程圖、量測、分檔相關共 44 項全部通過。
- 寵物經驗值（第 5 節）：新增 `tests/test_pet_exp.py` **6 項全部通過**（量測時間扣暫停、完成比例、開檔帶經驗、分檔只送經驗、
  讀檔程式沒開時的啟動參數、關閉設定、遠端 20% / 80%、模擬量測中真的暫停 0.6 秒）。讀檔程式**一律用假的本機連線攔下**，測試不會真的啟動它。
  - `test_remote::test_gui_run_on_node`（兩台電腦經 Hub 遠端量測）只連**測試自己開在本機的 Hub**：通過，且確認節點送出 20%、發起端送出 80%（附下載的檔）。
  - `test_101` 配合訊號多一個參數修改。相關的 234 項中其餘失敗 6 項，在沒改過的 `v1.0.35-viewer-snapshot` 一樣失敗（Hub 位址被測試環境擋掉、版本歷史、讀檔程式核心版本比對），與這次修改無關。
- 條件觸發（第 6 節）：新增 `tests/test_136_triggers.py`（計算、量測引擎、遠端事件）與 `tests/test_136_trigger_ui.py`
  （設定視窗、執行分頁、量測監控、從主視窗實際跑一次模擬量測）**共 27 項全部通過**；`test_runner`、`test_remote`、
  `test_workbench`、`test_scheme` 等既有測試全部通過。其餘失敗的 6 個測試檔（`test_104`、`test_105`、`test_139_versions`、
  `test_server`、`test_measure_ui_0028`、`test_live_0030` 當掉）與上面列的原本問題相同，在拿掉這次修改的複本一樣失敗。
  截圖用模擬儀器 + 合成的 S21（第 37 點出現 < 1 µ 的零點）。
