# 常用的 settings.yaml 設定

`LAB/settings.yaml`（「設定 ▾ → 設定檔 → 編輯 settings.yaml」）。改完按「設定 ▾ → 設定檔 → 重新載入設定」；有些設定要重新開啟程式。數值寫成字串可以帶單位（`"0.5 mA/s"`、`"5.0198 GHz"`）；純數字一律是 SI 單位（A、Hz、s）。

## 想改什麼 → 改哪裡

| 想改的東西 | 位置 | 預設 |
|---|---|---|
| 開啟時用模擬儀器（也可在「設定 ▾ → 🧪 模擬模式」切換） | `app.simulate` | false |
| 開啟時載入的範本 | `app.default_template` | 02_2d |
| 資料根目錄 | `data.root` | `~/Desktop/數據集散地` |
| 資料夾規則 | `data.folder_pattern` | `{project}/{yyyy}/{mm}/Data_{mmdd}` |
| 分檔檔名 | `data.split_pattern` | `{stem}_{label}` |
| 檔名裡的數值寫法 | `data.label_style`：`nodot` / `plain` / `p` | nodot |
| 同名檔案 | `data.collision`：`underscore`（_2）/ `paren`（(2)）/ `overwrite` | underscore |
| 存檔格式 | `data.default_formats`：`netcdf` / `hdf5` | [netcdf] |
| 量測者、預設標籤 | `labber.user`、`labber.tags`（或 `data.user`、`data.tags`） | QEL、[VNA Sweep] |
| 量測中逐點備份 `_raw/` | `data.raw_backup` | false |
| 模擬模式也存檔（1.0.41；預設假數據不存） | `data.save_when_simulated` | false |
| 移到起點 / 停靠速率 | `run_defaults.approach_rate`、`park_rate` | 10 mA/s |
| 量完停在哪 | `run_defaults.park`：`start` / `none` / 數值 | start |
| 失敗重試、重試後的處理 | `run_defaults.retries`、`on_error`（`pause` / `stop`） | 1、pause |
| 手動步進每點最多暫存 | `run_defaults.max_shots` | 400 |
| 每點量幾次 | `run_defaults.repeat_shots` | 1 |
| 手動步進一進來就循環 | `run_defaults.manual_loop` | true |
| 卡住多久存狀態檔 | `run_defaults.stall_warn_s`（0 = 關） | 120 |
| 條件觸發預設 | `run_defaults.triggers` | 關 |
| 開始量測時提示 VNA 設定跟流程圖不同 | `measure.verify_instrument_settings` | true |
| 排錯模式（也可在「設定 ▾ → 🩺 排錯模式」切換） | `measure.troubleshoot` | false |
| 新方塊的初始值 | `editor.new_blocks` | DC 100 → 150 mA，步進 0.5 |
| 單位選單、小數位數、方塊顏色 | `editor.units`、`editor.colors` | |
| 2D 影像色表、截面 | `monitor.colormap`、`monitor.cuts` | viridis、true |
| 電源讀值間隔 | `live.poll_s` | 1 s |
| 即時圖連上就一直讀 | `live.auto_read` | true |
| 即時數據全域最大速率 | `live.max_ramp_mA_s` | 10 |
| ⏻ 關閉 / 開啟的速率 | `live.power_rate_mA_s` | 10 |
| M1–M3 回去的速率 | `live.memory_ramp_mA_s` | 0.05 |
| 手機控制網頁的埠 | `web.port` | 5000 |
| Yokogawa 連線時的模式與量程 | `server.yokogawa_function`、`yokogawa_current_range` | CURR、0.2 A |
| 開啟時自動連線的儀器（`["*"]` = 全部，也可在「設定 ▾」打勾） | `server.auto_connect` | [] |
| VISA 後端 | `server.visa_backend`（空白 = 自動） | |
| Hub 位址、token | `remote.hub_urls`、`remote.token` | |
| 以量測節點上線 | `remote.node_enabled` | false |
| 量完上傳 / 下載 | `remote.upload_results`、`download_results` | true |
| 量完用讀檔程式打開 | `lablogviewer.open_after_measure` | true |
| 寵物經驗值 | `lablogviewer.pet_exp` | true |
| 量完上傳到平台 | `platform.upload_local_runs` | true |
| 自動寫實驗記錄 | `notebook.auto` | true |
| 同一方案不能同時用的量測種類 | `rules.exclusive_measure_kinds` | [[vna, shfqc]] |
| 估時參數 | `estimate.vna.overhead`、`fixed_s` | 1.1、0.03 s |
| 量測電腦對應 | `lab_nodes`、`lab_node_self` | |
| 外觀 | `app.style`、`app.theme`、`app.solara` | classic、dark、solar |

## 注意

- 升級新版**不會覆寫**你改過的值；新版多的設定會自動帶預設值。
- YAML 縮排要用空白，不能用 Tab；改壞了程式會說哪一行有問題。
- 不確定時先複製一份備份再改。
