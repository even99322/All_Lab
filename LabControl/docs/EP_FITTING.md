# EP / CPAEP 即時擬合（Lab Control 1.0.37）

> **目前畫面上線的是 n 擬合**，1.0.40 起用**讀檔程式（LabLogViewer）CPA-EP §4 的同一份程式與參數**：
> `labcontrol/analysis/ep/cpaep/`（從 `LabLogViewer/app/analysis/yig_fitting/cpaep/` 原檔複製，只改 report_lang 的
> import 路徑）＋ `labcontrol/analysis/ep/cpaep_live.py`（即時用的主要窗口擬合、完整 §4）＋
> `labcontrol/apps/qt/live/ep_window.py`（即時數據 VNA「⟡ EP n 擬合」）。
> 流程：電流 0 → 在 EP 視窗「📏 量背景」（大範圍、點數多）→ 電流升上來循環量測，量一筆擬合一筆 → 每條先去背
>（頻點對不齊就插值，`power.deembed`）→ §4 的 n 擬合。
>
> **讀檔程式的 cpaep 改了要同步**：`python LabControl/tools/sync_cpaep.py`，再跑 `tests/test_1040_ep_cpaep.py`
> （`test_vendored_copy_matches_lablogviewer` 會檢查兩邊一致）。不要直接改 `analysis/ep/cpaep/` 裡的檔案。
>
> 1.0.37–1.0.39 的 |S|² = A·|f − f0|ⁿ + C 擬合（`power.fit_power`）留著給測試與離線比較，畫面不再用。
> 下面的完整零點 / pole 核心（M1）在 `labcontrol/analysis/ep/`。1.0.45 起，自由 2/2 與 1/1 擬合（FIT-01）經
> `labcontrol/analysis/zeros.py` 接上 VNA 即時圖的「零點擬合」與整批分析：用算式微分（`exact=True`），一條約 0.05 秒；
> 循環器漏訊先由 `labcontrol/analysis/leak.py` 扣掉。`analyze_frame()` 的狀態判定、完整校驗還沒接上畫面。

依《VNA 即時複數擬合與手動 YIG 高度調參 技術報告 v1.0（2026-12-09）》實作。這份文件說明程式在哪、怎麼用、
跟報告與現有 driver / schema 的差異，以及驗收結果與未完成項目。

## 程式位置

| 檔案 | 內容 | 報告章節 |
|---|---|---|
| `labcontrol/analysis/ep/frame.py` | `MeasurementFrame`：不可變、原始複數保留、`input_hash()` | 05 |
| `labcontrol/analysis/ep/gates.py` | DATA-01..05 品質閘門 | 06 |
| `labcontrol/analysis/ep/background.py` | BG-01..03、複數相除、不外推、背景近零排除 | 04、06 |
| `labcontrol/analysis/ep/fit.py` | FIT-01 自由 2/2（11 參數）、FIT-02 二重複零點（9）、二重實零點（8）、1/1 對照 | 07 |
| `labcontrol/analysis/ep/metrics.py` | Δz、zc、Dz、poles、零點–pole 距離、局部斜率、冪次、條件式誤差 | 08 |
| `labcontrol/analysis/ep/pipeline.py` | `analyze_frame()` → FitResult；狀態判定；離 EP 多遠 | 10、18 |
| `labcontrol/analysis/ep/audit.py` | 完整校驗：多窗口、背景插值方式、重複量測 | 10、16、17 |
| `labcontrol/analysis/ep/live.py` | RT-02..05：append-only frames、只分析最新、結果綁狀態、generation | 13 |
| `labcontrol/analysis/ep/tracking.py` | 跨電流追蹤、每個高度的最佳電流、高度趨勢 | 11、12 |
| `labcontrol/analysis/ep/physics.py` | 理想 r=1 模型、獨立耦合模核對、2×2 缺陷檢查 | 03、09 |
| `labcontrol/analysis/ep/io.py` | labcontrol-nc/1、Labber HDF5 讀取（只讀） | 05 |
| `labcontrol/analysis/ep/replay.py` | 離線回放 CLI | 18 |
| `labcontrol/analysis/ep/acceptance.py` | 校驗矩陣與需求追蹤報告 | 14–18 |
| `labcontrol/analysis/ep/synth.py` | 合成資料（F-01..F-08） | 15 |
| `labcontrol/analysis/ep/power.py` | **目前上線**：去背（`deembed`，插值與誤差估計）；舊的 n 次方擬合 `fit_power` 畫面不再用 | 08（power exponent） |
| `labcontrol/analysis/ep/cpaep/` | **目前上線（1.0.40）**：讀檔程式 CPA-EP §4 原檔複製（config、models、preprocess、fit_quartic、progress、report_lang） | 讀檔程式 §2、§4 |
| `labcontrol/analysis/ep/cpaep_live.py` | **目前上線（1.0.40）**：`fit_n`（§4 主要窗口，即時）、`full_analysis`（完整 §4）、參數存取 | 讀檔程式 §4 |
| `labcontrol/apps/qt/live/ep_window.py` | **目前上線**：n 次方擬合視窗（即時數據 VNA「⟡ EP n 擬合」；量背景、量一筆擬合一筆） | 12、13 |

## 用法

- 即時：即時數據 → VNA →「⟡ EP n 擬合」。說明視窗「即時數據」章有操作步驟。
- 離線：`python -m labcontrol.analysis.ep.replay 檔案 [--bg 背景] [--height H1] [--window 起 終] [--audit] --out 資料夾`
- 驗收：`python -m labcontrol.analysis.ep.acceptance [--data-1209 1209 X2 CPAEP_debg.nc] [--data-0831 Data_0831 資料夾] --out 資料夾`

## 跟報告、現有 driver / schema 的差異

沒有改任何儀器 driver，沒有新增儀器指令。差異都在讀取層（adapter）處理：

1. **電流**：labcontrol-nc/1 的掃描軸座標是顯示單位（例如 mA），`si_scale` 換回 A。量測只記一個軸（例如虛擬電源「電流源1」= 兩台交錯），
   **沒有逐點的個別電源值與交錯模式** → `I_anti_A`、`interleave_mode` 留空。
2. **高度**：.nc 沒有高度欄位。高度在 EP 視窗輸入，記在 EP 的匯出（session.json、results），不寫回量測檔。
3. **時間**：.nc 有每點 Unix 秒 `timestamp`（→ `acquired_at`），沒有 completed_at。即時視窗用收到 frame 的時間。
4. **VNA 設定快照**：在 .nc 的 `labcontrol` JSON 屬性裡，還沒解析成 `vna_settings`（功率、IF、平均）。
5. **背景版本**：Lab Control 的去背不在輸出記錄背景雜湊。已去背的資料（檔名 `_debg` 或 metadata 有 debackground）標成
   `pre:<檔名雜湊>`＋`BG_PREAPPLIED`，無法核對版本。12/09 只有已相除的檔，沒有 raw / BG。
6. **時間約定**：VNA IQ（經驗 poles 在上半平面），記成 `time_convention = vna_iq`。沒有做任何共軛；與 exp(−iωt) 物理模型比較時要整組共軛。
7. **Labber**：`Traces/<通道>[N_freq, 2, N_trace]`＋`_t0dt`。trace 對應步進點的順序假設「內圈最快」，跟 `Data/Data` 形狀對不上時
   不給電流（`TRACE_STEP_MAPPING_UNVERIFIED`）；電流單位只從 `Channels` 表讀，讀不到就不換算（`CURRENT_UNIT_UNVERIFIED`）。
   **還沒有用真的 08/31 Labber 檔核對過**。
8. **即時資料**：量測監控的 `point.shot` 帶每點設定值（SI）與 trace；頻率取自 dataset 的通道 x 軸。遠端量測透過同一個事件匯流排也能接。
9. **權重**：沒有 I/Q covariance，擬合是 unweighted（記在 solver_diagnostics）。

## 驗收（合成資料與單元檢查；labcontrol 1.0.37，Python 3.13.18，numpy 2.5.5，scipy 1.18.1）

PASS 33 ／ FAIL 0 ／ NOT_RUN 13

| 測試 | 需求 | 結果 | 預期 | 輸入雜湊 |
|---|---|---|---|---|
| D-01 | DATA-01 | PASS | INVALID，不建立複數根 | `4f63527a5c322c35` |
| D-01 | DATA-01 | PASS | INVALID，不建立複數根 | `bbaf5c273aeec081` |
| D-01 | DATA-01 | PASS | INVALID，不建立複數根 | `09507ad3a58a1370` |
| D-01 | DATA-01 | PASS | INVALID，不建立複數根 | `d12e50e5341c584b` |
| D-02 | DATA-02 | PASS | 降序頻率：同步排序（FREQ_SORTED），結果與遞增相同 | `bc609ebdad2a8dc0` |
| D-02 | DATA-02 | PASS | 重複頻點 → INVALID | `9f5ed39bb5dc1ba6` |
| D-02 | DATA-02 | PASS | GHz 數值當 Hz → 單位可疑，拒絕 | `88033cfd5fdb8f93` |
| D-02 | DATA-02,05 | PASS | labcontrol-nc：mA 座標 → A | `4b1302c8c4f587e7` |
| D-02 | DATA-02 | PASS | Labber 找不到電流單位 → 不換算、旗標 CURRENT_UNIT_UNVERIFIED | `d08361f08b839642` |
| D-03 | DATA-03,RT-02,RT-04 | PASS | 舊結果不採用；frames 全部保留；rejected 有紀錄 | `11f99c14e2a7ac0d` |
| D-04 | DATA-04 | PASS | complex128：無精度警示；計算用 complex128 | `11f99c14e2a7ac0d` |
| D-04 | DATA-04 | PASS | float32：PRECISION_FLOAT32；計算用 complex128 | `6700574e0c4ecabe` |
| D-04 | DATA-04 | PASS | float16 捨入副本：PRECISION_FLOAT16；計算用 complex128 | `97b87fddfac25540` |
| B-01 | BG-01 | PASS | 同格點：逐點相除重建原值 | `515082976914ce8f` |
| B-01 | BG-01 | PASS | 背景只涵蓋一半頻帶 → BG_OOB（不外推） | `798f59becabac55f` |
| B-02 | BG-02 | PASS | 背景零值 / 極小值的頻點排除（不補 epsilon），不產生假深零點 | `2883769edff543bc` |
| B-03 | BG-03 | PASS | 已知乘法增益 / 延遲：校正前後根的階數與狀態一致（不同參考面分開報告） | `ea10532b66f3610f` |
| B-04 | CAL-06 | PASS | 零點偏移被顯示；校準未知 → 不宣告 CPA | `d029e4e5f2bb1fdb` |
| B-05 | BG-03,DATA-04 | NOT_RUN | 08/31 三組 debg 逐點等於 raw/BG 後 float16 捨入（100%） | `` |
| F-01 | FIT-01,FIT-02,FIT-03 | PASS | REAL_ZERO_CANDIDATE；不可判成 EP | `9c44bb8847808ce5` |
| F-02 | FIT-01,FIT-02,FIT-03 | PASS | Δz 非零（> εΔ），不因深谷升級 | `bc609ebdad2a8dc0` |
| F-03 | FIT-01,FIT-02,FIT-03 | PASS | 二重複零點（不在實軸）；不能稱實頻 CPAEP | `52550410df56fad0` |
| F-04 | FIT-01,FIT-02,FIT-03 | PASS | DOUBLE_ZERO_CANDIDATE（受限模型相容；校準 / 物理未驗證 → 不升 CPAEP） | `11f99c14e2a7ac0d` |
| F-05 | FIT-01,FIT-02,FIT-03 | PASS | 非缺陷退化：有效階數降低，不可當缺陷 EP | `6e689e8258316294` |
| F-06 | FIT-01,FIT-02,FIT-03 | PASS | pole EP 候選；不能誤報 CPAEP | `3d6bf15337853c9c` |
| F-07 | FIT-01,FIT-02,FIT-03 | PASS | 近抵消：第二模態參數不可靠 | `5ebe25afacdd3010` |
| F-08 | FIT-01,FIT-02,FIT-03 | PASS | 雜訊 / IF 相關 / 量化 / 有限頻帶：報告精度與誤差 | `92b4f67e331ecb55` |
| F-08 | FIT-01,VAL-01 | PASS | 5 個 seed：√|Dz| 都 < εΔ（比較判別式） | `daa2eb37b491845d` |
| FIT-02 | FIT-02 | PASS | 自由 11、二重複零點 9、二重實零點 8 個實參數 | `` |
| R-03s | R-03（合成對照） | PASS | 最深單點很深也不通關；Δz≈0.249 MHz、Im zc≈0.107 MHz | `45c82a169043c750` |
| P-01 | PHY-01 | PASS | r=1：行列式公式 = 獨立耦合模計算；被動 |S| ≤ 1 | `` |
| P-01 | PHY-01 | PASS | 理想參數的 H_z：缺陷 EP、λ 在實軸 | `` |
| F-05 | PHY-01 | PASS | H = λI：非缺陷退化，不是 EP | `7b38b86d9a7e6237` |
| P-01 | PHY-01 | NOT_RUN | r<1 非理想反射端（Rao 補充 Part 11 的 1/r 項） | `` |
| P-02 | PHY-01,FIT-03 | PASS | 額外模態 + 二次相位：降級（MODEL_MISMATCH 或不給候選） | `383c54650eba6bf4` |
| R-03 | R-03 | NOT_RUN | 12/09：不因 -90 dB 通關；Δz≈0.249 MHz、Im zc≈0.107 MHz | `` |
| R-01 | R-01 | NOT_RUN | 08/31 左右分支在約 162.6155、162.7820 mA 的合併區 | `` |
| R-02 | R-02 | NOT_RUN | 08/31 中央暗態：標記近抵消或不可辨識 | `` |
| R-04 | R-04 | NOT_RUN | 多窗口 / 背景族重擬合：輸出敏感度 | `` |
| E-01 | E-01 | NOT_RUN | 重複性：固定高度 / 電流 / 路徑多次完整 sweep | `` |
| E-02 | E-02 | NOT_RUN | 取樣精度：縮頻帶、改格距與 IF / 平均 | `` |
| E-03 | E-03 | NOT_RUN | 模型相容：同條件比較三種模型 | `` |
| E-04 | E-04 | NOT_RUN | 目標容差聯合審核 | `` |
| E-05 | E-05 | NOT_RUN | 物理缺陷（已校準 H_z） | `` |
| E-06 | E-06 | NOT_RUN | 絕對反射（參考面、G、L） | `` |
| E-07 | E-07 | NOT_RUN | 高度可回復 | `` |

## 未完成項目

- **B-05**：08/31 三組 debg 逐點等於 raw/BG 後 float16 捨入（100%）（需要 08/31 原始檔（--data-0831））
- **P-01**：r<1 非理想反射端（Rao 補充 Part 11 的 1/r 項）（未實作：需要補充材料的確切式子，不猜）
- **R-03**：12/09：不因 -90 dB 通關；Δz≈0.249 MHz、Im zc≈0.107 MHz（需要 1209 X2 CPAEP_debg.nc（--data-1209；SHA-256 d4e0901f…））
- **R-01**：08/31 左右分支在約 162.6155、162.7820 mA 的合併區（需要 08/31 原始檔（--data-0831））
- **R-02**：08/31 中央暗態：標記近抵消或不可辨識（需要 08/31 原始檔（--data-0831））
- **R-04**：多窗口 / 背景族重擬合：輸出敏感度（需要 08/31 原始檔（--data-0831））
- **E-01**：重複性：固定高度 / 電流 / 路徑多次完整 sweep（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- **E-02**：取樣精度：縮頻帶、改格距與 IF / 平均（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- **E-03**：模型相容：同條件比較三種模型（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- **E-04**：目標容差聯合審核（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- **E-05**：物理缺陷（已校準 H_z）（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- **E-06**：絕對反射（參考面、G、L）（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- **E-07**：高度可回復（現場驗收：需要實機量測（即時視窗的「固定點重複量測 / 完整校驗」提供工具））
- M4 物理驗證層：r<1 非理想反射端（需要 Rao 補充 Part 11 的確切式子）、頻率依賴相位 F(f)=det[fI−H_z(f)]、加性洩漏去嵌、已校準 H_z 的缺陷檢查。
- 背景重複量測、I/Q covariance 權重、保留頻率相關的殘差區塊重抽樣。
- 效能目標（quick fit p95 < 1 s、UI < 200 ms）要在實驗室電腦量；這裡 3001 點約 0.1–0.9 s（雲端 Linux）。
