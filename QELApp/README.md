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
  網路與授權（網路用量、HFSS 授權）、平台（通知、模塊下載、版本紀錄、發佈程式；站長另有控制台、帳號與權限）。
  外觀跟著系統的深色 / 淺色；上一頁、下一頁、重新整理在左上（Alt＋←、Alt＋→、F5）。
  內容就是 Hub 的網頁（Hub 更新，這裡就跟著更新），Hub 自己的導覽列與「安裝 App」提示在程式裡隱藏。
  頁面裡的外部連結用系統瀏覽器開；「用讀檔程式開啟」交給讀檔程式；下載會問存到哪裡。
- **量測結束通知**：系統匣常駐，量測電腦的量測完成 / 停止 / 失敗時跳系統通知（點通知打開量測查看）。
  關視窗 = 縮到系統匣；右鍵系統匣圖示「結束」才真的關掉。安裝時可以勾「開機後自動在系統匣執行」。
- **背景監控（0.3.0 起，取代單獨的「QEL 流量監看」）**：開著桌面版（系統匣也算）就在背景
  - 網路：每 30 秒讀網卡計數、每分鐘把用量回報 Hub「網路用量」。Hub 開了「強制監控」時，沒有在回報的電腦會被停網
    （寬限 15 分鐘；站長可以「放行一天」），重新開啟桌面版就自動恢復。第一次會沿用舊流量監看的裝置代號；
    舊的流量監看還裝著、還在跑時由它回報（建議到 Windows「應用程式」解除安裝「QEL 流量監看」，桌面版自動接手）。
  - HFSS：這台有裝 Ansys 才回報 AEDT 有沒有開（每 30 秒），Hub 輪到這台時用 Ansys 內附的 lmutil 查授權伺服器——
    沒用模擬工具、直接開 AEDT 的人也會出現在「HFSS 授權」頁。
  - 用使用者身分執行：Windows 上「內網 / 外網 / VPN 分流」、改 hosts、自動換固定 IP 要系統管理員權限，桌面版不做。
  - 很省資源：兩個背景執行緒，大部分時間在睡；狀態在左下角帳號 →「設定…」最下面。
  - 按「結束程式」會先提醒（結束後監控也停）；只想關視窗按 ✕ 縮到系統匣。
- **更新**：程式定期問 Hub 有沒有新版（程式代號 `qelapp`）；有新版左下角出現「更新到 x.y.z」，
  Windows 按下去自動下載、安靜安裝、重開；Mac 打開 Hub 下載頁。

## 安裝

- **Windows（建議，不會跳「不常下載」）**：按 Win＋R，貼上
  `powershell -c "irm http://192.168.50.2:8765/get/win?apps=qelapp | iex"` 按 Enter（Hub 1.0.52 起；
  拿掉 `?apps=qelapp` 會列出全部程式讓你選）。PowerShell 直接從 NAS 下載、檢查 sha256、安靜安裝，
  不經過瀏覽器，所以沒有「不常下載」也沒有 SmartScreen。裝在 `%LOCALAPPDATA%\Programs\QELApp`，不需要管理員。
- 也可以直接執行 `QELApp_v<版本>_windows-setup.exe`（用瀏覽器下載會被提醒，SmartScreen 按「其他資訊 → 仍要執行」）。
- **macOS**：打開 `QELApp_v<版本>_macos-<晶片>.dmg`，把 App 拖到「應用程式」，第一次用右鍵「打開」。
  從瀏覽器下載說「已損毀」時：`xattr -dr com.apple.quarantine "/Applications/QELApp.app"`。
- 網頁黑畫面（舊電腦的顯示卡）：左下角帳號 →「設定…」→ 勾「網頁不用顯示卡加速」→ 重開程式。
- 設定與登入資料：Windows `%APPDATA%\QELApp`、macOS `~/Library/Application Support/QELApp`。

## 怎麼到 NAS 上（Hub 1.0.54 起是內建程式）

跟量測、讀檔一樣：GitHub 發佈 `qelapp-v<版本>` 一建立，Hub 控制台「從 GitHub 取得新版」（自動模式每 30 分鐘）就會抓到 NAS；
電腦上的桌面版收到推播後從 NAS 下載更新，新電腦從 NAS 的下載頁或 Win＋R 一行安裝。不用在「發佈程式」頁登記
（1.0.54 以前登記過的 `qelapp` 可以留著，不影響）。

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
| `qelapp/monitor.py` | 背景監控：內嵌流量監看（`NetMeter/netmeter`）、HFSS 回報與 lmstat（不用 Qt） |
| `android/` | Android 版（Java、WebView，不用 AndroidX；版本號跟 `qelapp/__init__.py`）；`android/ci/` 模擬器測試 |
| `qelapp/ui/main.py` | 主視窗、側欄、提示條、系統匣 |
| `qelapp/ui/theme.py`、`icons.py` | 深色 / 淺色配色、線條圖示 |
| `qelapp/ui/web.py` | 內嵌網頁（共用 cookie、隱藏 Hub 導覽列、外部連結、下載） |

打包：Actions → **Build QELApp** → Run workflow（勾 release 建立 `qelapp-v<版本>`，含 Windows、macOS、Android）。
Android 的簽章金鑰在 repo 的 Actions secrets（`QELAPP_ANDROID_KEYSTORE` = .jks 的 base64、`QELAPP_ANDROID_KEY_PASSWORD`）；
沒有 secrets 時只做 debug 簽章的預覽，不放進發佈（換金鑰後手機裝不上更新）。本機：`cd android && gradle assembleDebug`。
本機：`pyinstaller packaging/qelapp.spec`，Windows 再 `iscc /DAppVersion=<版本> packaging/installer.iss`。

## 版本

### v0.3.2

- **Android 版**（`QELApp_v0.3.2_android.apk`，Android 8.0 以上）：跟桌面版一樣走實驗室內網 / VPN 兩條 http 通道
  （自動選、斷線自動換），用論文庫帳號登入一次 Hub 與論文庫都登入，選單有量測查看、電磁鐵、量測設置、數據查看、
  實驗記錄、論文庫、網路用量、HFSS 授權、通知、模塊下載、版本紀錄（站長另有控制台、帳號與權限）。
  通知：App 開著時 8 秒內跳出，關掉時每 15 分鐘檢查一次（Android 的限制）。網頁裡的下載存到「下載」。
  有新版時 App 會問要不要更新（第一次要允許「量子工程平台」安裝應用程式）。
- 沒有 iPhone 版：iPhone 只能裝 App Store / TestFlight 的 App（要付費的 Apple 開發者帳號），iPhone 用網頁版。

### v0.3.1

- 左側選單「平台」多了 **通知**（跟網頁一樣）：選要收哪些（量測結束、模擬結束、監看提醒）與只收哪幾台電腦、送測試通知。
  桌面版不用瀏覽器推播：Hub 1.0.60 起把通知留給這台，桌面版每 8 秒來拿、用系統通知顯示，點通知打開對應的頁面。
  系統匣的「通知」勾選跟「通知」頁的開關同步。Hub 1.0.59 以前照舊只有量測結束通知。

### v0.3.0

- **背景監控**：桌面版取代單獨的「QEL 流量監看」，開著（含系統匣）就在背景回報網路用量；
  Hub 1.0.58 的「強制監控」用它判斷電腦有沒有在監看。沿用舊流量監看的裝置代號，舊的還在跑時交給它。
- **HFSS 授權監控**：有裝 Ansys 的電腦回報 AEDT 有沒有開，並輪流跑 lmstat，沒用模擬工具的人也看得到。
- 左側選單拿掉「安裝程式」。
- 按「結束程式」先提醒背景監控會停；設定視窗顯示監控狀態。安裝時「開機自動執行」預設勾著。

### v0.2.3

- 登入視窗連不到 Hub 時寫出每條通道的原因與位址（以前只有 ✗）。
- 偵測連線失敗馬上再試一次，逾時 2 → 3 秒；任何錯誤都記下來。
- 新增連線診斷：`QELApp.exe --diagnose --out 檔案`（每個通道的 TCP 與 /api/ping、系統 Proxy）。

### v0.2.2

- 修正程式內更新後打不開（「Failed to start embedded python interpreter」）：以前程式還沒完全關掉安裝程式就開始換檔案，
  被鎖住的檔案換不完、留下一半。現在安裝程式先等程式真的結束（必要時把從安裝資料夾執行的程式結束掉）才換檔案。
- 程式內更新改成看得到安裝進度的視窗，裝完自己重開。

### v0.2.1

- 換頁時不再是一片空白：頁面載入中上方有細的載入條，載入前的底色跟主題一樣（不閃白）。
- Windows 上從別的頁面換回來有時只畫出空白：換頁後強制重畫一次。
- 網頁的處理程序當掉（記憶體不夠、顯示卡驅動）時自動重新載入，並提示可以在設定勾「網頁不用顯示卡加速」。

### v0.2.0

- 介面重新設計：跟著系統的深色 / 淺色；拿掉網頁上方那條淺色工具列（標題不再重複），上一頁 / 下一頁 / 重新整理 /
  用瀏覽器開移到左上；選單加圖示；連線、帳號、Hub 版本、更新集中在左下角；訊息改成網頁上方的提示條。
- 內網通道改名「實驗室內網」：328 經校內路由也直接連得到 NAS，不用再走 VPN（舊設定的「330 內網」自動改名）。
- 選單多「安裝程式」（Hub 下載頁，有 Windows 的 Win＋R 一行安裝指令）。

### v0.1.0

- 第一版：兩條通道（330 內網、VPN）自動選擇與切換、登入一次（Hub＋論文庫）、內嵌 Hub 全部頁面與論文庫、
  量測結束系統通知、系統匣常駐、從 Hub 更新。
