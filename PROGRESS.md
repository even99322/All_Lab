# 開發進度

大家共用的進度表。開工前先讀；收工時更新自己那一行（格式：`- [模組] 內容 — @帳號 — 分支或 PR`）。
較大的工作請開 GitHub Issue，這裡只放一行和 Issue 連結。

## 目前版本（2026-12-17）

| 模組 | 版本 |
| --- | --- |
| Hub | 1.0.66 |
| Lab Control | 1.0.42 |
| LabLogViewer | 1.1.2 |
| HFSS 自動化工具 | 3.9.5 |
| QEL 流量監看 | 1.0.13（最後一版：裝了桌面版的電腦自己移除） |
| 量子工程平台（桌面版、Android） | 0.3.6 |

## 進行中

- （目前沒有）

## 最近完成

- [Hub 1.0.66 / 桌面版 0.3.6] 舊的流量監看沒在回報時桌面版接手；停網失敗直接顯示在設備表 — @even99322
- [流量監看 1.0.13 / Hub 1.0.65] 裝了桌面版的電腦，舊的流量監看自己移除；設備表標出舊版 — @even99322
- [Hub 1.0.64] 停網要路由器確認才顯示「已停網」；路由器沒照做會重試並提示 — @even99322
- [Hub 1.0.63] 數據索引不再一直重新啟動（解析程序分開、記憶體上限、停掉兩次才記錯誤） — @even99322
- [Hub 1.0.62 / QELApp 0.3.5] 流量異常紀錄、NAS 不會被停網、GitHub 下載上限、帳號快速切換、授權伺服器紀錄 — @even99322
- [QELApp 0.3.4] Android 版分組側邊選單；修正啟動時偶爾當掉（畫面重建時背景工作回到已關掉的畫面） — @even99322
- [QELApp 0.3.2 / Hub 1.0.61] Android 版 APK（WebView、兩條通道、通知、App 內更新）；iPhone 用網頁版 — @even99322
- [Hub 1.0.60 / QELApp 0.3.1] 桌面版選單加「通知」，Hub 通知改由桌面版拿取、系統通知顯示 — @even99322
- [Hub] 1.0.59：控制台 GitHub 取得新版按鈕反應慢（背景查詢、一次比對）；網路限制白名單 IP — @even99322
- [QELApp] 0.3.0：內建背景監控（網路用量、HFSS 授權），取代單獨的流量監看；拿掉「安裝程式」分頁 — @even99322
- [Lab Control] 1.0.42：儀器「說明」顯示在流程圖方塊、Hub 量測設置頁可改；修正儀器伺服器右鍵選單 — @even99322
- [Hub] 1.0.58：熱圖電流在 y 軸、量測設置只改名稱與說明、HFSS 授權標出沒監控的電腦、帳號只剩啟用與開發者、網路強制監控（放行一天 / 免監控） — @even99322
- [Hub] 1.0.57：GitHub 取得新版時兩個下載同時跑、搶同一個 .part（No such file）— @even99322
- [Hub] 1.0.56：NAS 流量分流記帳一直重開（Synology filter 表沒有 INPUT 鏈 → 改用 mangle）；找不到 iptables 不再結束 — @even99322
- [QELApp] 0.2.3：連不到 Hub 時顯示原因、偵測重試、`--diagnose` 連線診斷 — @even99322
- [Hub] 1.0.55：修正 Hub 每分鐘重開（GitHub 自動取得把整個 .dmg 讀進記憶體被砍）、中斷過的檔先跳過、traffic.json 暫存檔競爭 — @even99322
- [QELApp] 0.2.2：程式內更新後打不開（Failed to start embedded python interpreter）：安裝程式等程式真的結束才換檔案 — @even99322
- [QELApp] 0.2.1：換頁空白（載入條、主題底色、換回時強制重畫、網頁處理程序當掉自動重載）— @even99322
- [Hub] 1.0.54：QELApp 變內建程式（NAS 從 GitHub `qelapp-v` 自動抓、電腦從 NAS 裝與更新）；下載頁拿掉「改從 GitHub 下載」— @even99322
- [安裝] `install/win.ps1`、`install/mac.sh`：直接從 GitHub 發佈安裝的一行指令（不經過 NAS）；Hub 1.0.53 下載頁顯示這兩行 — @even99322
- [QELApp] 0.2.0：介面重新設計（跟系統深色 / 淺色、拿掉淺色工具列、選單圖示、連線與帳號移到左下）、內網通道改名「實驗室內網」（328 也直接連）、選單加「安裝程式」— @even99322
- [Hub] 1.0.52：Windows 一行安裝（Win＋R 貼 PowerShell 指令，不經過瀏覽器、不會跳「不常下載」）、`?apps=` 指定程式、其他實驗室經校內路由直連的網段算區網 — @even99322
- [QELApp] 0.1.0：新模組「量子工程平台」桌面版——330 內網 / VPN 兩條通道自動選擇與切換、登入一次（Hub＋論文庫）、內嵌 Hub 頁面與論文庫、量測結束系統通知、從 Hub 更新；Hub 不用改（站長在「發佈程式」登記 `qelapp`）— @even99322
- [Lab Control] 1.0.40：即時數據 EP n 擬合改用讀檔程式 CPA-EP §4 的 n 擬合與參數（即時主要窗口、「🔬 完整 §4」、參數對話框；`tools/sync_cpaep.py` 同步）— @even99322
- [Lab Control] 1.0.39：EP n 擬合移到即時數據（量背景、量一筆擬合一筆、n 對電流、寬背景插值誤差檢查）— @even99322
- [Lab Control] 1.0.38：量測變慢（VNA 設定只在開始時檢查）、量測中 VNA 點數變了存不了檔、EP n 擬合修正；條件觸發冷卻 — @edison413220047-byte — #5
- [Lab Control] 1.0.37：EP n 次方擬合（去背＋|S|² ∝ |f − f0|ⁿ，量測監控「⟡ EP n 擬合」）；完整零點 / pole 核心在 analysis/ep 尚未接上畫面，見 `LabControl/docs/EP_FITTING.md` — @even99322
- [Lab Control] 1.0.36：條件觸發、QC 多組合匯出、電源記住與升回、手機控制、Solara 外觀、說明；Windows 實機修正（量程、預覽重開）— @even99322
- [LabLogViewer] 1.1.0：新分析與 EP 報告、動畫、Solara 外觀、教學；Windows 工作列圖示修正 — @even99322
- [Hub] 原始碼含 Lab Control 1.0.36 帶來的 data_routes 載入修正、llvcore 同步到 LabLogViewer 1.1.0（尚未發佈新版 Hub）— @even99322
- [Hub] 1.0.51：GitHub 自動模式不自動套用 Hub 更新（repo 有協作者時的保護）— @even99322
- [Hub] 1.0.50：「發佈程式」頁，可以指定帳號發佈程式、登記新程式，附公開更新規範 — @even99322
- [流量監看] 1.0.12：修正其他網卡優先時整台電腦的流量沒有計算 — @even99322
- [LabLogViewer] 1.0.11：同時量 S11 與 S31 時讀檔報錯 — @even99322
