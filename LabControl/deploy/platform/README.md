# 量子工程平台：NAS 安裝（一個專案、四個容器）

| 容器 | 是什麼 | 網址 |
|---|---|---|
| `paperlib` | 論文庫 | `http://192.168.50.2:8080` |
| `labcontrol-hub` | Hub：平台入口、量測中繼 | `http://192.168.50.2:8765` |
| `labcontrol-hub-agent` | 控制代理：更新 Hub 與論文庫 | `:8766`（救援用，密鑰在 `LabControlHub/data/agent_key`） |
| `qel-indexer` | 數據索引（1.0.4）：先算好數據集散地每個檔的資訊與預覽 | —（Hub `/api/index/status` 看進度） |

手機看即時量測：`http://192.168.50.2:8765/m`（VPN `http://100.114.33.20:8765/m`），論文庫帳號登入。

三個容器在同一個專案 `qelplatform`、同一個網路。資料留在原本的資料夾：

```
docker/
  QELPlatform/docker-compose.yml   ← 這個專案（只有這個檔）
  paperlib/                        ← 論文庫程式＋data/（原本的資料夾）
  LabControlHub/                   ← Hub 程式 labhub/＋data/＋backups/（原本的資料夾）
```

## 從原本兩個專案改成一個（只做一次）

1. **備份**：把 `docker\paperlib\data\library.db` 複製一份到別的地方。
2. **放 Hub 新程式**：解壓 `LabControlHub_v*.zip`，把裡面的 `labhub` 資料夾覆蓋到 `docker\LabControlHub\labhub`（`data` 不動）。
3. **停掉舊的兩個專案**：Container Manager → 專案：
   - `paperlib` →「停止」→「動作 ▾」→「清除」；
   - `LabControlHub` →「停止」→「動作 ▾」→「清除」。

   「清除」只刪除專案與容器，**資料夾和資料都還在**。到「容器」頁確認沒有 `paperlib`、`labcontrol-hub`、`labcontrol-hub-agent`。
4. **建新專案**：
   - 在 File Station 建立 `docker/QELPlatform`，把這個 `docker-compose.yml` 放進去；
   - 原本論文庫 compose 的 `environment` 有其他設定（例如 AI 金鑰、Cloudflare）時，抄到新檔的 `paperlib:` 段；
   - Container Manager → 專案 →「新增」：名稱 `qelplatform`、路徑 `docker/QELPlatform`、來源「使用現有的 docker-compose.yml」→ 完成。
     第一次會建置論文庫的映像，約 5–10 分鐘。
5. **確認**：
   - `http://192.168.50.2:8080` 論文庫正常、論文都在；
   - `http://192.168.50.2:8765` 用論文庫帳號登入，看到「量子工程平台」；
   - 「容器」頁三個都在執行。

## 加上數據索引（1.0.4，只做一次）

1. 先更新 Hub 到 1.0.4（發佈中心丟 `LabControlHub_v1.0.4.zip`）。
2. 在數據集散地裡建資料夾 `.qel`（Windows：`\\192.168.50.2\ccuqel\數據集散地` → 新增資料夾 → `.qel`）。索引程式把存取鑰匙放在這裡，
   讀得到數據集散地的電腦就能向 Hub 拿索引。
3. 用這個資料夾的 `docker-compose.yml` 換掉 `docker/QELPlatform/docker-compose.yml`（之前改過的環境變數抄過去）；
   數據集散地不在 `/volume1/ccuqel/數據集散地` 時改 `indexer:` 的兩行路徑。
4. Container Manager → 專案 `qelplatform` →「建置」。`qel-indexer` 第一次啟動會安裝 numpy、h5py（約 1–2 分鐘，NAS 要能上網），
   接著開始索引：新的檔先做；幾千個檔第一次要一段時間，之後每 5 分鐘只做新增 / 改過的。
5. 看進度：登入 Hub 後開 `http://192.168.50.2:8765/api/index/status`（`todo`、`done`、`state`）。

## 加上內網 https（1.0.15，只做一次）

目標：實驗室裡不開 VPN 也能用 https，而且跟 VPN 是**同一個網址**：

| | 網址 |
|---|---|
| 平台（Hub） | `https://<NAS>.<tailnet>.ts.net:8443` |
| 論文庫 | `https://<NAS>.<tailnet>.ts.net:8444` |

`<NAS>.<tailnet>.ts.net` 是 Tailscale 給 NAS 的名稱（Tailscale 管理頁 Machines 看得到；Hub 控制台「內網 https」也會顯示）。
Hub 會自己向 NAS 上的 Tailscale 取憑證、到期前自動換新，控制台顯示還剩幾天。

1. **更新 Hub 到 1.0.15**（控制台「從 GitHub 取得新版」或丟 `LabControlHub_v1.0.15.zip`）。
2. **docker-compose**：把這個資料夾 `docker-compose.yml` 裡 `labhub:` 新增的三行抄到 `docker/QELPlatform/docker-compose.yml`：
   ```yaml
       ports:
         - "8765:8765"
         - "192.168.50.2:8443:8443"
         - "192.168.50.2:8444:8444"
       volumes:
         - /var/packages/Tailscale/var:/tailscale:ro     # Tailscale 套件的 socket（DSM 7）
   ```
   Container Manager → 專案 `qelplatform` →「停止」→「YAML 設定」貼上 → 儲存 →「建置」（或「啟動」）。
   打開控制台「內網 https」：應該是「剩 xx 天」、Hub :8443 ✔、論文庫 :8444 ✔。
   - 來源顯示「還沒設定」→ socket 不在 `/var/packages/Tailscale/var/tailscaled.sock`：用 SSH `ls /var/packages/Tailscale/var/` 確認位置。
   - NAS 防火牆有開的話：允許內網 TCP 8443、8444（以及下面 DNS 的 53）。
3. **VPN 那邊也開 8444**（論文庫在 VPN 上也用同一個網址；原本的 443 留著，舊書籤照用）。SSH 到 NAS：
   ```sh
   sudo tailscale serve --bg --https=8444 http://127.0.0.1:8080
   sudo tailscale serve status          # 應該有 :443、:8443、:8444
   ```
   （找不到 `tailscale` 指令時用 `/var/packages/Tailscale/target/bin/tailscale`。）
4. **實驗室 DNS：把 ts.net 網址指到 192.168.50.2**（只有這個名稱，其他網址照常）。用 NAS 的 DNS Server 套件：
   1. 套件中心安裝「DNS Server」。
   2. DNS Server →「區域」→「新增」→「主要區域」：網域類型「正向區域」、網域名稱 `<NAS>.<tailnet>.ts.net`、主要 DNS 伺服器 `192.168.50.2` → 確定。
   3. 選這個區域 →「編輯」→「資源記錄」→「新增」→「A 類型」：名稱**留空**（就是網域本身）、IP `192.168.50.2`、TTL 預設 → 確定。
   4. 「解析服務」：勾「啟用解析服務」與「啟用轉發器」，轉發器填**原本上游的 DNS**——學校 / 公司網路一定要填學校的 DNS
      （路由器 ADVANCED Home 的 Internet Port「Domain Name Server」看得到；校內才查得到的網址、校方擋掉外部 DNS 時都靠它），
      家用網路才用 `8.8.8.8`、`1.1.1.1` → 套用。改路由器之前，先把一台電腦的 DNS 手動設成 192.168.50.2，校內網站、一般網站、ts.net 都試過再改。
      **不要填路由器 192.168.50.1**：下一步路由器會把查詢轉給 NAS，兩邊互轉會變成迴圈。
   5. 路由器：讓大家的查詢經過 NAS。
      - **NETGEAR（例如 Nighthawk RAX200）**：DHCP 一律把路由器 192.168.50.1 當 DNS 發給裝置、不能改，所以改的是路由器自己往外查的 DNS：
        ADVANCED → Setup → **Internet Setup** →「Domain Name Server (DNS) Address」選「Use These DNS Servers」→
        Primary DNS `192.168.50.2`、Secondary DNS **留空** → Apply（網路會斷幾秒）。LAN Setup 那頁不用動。
      - ASUS 等可以設定 DHCP 發的 DNS 的路由器：區域網路 → DHCP 伺服器 →「DNS 伺服器 1」`192.168.50.2`、「DNS 伺服器 2」留空、
        「通告路由器 IP 為 DNS」選「否」。
      Secondary / DNS 2 不要填別的：別的 DNS 查不到 ts.net 名稱，裝置有時候會打不開。
      注意：之後 NAS 關機時整個實驗室查不到網址（恢復方法：把 DNS 改回自動取得）。
   6. NETGEAR 那種做法裝置的 DNS 本來就是路由器，不用重新連線，最多等幾分鐘快取過期；ASUS 那種要重新連一次 Wi-Fi / 網路線。

   路由器本身能加自訂 DNS 記錄（例如 Asuswrt-Merlin 的 dnsmasq：`address=/<NAS>.<tailnet>.ts.net/192.168.50.2`）時，也可以只在路由器加、不用 DNS Server 套件。
5. **確認**：在沒開 VPN 的電腦上
   - `nslookup <NAS>.<tailnet>.ts.net` → `192.168.50.2`；
   - 開 `https://<NAS>.<tailnet>.ts.net:8443`，網址列是鎖頭、不會跳警告；
   - 控制台「內網 https」兩個網址後面是「這台裝置：✔ 打得開」。之後大家改用這個網址（App 也用這個網址重裝一次）。

打不開時：iPhone「設定 → Wi-Fi → 這個網路 →（i）→ 限制 IP 位址追蹤」與 iCloud 私密轉送、Android「私人 DNS」、瀏覽器「安全 DNS」會繞過實驗室 DNS，
在實驗室 Wi-Fi 關掉；或在那台裝置開 Tailscale（走 VPN 一樣是這個網址）。

**憑證監測**：Tailscale 憑證 90 天，剩 30 天左右它會自己續約；Hub 每 12 小時取一次，換新會自動套用。
剩 20 天以內控制台、系統狀態與站長首頁會警告——通常是 NAS 上的 Tailscale 停了或登出，到套件中心確認 Tailscale 在執行、已登入，
再按控制台「立即檢查／取新憑證」。

## 加上實驗室網站（1.0.67，只做一次）

外網（不用 VPN）看得到的實驗室網站。對外只開 `qel-web` 這個容器：網站畫面、NAS 網站資料夾的內容、登入，
還有論文與壁報的書目和檔案；Hub 的控制台、儀器、網路停網這些從外網完全碰不到。

1. **Hub 先更新到 1.0.67**（控制台照常更新），它會建立 `data/web/`、`data/modules/qelweb/` 兩個資料夾。
2. **建網站資料夾**：File Station → `ccuqel` → 新增資料夾「實驗室網站」，把站長給的 `實驗室網站` 內容整個放進去：
   ```
   實驗室網站/
     site/content.json          成員、校友、老師、領域論文書目（改完重新整理網頁就生效）
     site/public/people/…       照片；site/public/software-guides/… 說明 PDF
     library/論文/學士|碩士|博士/  畢業論文：年[-月]_作者_題目.pdf
     library/壁報/              壁報（PDF 或圖片），檔名同上
     library/library.json       要改題目、作者、學位，或先不要列出（hidden）的檔
   ```
   資料夾不在 `/volume1/ccuqel/實驗室網站` 時，改 `docker-compose.yml` 裡 `web:` 的那一行路徑。
3. **用新的 `docker-compose.yml`**（多了 `web:`）覆蓋 `docker/QELPlatform/docker-compose.yml` → Container Manager → 專案
   `qelplatform` →「建置」。
4. **放上網站**：控制台「從 GitHub 取得新版」會抓 `qelweb-v<版本>`（實驗室網站）；開著自動模式就會自己發佈。
5. **內網測試**：開 `http://192.168.50.2:8780`。成員、老師、論文頁要看得到；`/workspace` 會要求用實驗室帳號（論文庫帳號）登入。
6. **對外（有網域之後）**：
   1. 網域的 DNS 交給 Cloudflare（免費方案）。
   2. Cloudflare → Zero Trust → Networks → Tunnels →「Create a tunnel」→ Cloudflared → 取名 → 選 Docker，複製 token。
   3. Public Hostname：網址填你要的（例如 `www.<網域>`），Service 填 `HTTP` ＋ `qel-web:8780`。**只指到 qel-web，不要指到 Hub（8765）或論文庫（8080）。**
   4. 1.0.72 起：Hub「網站」分頁 → 設定 → Cloudflare Tunnel token 貼上（存在 NAS 的 `data/tunnel/token`），控制代理會自動重新啟動 `qel-tunnel`。`docker-compose.yml` 裡不用寫 token。
   5. 不用在路由器或學校網路開任何埠：Tunnel 是 NAS 主動連到 Cloudflare。

網站畫面（`/assets/…`）會被 Cloudflare 快取，訪客多也不太吃實驗室每天 100 GB 的流量；論文、壁報的檔案要登入、不快取。

### 網站狀態分頁（1.0.70）

平台左側「平台 → 網站」（`/website`）：外網 / 內網每 5 分鐘檢查、可用率、每天的訪問量與流量、網域到期日與續約提醒。
站長在頁面最下面「設定」填對外網址、網域、到期日與帳號資訊（只存在 NAS 的 `data/website/`，只有站長看得到）。
要看 Cloudflare 那邊的統計，再建一個唯讀的 API token（Zone:Read、Analytics:Read、Account → Cloudflare Tunnel:Read）貼進設定。

### 網站的個人設定、成員名單、校友卡片（1.0.71）

存在網站資料夾的 `edits/`（compose 的 `web:` 多掛了這個資料夾，**只有它可以寫**）：

```
實驗室網站/edits/
  roster.json          成員名單（卡片 ↔ 實驗室帳號、成員 / 工作人員、在學 / 停權 / 校友）
  profiles/<卡片>.json  成員自己填的個人設定
  alumni/<卡片>.json    校友卡片與最多 10 個舊版
  media/                頭像、校友照片
  audit.jsonl           誰在什麼時候改了什麼
```

1. Hub 更新到 1.0.73 以上：控制代理會自動建立 `edits/` 並掛到 qel-web（不用換 compose、不用「建置」）。
2. 控制台抓 `qelweb` 0.2.0 以上。
3. 帳號就是論文庫的帳號：成員第一次登入網站時，顯示名稱跟 `site/content.json` 裡的卡片同名就自動對上；
   對不到的，站長到網站「管理功能 → 成員與白名單」填帳號。新成員第一次儲存個人設定會自動建立卡片。
4. **校友共用帳號**：站長在論文庫的帳號管理建立帳號 `ccuqel_alumnus`、自己設密碼（網站不提供忘記密碼）。
   登入網站後只能改校友卡片；**修改先送出待核准**，站長或工作人員到「管理功能 → 校友卡片核准與還原」核准後才公開，
   退回就丟掉。每次公開保留舊版，可以還原。要換帳號名稱改 compose 的 `WEBGATE_ALUMNI_ACCOUNT`。
5. 「畢業轉校友」、「停權」的帳號不能再登入網站（論文庫、平台照各自的帳號管理）。
6. 備份：`edits/` 跟著 `ccuqel` 共用資料夾一起備份即可。

## 之後的更新

全部在平台「控制台」（站長）：「從 GitHub 取得新版」，或把 zip 拖進去 →「全部發佈」。

- 論文庫：完整包或部分更新包（例如 `paperlib_1.7.0_…_update.zip`）都可以。
  - 控制代理先換好程式、建好新映像（舊版照常服務），再停止 → 備份資料庫 → 啟動新版 → 確認版本；
  - 失敗時程式和資料庫都會換回。
- Hub、各模塊：同上，丟 zip 即可。

只有改 `docker-compose.yml`（例如新增環境變數）時，才需要到 Container Manager 按「建置」。
1.0.73 起，實驗室網站相關的容器設定（qel-web 的 `edits/`、qel-tunnel、qel-indexer 的紀錄方式）控制代理會自己套用，
更新 Hub 就好；要自己按「建置」時，請用 GitHub 上最新的 compose，免得蓋回舊設定。

## 疑難排解

| 狀況 | 處理 |
|---|---|
| 建置失敗 `Bind mount failed … does not exist` | compose 裡的路徑不存在：確認 docker 共用資料夾在 `/volume1`（File Station → 內容），或改成實際路徑 |
| `container name "/paperlib" is already in use` | 舊專案沒清除乾淨：到「容器」頁刪除舊的 `paperlib` 容器（資料在資料夾裡，不會刪掉） |
| 實驗室網站顯示「還沒有發佈」 | Hub 平台上還沒有 `qelweb`：控制台「從 GitHub 取得新版」；剛發佈最多等 30 秒 |
| 網站的成員、照片是「示範」假資料 | NAS 網站資料夾的 `site/content.json` 沒放、放錯位置，或 JSON 格式壞掉（`web:` 的資料夾路徑要對） |
| `qel-indexer` 紅色：`failed to initialize logging driver: database is locked` | Synology 的容器紀錄資料庫被鎖住。1.0.70 起控制代理會自動再啟動；用新的 `docker-compose.yml`（qel-indexer 改用 json-file 紀錄）重新「建置」就不會再發生 |
| 網站個人設定存不了：「NAS 還沒掛上網站資料夾的 edits/」 | 用 1.0.71 的 `docker-compose.yml`（`web:` 多一行 `…/實驗室網站/edits:/edits`）重新「建置」 |
| 網站登入後個人設定是空的、沒有對到自己的卡片 | 論文庫帳號的顯示名稱跟卡片名字不一樣：到「管理功能 → 成員與白名單」幫他填帳號 |
| 網站登入一直說「登入服務尚未接上」 | `qel-web` 連不到 Hub：兩個容器要在同一個專案；Hub 要 1.0.67 以上 |
| `qel-indexer` 一直重新啟動、紀錄有 `Bind mount failed …/.qel` | 數據集散地裡還沒有 `.qel` 資料夾，或數據集散地路徑不同 |
| `qel-indexer` 一直重新啟動、紀錄一直出現「上次解析 … 時中斷」 | NAS 記憶體不夠，解析大的 HDF5 時被系統砍掉。Hub 1.0.63 起只換解析程序、容器不重開；仍然常出現時到「資源監控 → 記憶體」看誰用掉記憶體，或把 `LABHUB_INDEX_WORKER_MB` 調小 |
| `/api/index/status` 回「NAS 上還沒有數據索引」 | `qel-indexer` 沒在執行或還在安裝套件：看容器紀錄 |
| Hub 登入顯示「連不到論文庫」 | `paperlib` 容器沒在執行，或不在同一個專案 |
