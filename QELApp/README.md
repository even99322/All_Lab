# 量子工程平台（桌面版，QELApp）

在電腦上直接用 Hub 與論文庫，不用開瀏覽器、不用記網址、不用 https。網頁版 Hub 照常保留，這只是另一個用戶端。

- **兩條通道**：實驗室內網（`http://192.168.50.2:8765`，328 與 330 都連得到）優先，連不上自動走 VPN
  （`http://100.114.33.20:8765`，在實驗室外才需要，要開 Tailscale）。
  - 每 10 秒檢查一次；目前的通道連續 2 次連不上就換另一條，網頁自動換到新的通道、登入不會掉。
  - 在 VPN 上而內網又連得到時，上方出現「切換到實驗室內網」（不自動切：切換會重新載入網頁，正在寫的實驗記錄會不見）。
  - 左下角顯示目前的通道與延遲；點它可以固定只用某一條、重新偵測、改位址。
- **登入一次**：用論文庫的帳號。程式同時登入 Hub 與論文庫，左邊選單的「論文庫」不用再登入。
  勾「記住登入」→ 30 天內開程式不用再登入（Windows 用 DPAPI 加密存在這台電腦，只有同一個 Windows 帳號解得開）。
- **左側選單**：量測（量測查看、電磁鐵、量測設置）、數據與論文（數據查看、實驗記錄、論文庫、論文匯出）、
  網路與授權（網路用量、HFSS 授權）、平台（模塊下載、安裝程式、版本紀錄、發佈程式；站長另有控制台、帳號與權限）。
  外觀跟著系統的深色 / 淺色；上一頁、下一頁、重新整理在左上（Alt＋←、Alt＋→、F5）。
  內容就是 Hub 的網頁（Hub 更新，這裡就跟著更新），Hub 自己的導覽列與「安裝 App」提示在程式裡隱藏。
  頁面裡的外部連結用系統瀏覽器開；「用讀檔程式開啟」交給讀檔程式；下載會問存到哪裡。
- **量測結束通知**：系統匣常駐，量測電腦的量測完成 / 停止 / 失敗時跳系統通知（點通知打開量測查看）。
  關視窗 = 縮到系統匣；右鍵系統匣圖示「結束」才真的關掉。安裝時可以勾「開機後自動在系統匣執行」。
- **更新**：程式定期問 Hub 有沒有新版（程式代號 `qelapp`）；有新版左下角出現「更新到 x.y.z」，
  Windows 按下去自動下載、安靜安裝、重開；Mac 打開 Hub 下載頁。

## 安裝

- **Windows（建議，不會跳「不常下載」）**：按 Win＋R，貼上
  `powershell -c "irm http://192.168.50.2:8765/get/win?apps=qelapp | iex"` 按 Enter（Hub 1.0.52 起；
  拿掉 `?apps=qelapp` 會列出全部程式讓你選）。PowerShell 直接從 NAS 下載、檢查 sha256、安靜安裝，
  不經過瀏覽器，所以沒有「不常下載」也沒有 SmartScreen。裝在 `%LOCALAPPDATA%\Programs\QELApp`，不需要管理員。
- **不經過 NAS（在家、沒開 VPN）**：直接從 GitHub 發佈下載安裝，一樣不會跳警告——
  Windows（Win＋R）：`powershell -c "$env:QEL_APPS='qelapp';[Net.ServicePointManager]::SecurityProtocol='Tls12';irm https://raw.githubusercontent.com/even99322/All_Lab/main/install/win.ps1|iex"`；
  Mac（終端機）：`curl -fsSL https://raw.githubusercontent.com/even99322/All_Lab/main/install/mac.sh | QEL_APPS=qelapp bash`。
  拿掉 `QEL_APPS` 會列出全部程式（見 repo 的 `install/`）。
- 也可以直接執行 `QELApp_v<版本>_windows-setup.exe`（用瀏覽器下載會被提醒，SmartScreen 按「其他資訊 → 仍要執行」）。
- **macOS**：打開 `QELApp_v<版本>_macos-<晶片>.dmg`，把 App 拖到「應用程式」，第一次用右鍵「打開」。
  從瀏覽器下載說「已損毀」時：`xattr -dr com.apple.quarantine "/Applications/QELApp.app"`。
- 網頁黑畫面（舊電腦的顯示卡）：左下角帳號 →「設定…」→ 勾「網頁不用顯示卡加速」→ 重開程式。
- 設定與登入資料：Windows `%APPDATA%\QELApp`、macOS `~/Library/Application Support/QELApp`。

## 站長：在 Hub 登記（只做一次）

Hub「發佈程式」→「程式」→「＋ 新增程式」：

| 欄位 | 填 |
| --- | --- |
| 代號 | `qelapp` |
| 名稱 | 平台程式 |
| 程式名稱 | 量子工程平台 |
| 說明 | 桌面版的 Hub 與論文庫：兩條通道自動切換、量測結束通知 |
| 安裝說明 | Windows：執行安裝程式，不用管理員；Mac：.dmg 拖到「應用程式」 |
| 檔名前綴 | `QELApp` |
| GitHub 標籤前綴 | `qelapp-v` |

之後控制台「從 GitHub 取得新版」就會抓 `qelapp-v<版本>` 的發佈；Hub 不用更新。

## 開發

```
pip install -r requirements.txt pytest
python -m qelapp                       # 開視窗
QELAPP_HUBS=http://127.0.0.1:8765 python -m qelapp   # 只連本機的 Hub（測試）
python -m qelapp --self-test           # 打包後的自我檢查（不連網路）
python -m pytest tests                 # 用同一個 repo 的 LabControl/labhub 起一個真的 Hub＋測試用論文庫
```

| 檔案 | 內容 |
| --- | --- |
| `qelapp/channels.py` | 兩條通道的選擇與切換（不用 Qt） |
| `qelapp/hub.py` | Hub / 論文庫的 HTTP（不經系統 Proxy） |
| `qelapp/watch.py` | 量測結束偵測（比較 `/api/m` 前後兩次） |
| `qelapp/update.py` | 從 Hub 更新（`/get/watch?app=qelapp`） |
| `qelapp/secret.py` | 登入 token 加密保存 |
| `qelapp/ui/main.py` | 主視窗、側欄、提示條、系統匣 |
| `qelapp/ui/theme.py`、`icons.py` | 深色 / 淺色配色、線條圖示 |
| `qelapp/ui/web.py` | 內嵌網頁（共用 cookie、隱藏 Hub 導覽列、外部連結、下載） |

打包：Actions → **Build QELApp** → Run workflow（勾 release 建立 `qelapp-v<版本>`）。
本機：`pyinstaller packaging/qelapp.spec`，Windows 再 `iscc /DAppVersion=<版本> packaging/installer.iss`。

## 版本

### v0.2.0

- 介面重新設計：跟著系統的深色 / 淺色；拿掉網頁上方那條淺色工具列（標題不再重複），上一頁 / 下一頁 / 重新整理 /
  用瀏覽器開移到左上；選單加圖示；連線、帳號、Hub 版本、更新集中在左下角；訊息改成網頁上方的提示條。
- 內網通道改名「實驗室內網」：328 經校內路由也直接連得到 NAS，不用再走 VPN（舊設定的「330 內網」自動改名）。
- 選單多「安裝程式」（Hub 下載頁，有 Windows 的 Win＋R 一行安裝指令）。

### v0.1.0

- 第一版：兩條通道（330 內網、VPN）自動選擇與切換、登入一次（Hub＋論文庫）、內嵌 Hub 全部頁面與論文庫、
  量測結束系統通知、系統匣常駐、從 Hub 更新。
