# Lab Control Hub 更新紀錄

1.0.36 起 Hub 跟 Lab Control 分開發佈（GitHub 發佈 `hub-v<版本>`）；1.0.35 以前的紀錄在 [CHANGELOG.md](CHANGELOG.md)。
每一版的說明在 [docs/releases/hub/](docs/releases/hub/)。

## 1.0.85 — 2026-12-29

3D 列印頁的移動按鈕旁邊會說明為什麼不能移動，按了可以直接歸零；Hub 更新後，開著的頁面會自己換成新版。詳見 [docs/releases/hub/v1.0.85.md](docs/releases/hub/v1.0.85.md)。

## 1.0.84 — 2026-12-28

3D 列印頁可以打開 SD 卡的資料夾，列印、刪除裡面的檔；資料夾與檔名不再變亂碼。要代連電腦的桌面版 0.3.14。詳見 [docs/releases/hub/v1.0.84.md](docs/releases/hub/v1.0.84.md)。

## 1.0.83 — 2026-12-25

3D 列印可以遠端操作：移動、歸零、溫度、進退料、風扇、速度；攝影機畫面、溫度曲線、列印紀錄與印完通知。詳見 [docs/releases/hub/v1.0.83.md](docs/releases/hub/v1.0.83.md)。

## 1.0.82 — 2026-12-25

電腦瀏覽器改用桌面版（手機照舊）；控制台「裝置憑證」：每台量測電腦各自的 token、回報的電腦要核准；控制代理改用專用密鑰。詳見 [docs/releases/hub/v1.0.82.md](docs/releases/hub/v1.0.82.md)。

## 1.0.81 — 2026-12-21

3D 列印：目標溫度與加熱還要多久；G-code 層高、總高度，用 Z 高度判斷印到哪；SD 卡上的檔也能分析。詳見 [docs/releases/hub/v1.0.81.md](docs/releases/hub/v1.0.81.md)。

## 1.0.80 — 2026-12-21

3D 列印顯示第幾層、剩餘時間與預計完成時間。詳見 [docs/releases/hub/v1.0.80.md](docs/releases/hub/v1.0.80.md)。

## 1.0.79 — 2026-12-21

3D 列印：SD 卡清單分出檔案與資料夾；修正選好的檔案會被頁面更新清掉。詳見 [docs/releases/hub/v1.0.79.md](docs/releases/hub/v1.0.79.md)。

## 1.0.78 — 2026-12-21

3D 列印代連電腦可以填電腦名稱或 IP（之前填 IP 永遠顯示沒開桌面版）。詳見 [docs/releases/hub/v1.0.78.md](docs/releases/hub/v1.0.78.md)。

## 1.0.77 — 2026-12-19

修正新成員登入後多一張卡片；可能重複的卡片可以合併；個人設定可隱藏名單原有圖示。詳見 [docs/releases/hub/v1.0.77.md](docs/releases/hub/v1.0.77.md)。

## 1.0.76 — 2026-12-19

網站成員卡片對應 Hub 帳號：帳號清單、依名字自動對應、建立卡片。詳見 [docs/releases/hub/v1.0.76.md](docs/releases/hub/v1.0.76.md)。

## 1.0.75 — 2026-12-18

網站成員帳號可用中文、日文；校友共用帳號改 ccuqel_alumnus，修改要站長或工作人員核准才公開。詳見 [docs/releases/hub/v1.0.75.md](docs/releases/hub/v1.0.75.md)。

## 1.0.74 — 2026-12-18

網站的「儲存位置」用實驗室 NAS：NAS 容量、各類檔案的資料夾與大小、規劃存在 NAS。詳見 [docs/releases/hub/v1.0.74.md](docs/releases/hub/v1.0.74.md)。

## 1.0.73 — 2026-12-18

更新 Hub 後控制代理自動套用容器設定（qel-web 掛上 edits/、建立或改好 qel-tunnel、qel-indexer 改 json-file 紀錄），不用手動換 compose。詳見 [docs/releases/hub/v1.0.73.md](docs/releases/hub/v1.0.73.md)。

## 1.0.72 — 2026-12-18

Cloudflare Tunnel token 改在 Hub「網站」分頁填，存在 NAS 的 data/tunnel/token；換 token 後控制代理自動重新啟動 qel-tunnel。詳見 [docs/releases/hub/v1.0.72.md](docs/releases/hub/v1.0.72.md)。

## 1.0.71 — 2026-12-18

實驗室網站的個人設定、頭像、成員名單、畢業轉校友、校友卡片與還原存到 NAS 的 `edits/`；校友共用帳號；停權、已轉校友不能登入網站。詳見 [docs/releases/hub/v1.0.71.md](docs/releases/hub/v1.0.71.md)。

## 1.0.70 — 2026-12-18

新分頁「網站」：外網 / 內網檢查、可用率、訪問量與流量、網域到期日與續約提醒、Cloudflare 統計、帳號資訊（只有站長）；qel-indexer 因為 Synology 紀錄資料庫被鎖住起不來時自動再啟動、改用 json-file 紀錄。詳見 [docs/releases/hub/v1.0.70.md](docs/releases/hub/v1.0.70.md)。

## 1.0.69 — 2026-12-17

桌面版經 VPN 回報時依電腦自己的網卡判斷在本實驗室（不再跳「不在這裡回報」）；同一台多筆紀錄用最近的；滑鼠移上去看原因；停網電腦的說明改成要先放行一天。詳見 [docs/releases/hub/v1.0.69.md](docs/releases/hub/v1.0.69.md)。

## 1.0.68 — 2026-12-17

3D 列印頁（P200）：狀態、SD 卡、送檔列印、暫停停止；一次一人的使用權；由 328 的代連電腦（桌面版 0.3.8）統一連印表機，沒人用時放開。詳見 [docs/releases/hub/v1.0.68.md](docs/releases/hub/v1.0.68.md)。

## 1.0.67 — 2026-12-17

實驗室網站對外入口 qel-web（網站畫面、NAS 網站內容、實驗室帳號登入、論文壁報書目與檔案），Hub 只接受它轉來的登入；預留 Cloudflare Tunnel。詳見 [docs/releases/hub/v1.0.67.md](docs/releases/hub/v1.0.67.md)。

## 1.0.66 — 2026-12-17

停網失敗（存取控制沒開等）直接在設備表那一台顯示「⚠ 停網失敗」和原因。詳見 [docs/releases/hub/v1.0.66.md](docs/releases/hub/v1.0.66.md)。

## 1.0.65 — 2026-12-17

設備表把單獨的流量監看標成「舊版流量監看 v…」（流量監看 1.0.13 起，裝了桌面版的電腦會自己移除舊的）。詳見 [docs/releases/hub/v1.0.65.md](docs/releases/hub/v1.0.65.md)。

## 1.0.64 — 2026-12-17

停網要路由器確認才顯示「已停網」：送出後看路由器的附加裝置是不是變成封鎖；沒回報顯示「停網中…」，送 3 次還是允許顯示「路由器沒有照做」並每 30 分鐘再試。詳見 [docs/releases/hub/v1.0.64.md](docs/releases/hub/v1.0.64.md)。

## 1.0.63 — 2026-12-17

數據索引不再一直重新啟動：每個檔交給另一個解析程序（有記憶體上限、超時），被砍掉時只換解析程序；同一個檔停掉兩次才記為錯誤；Hub 更新時不再把正在解析的檔記成錯誤；以前中斷記成錯誤的檔重新解析一次。詳見 [docs/releases/hub/v1.0.63.md](docs/releases/hub/v1.0.63.md)。

## 1.0.62 — 2026-12-16

流量異常紀錄（超過門檻時記下誰在用、推播站長）；NAS 與路由器永遠不會被停網；GitHub 下載次數與每日上限；數據索引不重複安裝套件；每分鐘紀錄在長間隔後攤平；HFSS 授權頁顯示授權伺服器紀錄（誰借、誰還、誰沒借到）。詳見 [docs/releases/hub/v1.0.62.md](docs/releases/hub/v1.0.62.md)。

## 1.0.61 — 2026-12-16

認得量子工程平台的 Android 版（QELApp_v<版本>_android.apk）：GitHub 自動抓、手機下載頁、App 內更新；iPhone 打開下載頁改說明用網頁版。詳見 [docs/releases/hub/v1.0.61.md](docs/releases/hub/v1.0.61.md)。

## 1.0.60 — 2026-12-16

桌面版（QELApp 0.3.1）也收得到「通知」：桌面版在 Hub 有自己的訂閱，Hub 把通知留給它、用系統通知顯示；模塊下載頁不再顯示流量監看、介紹文字更新。詳見 [docs/releases/hub/v1.0.60.md](docs/releases/hub/v1.0.60.md)。

## 1.0.59 — 2026-12-16

控制台「從 GitHub 取得新版」的按鈕按了馬上有反應（查 GitHub 改在背景、一次比對全部檔案）；網路強制登記 / 強制監控新增白名單 IP。詳見 [docs/releases/hub/v1.0.59.md](docs/releases/hub/v1.0.59.md)。

## 1.0.58 — 2026-12-16

量測查看熱圖電流改成 y 軸；量測設置只改儀器名稱與說明；HFSS 授權標出沒有監控的電腦；帳號權限只剩啟用與開發者；網路用量新增「強制監控」（電腦沒有桌面版在背景回報就停網，站長可放行一天）；下載頁不再列流量監看。詳見 [docs/releases/hub/v1.0.58.md](docs/releases/hub/v1.0.58.md)。

## 1.0.57 — 2026-12-16

修正 GitHub 取得新版時兩個下載同時跑、搶同一個暫存檔（`.part -> … No such file`）。詳見 [docs/releases/hub/v1.0.57.md](docs/releases/hub/v1.0.57.md)。

## 1.0.56 — 2026-12-16

修正 NAS 流量分流記帳一直重開：filter 表沒有 INPUT 鏈時改用 mangle 表；找不到 iptables 時不再結束。詳見 [docs/releases/hub/v1.0.56.md](docs/releases/hub/v1.0.56.md)。

## 1.0.55 — 2026-12-16

修正 Hub 每分鐘重開一次：GitHub 自動取得時把整個安裝檔讀進記憶體被系統砍掉；中斷過的檔下次先跳過；traffic.json 存檔搶暫存檔。詳見 [docs/releases/hub/v1.0.55.md](docs/releases/hub/v1.0.55.md)。

## 1.0.54 — 2026-12-15

量子工程平台桌面版（QELApp）變成內建程式：NAS 從 GitHub 自動抓、電腦從 NAS 安裝與更新；下載頁拿掉「改從 GitHub 下載」。詳見 [docs/releases/hub/v1.0.54.md](docs/releases/hub/v1.0.54.md)。

## 1.0.53 — 2026-12-15

下載頁加「從 GitHub 安裝」的一行指令（Windows、Mac；不經過 NAS、沒連到實驗室也能裝）。詳見 [docs/releases/hub/v1.0.53.md](docs/releases/hub/v1.0.53.md)。

## 1.0.52 — 2026-12-15

Windows 一行安裝（Win＋R 貼上 PowerShell 指令，不會跳「不常下載」）；另一間實驗室經校內路由直連的網段算區網。詳見 [docs/releases/hub/v1.0.52.md](docs/releases/hub/v1.0.52.md)。

## 1.0.51 — 2026-12-09

GitHub 自動模式不再自動套用 Hub / 論文庫更新：只下載到暫存，等站長按發佈（repo 開放其他協作者時的保護）。詳見 [docs/releases/hub/v1.0.51.md](docs/releases/hub/v1.0.51.md)。

## 1.0.50 — 2026-12-09

新增「發佈程式」頁：站長指定帳號（發佈者）上傳程式；新程式在網頁登記（檔名前綴、GitHub 標籤），發佈新程式 / 新版不用更新 Hub；附公開更新規範。詳見 [docs/releases/hub/v1.0.50.md](docs/releases/hub/v1.0.50.md)。

## 1.0.49 — 2026-11-18

設備表的監看狀態跟登記一致（監看沒回報、在別間回報）；閘道不在實驗室網段時不記成實驗室的路由器。詳見 [docs/releases/hub/v1.0.49.md](docs/releases/hub/v1.0.49.md)。

## 1.0.48 — 2026-11-17

固定 IP 後可以叫裝了流量監看的 Windows 電腦立刻重新取得 IP（量測中的等量完）；設備表顯示流量監看版本。詳見 [docs/releases/hub/v1.0.48.md](docs/releases/hub/v1.0.48.md)。

## 1.0.47 — 2026-11-17

站長可以在網路用量的設備表固定其他實驗室（華碩）設備的 IP（由代讀電腦寫進路由器的 DHCP 保留）。詳見 [docs/releases/hub/v1.0.47.md](docs/releases/hub/v1.0.47.md)。

## 1.0.46 — 2026-11-17

網路用量新增「流量分析」（每小時、各設備、華碩 Traffic Analyzer 的 App）與「設備登記」（沒備註的手機 / 電腦寬限後停網，掃 QR 碼登記）。詳見 [docs/releases/hub/v1.0.46.md](docs/releases/hub/v1.0.46.md)。

## 1.0.45 — 2026-11-17

流量監看回報的回應帶最新版本，流量監看 1.0.8 起看到新版就馬上自己更新。詳見 [docs/releases/hub/v1.0.45.md](docs/releases/hub/v1.0.45.md)。

## 1.0.44 — 2026-11-17

別間實驗室網段不同（如 192.168.10.x）時依路由器位址自動認得；站長可以從「量測設置」移除離線的量測電腦。詳見 [docs/releases/hub/v1.0.44.md](docs/releases/hub/v1.0.44.md)。

## 1.0.43 — 2026-11-16

網路用量改版：上方切換內網連線／VPN 連接、各設備一張表（使用類型、改名、站長可封鎖上網）、其他頁收進分頁；可監看另一間實驗室（華碩路由器，經 VPN 代讀）；提醒沒裝流量監看的電腦。詳見 [docs/releases/hub/v1.0.43.md](docs/releases/hub/v1.0.43.md)。

## 1.0.42 — 2026-11-14

新增「論文匯出」頁（/gptexport）：依 CCU Magnonics 規範 1.1 把論文庫匯出成 GPT 用的資料夾（CSV、manifest、PDF、筆記），並可逐篇設定主要主題與受控標籤。詳見 [docs/releases/hub/v1.0.42.md](docs/releases/hub/v1.0.42.md)。

## 1.0.41 — 2026-11-13

網路用量新增「NAS 上誰在用網路」：NAS 每張網卡、每個容器、每個程式與連線對方的收送量（記帳容器讀 /proc 與連線追蹤）。詳見 [docs/releases/hub/v1.0.41.md](docs/releases/hub/v1.0.41.md)。

## 1.0.40 — 2026-11-13

網路用量：列出路由器上連著的每個裝置（有線 / 無線 / 訪客）並標出沒被監看的；即時頁新增「監看不到」＝路由器 − 已知各裝置的外網量。詳見 [docs/releases/hub/v1.0.40.md](docs/releases/hub/v1.0.40.md)。

## 1.0.39 — 2026-11-13

新增「版本紀錄」頁（/versions）：各程式每一版的內容、發佈時間、上線到這台 Hub 的時間，可搜尋。詳見 [docs/releases/hub/v1.0.39.md](docs/releases/hub/v1.0.39.md)。

## 1.0.38 — 2026-11-13

每台電腦的流量分成內網／外網／VPN（流量監看 1.0.4 回報）；回報時給 https 網域，讓流量監看在內網把它指到 NAS（沒開 VPN 也能用 https 網址）。詳見 [docs/releases/hub/v1.0.38.md](docs/releases/hub/v1.0.38.md)。

## 1.0.37 — 2026-11-13

NAS 流量分流（區網 / VPN / 外網直接；控制代理自動建立只計數的 labcontrol-netacct 容器）；每台電腦的流量分成跟 NAS 之間、其中經 VPN、其餘（多半外網）。詳見 [docs/releases/hub/v1.0.37.md](docs/releases/hub/v1.0.37.md)。

## 1.0.36 — 2026-11-13

Hub 改成自己發佈（`hub-v*`），控制台「從 GitHub 取得新版」多看 Hub 的發佈；Lab Control 的發佈不再附 Hub。詳見 [docs/releases/hub/v1.0.36.md](docs/releases/hub/v1.0.36.md)。
