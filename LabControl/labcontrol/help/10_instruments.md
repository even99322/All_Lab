# 儀器與儀器伺服器

## 🖧 儀器伺服器

主視窗工具列「🖧 儀器伺服器」（或 `python main.py --server` 只開伺服器），對應 Labber 的 Instrument Server。主視窗與儀器伺服器共用同一組連線（同一台儀器只開一次 VISA）。

- **儀器清單**：`instruments.yaml` 的所有儀器與狀態：已連線 / 未連線 / 量測使用中 / 測試中 / 停用 / 錯誤。
- **群組**：每台量測節點一個群組，另有「未歸屬」；每組都有全部連線 / 全部斷線。
- **新增儀器**：選驅動、名稱、位址。「掃描 VISA」會用 `*IDN?` 辨識並建議驅動；電源可以設安全上下限與斜坡。新增 / 移除 / 停用都會寫回 `instruments.yaml`（保留註解，原檔先備份到 `LAB/logs/backup/`）。
- **連線**只讀狀態，**不改變輸出**。
- **控制視窗**（雙擊儀器）：
  - 讀取全部參數、寫入變更；
  - 設定電源輸出（自動斜坡、可中止）、開關輸出、斜坡歸零後關閉；
  - 取得 VNA trace；
  - 收發紀錄與指令耗時、手動送 SCPI。
  - 量測中的儀器只能讀。
- **驅動測試**：逐項讀取 / 寫回相同值 / 量測一次 / 小幅度輸出，每一步查錯誤佇列；報告存在 `LAB/logs/`。

## Yokogawa 電源連線時的預設

| 設定（settings.yaml `server:`） | 意思 | 預設 |
|---|---|---|
| `yokogawa_function` | 連線時切成電流模式 `CURR`；`VOLT` = 電壓；`keep` = 不改 | CURR |
| `yokogawa_current_range` | 電流模式的量程（A）；`keep` = 不改 | 0.2 |
| `yokogawa_voltage_range` | 電壓模式的量程（V） | keep |

`instruments.yaml` 裡單台的 `on_connect.function` / `on_connect.range` 優先。

## SHFQC+（1.0.43）

| 設定（instruments.yaml 的 SHFQC1） | 意思 | 預設 |
|---|---|---|
| `device` | 背板上的序號（devXXXXX） | 一定要填 |
| `host` | 裝 LabOne 的那台電腦。**不是儀器自己的 IP**；LabOne 就裝在這台時不用改 | localhost |
| `interface` | `1GbE` 或 `USB` | 1GbE |
| `sg_channels` | 最多用幾個 SG 通道（實際以儀器為準） | 6 |
| `normalize` | S21 = 收到的電壓 / 送出的電壓；`false` = Sweeper 原始值（V rms） | true |

- 量測方塊的功率：程式自動選輸出範圍（5 dB 一級，−30 ~ +10 dBm），再用振幅補到你填的值；低於 −30 dBm 也可以。
- 輸入範圍要大於收到的功率（面板 Input「Over」燈亮紅 = 太小）。
- 輸入範圍與輸出功率在儀器裡是兩個獨立的設定。預設兩個一樣（−30 dBm），改功率時輸入範圍跟著改；你把輸入範圍設成不一樣之後就不再跟著動。
- **輸入範圍比輸出功率低時會先問**：套用設定、量測方塊按確定、開始量測（掃描功率時看最大值）都會檢查。選過「衰減夠，照樣用」的同一組，這次開著程式期間不再問。
- **不用先打開 LabOne**：連線時 Data Server（LabOne 的背景程式）沒在跑就自己啟動，剛啟動要等約 20 秒才找得到儀器。LabOne 要裝著，但畫面不用開。
- **LabOne 要裝 26.10**（1.0.47 起；1.0.43–1.0.46 配 25.04），儀器韌體也要同一版。不一樣時連線會說要更新哪一個。
- 同一時間只有一台電腦的 LabOne 能連這台儀器。

### 更新 LabOne 與儀器韌體

1. 關掉 Lab Control，移除舊的 LabOne，再裝新的（Zurich 建議先移除，直接蓋過去裝失敗會很難修）。
2. 打開 LabOne，在儀器的圖示上按「**Upgrade FW**」，約 2 分鐘。**中途不要拔線或關儀器電源**。
3. 回 Lab Control 按「連線」。之後不用再打開 LabOne。

## instruments.yaml 重點

| 想改的東西 | 位置 |
|---|---|
| 儀器位址、型號 | 各儀器的 `address`、`driver` |
| 電流上下限、斜坡速率、單次跳動上限 | 各儀器的 `source:`（`limits`、`ramp_rate`、`max_jump`） |
| 某個參數的上下限 / 預設值 / 名稱 / 能不能掃描 | 該儀器的 `parameters:` |
| 電磁鐵組由哪兩台電源組成 | `magnet_A` / `magnet_B` 的 `sources:` |

改完請重新開啟程式。

## 共用儀器（多台電腦都看得到的網路儀器）

- Hub 記錄每台儀器掛在哪台電腦。
- 兩台電腦都連得到的網路儀器（例如 `net:192.168.1.11` 的 VNA），要**拖到某台電腦的群組**才能連線，其他電腦會自動中斷。
- 出現「VNA1 目前歸 LAB-1 使用（共用儀器…）」：在儀器伺服器把它拖到這台的群組，或在 Lab Control Monitor 按「拉取到這台」。
- 量測電腦之間會同步儀器清單（新增 / 改名 / 隱藏）；USB 儀器歸接著的那台（`remote.instrument_sync`）。

## 命令列（進階）

```bash
python -m labcontrol check                   # 連線所有儀器（唯讀）並顯示狀態
python -m labcontrol get DC3.level
python -m labcontrol set DC3.level 0.1586    # 超過 max_jump 自動走斜坡
python -m labcontrol resources               # 掃描 VISA 資源並用 *IDN? 辨識
python -m labcontrol test DC1 --write-same   # 驅動測試（報告存到 LAB/logs）
python -m labcontrol unlock VNA1             # VNA 卡住時恢復
```

## 磁場校正（YIG 共振）

「工具 ▾ → 🧲 磁場校正（YIG 共振）…」：用 YIG 共振頻率反推電磁鐵電流對應的磁場，之後可以用「磁場」當參數（單位 `fieldcal.unit`：mT 或 Oe；γ/2π 預設 28.0 GHz/T）。
