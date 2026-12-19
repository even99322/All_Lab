# 實驗室網站（QELWebsite）

QEL 的對外網站：首頁、成員與校友、老師、研究、論文書目（含 QEL 畢業論文與壁報）、聯絡，以及登入後的實驗室工作區。
React + Vite + TypeScript 單頁網站，原本在另一個專案開發，2026-12 併進 All_Lab。

## 放在哪裡、怎麼對外

```
外網 ── Cloudflare Tunnel ──▶ qel-web（NAS 容器，labhub/webgate.py）──▶ 只轉登入給 Hub
                                  ├ 網站畫面：Hub 平台上最新一版的 qelweb（GitHub qelweb-v<版本>）
                                  ├ /site-content/*：NAS 網站資料夾 site/（content.json）
                                  ├ 照片、說明 PDF：NAS 網站資料夾 site/public/（蓋過網站裡同路徑的檔）
                                  └ /api/web/library：NAS 網站資料夾 library/（論文、壁報；檔案要登入）
```

Hub 本身不對外；外網只碰得到 qel-web 開放的這幾樣。架設步驟見 `LabControl/deploy/platform/README.md`「實驗室網站」。

## 內容不放在 repo

All_Lab 是公開的 repo，**真實人名、照片、聯絡方式、論文書目、VPN 內部網址都不能進來**。這些放在 NAS 網站資料夾的
`site/content.json`（格式：`src/content/siteContent.ts`），網站開啟時先載入（`src/main.tsx`），各頁面再從 `siteContent()` 讀。
repo 裡只有假的 `src/content/exampleContent.ts`，給測試和本機開發用。

- 改成員、老師、書目：改 NAS 上的 `site/content.json`，重新整理網頁就生效，不用重新發佈網站。
- 照片、說明 PDF：放在 NAS 的 `site/public/`，路徑跟原本的 `public/` 一樣（例如 `site/public/people/alumni/alumni-photo-01.png`）。
- 論文、壁報：放在 NAS 的 `library/論文/<學士|碩士|博士>/`、`library/壁報/`，檔名 `<年>[-<月>]_<作者>_<題目>.pdf`。

## 登入

用實驗室原本的帳號（論文庫帳號）。`src/features/auth/authConnector.ts` 的 `hubAuth` 呼叫 `/api/web/login`，
qel-web 轉給 Hub（Hub 依訪客真正的 IP 鎖定登入失敗、檢查帳號是否停用），設定 HttpOnly cookie；網站程式拿不到 token。
`src/features/auth/session.ts` 查 `/api/web/me`：

- 沒登入：工作區（/workspace）導到登入頁，登入後回原本的頁面；論文、壁報的檔案也是。
- 沒有帳號服務回應（本機預覽）：工作區照舊開放。

## 開發

```
cd QELWebsite
npm ci
npm run dev                       # 示範內容（假資料）
npx vitest run --maxWorkers 2     # 測試
npm run build:site                # 發佈用的建置（dist-review/）
```

想用真實內容在本機看：把 NAS 的 `site/content.json` 複製到 `public/site-content/content.json`（已在 .gitignore，**不要提交**）。

發佈：改 `package.json` 的版本，在下面「版本」寫更新說明，Actions → **Build QEL website** → Run workflow（勾 release）。

## 版本

### v0.2.5

- 修正首頁換頁：觸控板、Firefox 一次滾一點點的滾輪不再被吃掉（累積到夠了才換頁）；沒有下一頁可以換時照常捲動，不會卡住。
  手機與平板改用瀏覽器內建的對齊捲動，一次滑一頁，頁面一定捲得動。
- 個人設定：網站、GitHub 只由自己填的兩欄決定，不再跟實驗室名單原本的圖示重複；名單原本的其他圖示（例如遊戲）可以在「名片顯示內容」取消勾選拿掉。
- 修正新成員登入後多一張卡片：第一次儲存時，如果實驗室名單上已經有同名、還沒綁帳號的卡片，就直接綁那張。
  之前已經多出來的，「成員與白名單」會列在「可能重複的卡片」，按「併回原本的卡片」即可。要 Hub 1.0.77。

### v0.2.4

- 「成員與白名單」多了「Hub 帳號對應」：列出 Hub（論文庫）的帳號，可以一鍵依名字自動對應到成員卡片；對不上的帳號可以選一張卡片對上，
  或直接用它的名字建立新卡片。帳號欄位也可以從清單挑。對上之後，那個帳號登入就是編輯那張卡片的個人資料。要 Hub 1.0.76。

### v0.2.3

- 首頁改成像簡報一樣一頁一頁換：滾輪、方向鍵 / Page 鍵、手機上下滑，或右側的上一頁 / 下一頁與頁面圓點都可以換頁（實驗裝置的導覽每一站一頁）。
- 首頁粒子變淡一半，滑鼠擾動降為原本的五分之一，改成跟著滑鼠慢慢滑過的水波效果。
- 「02 研究方向」的子章節縮排，編號改用羅馬數字（I、II、III…）。

### v0.2.2

- 校友共用帳號改為 `ccuqel_alumnus`；校友帳號的修改先送出「待核准」，站長或工作人員在「校友卡片核准與還原」核准後才公開（可退回）。
- 成員名單的實驗室帳號可以是中文、日文（跟論文庫的帳號一樣），不再出現「帳號重複或格式錯誤」。要 Hub 1.0.75。

### v0.2.1

- 「儲存位置」改用實驗室 NAS：工作人員登入後顯示 NAS 回報的容量、每種檔案在 NAS 上的資料夾與目前大小；規劃存在 NAS，不再只存在瀏覽器。要 Hub 1.0.74。

### v0.2.0

- 個人設定、頭像、成員名單、畢業轉校友、校友卡片與還原都存到 NAS（網站資料夾的 `edits/`），不再只存在瀏覽器；要 Hub 1.0.71。
- 登入後個人設定會帶出自己卡片目前的內容；第一次登入依名字自動對到卡片，新成員第一次儲存就會建立卡片並出現在成員頁。
- 校友共用帳號 `qelgradduated`：登入後直接到校友卡片，只能改校友卡片；每次修改保留舊版，工作人員可以還原。校友卡片會顯示標註與目前去向。
- 工作人員工具（管理功能底下）只有站長與工作人員能開；停權、已轉校友的帳號不能登入網站。
- 管理功能的「功能完成度」照實際狀態更新（已完成 / 部分完成 / 尚未完成）。

### v0.1.0

- 併進 All_Lab：內容（成員、校友、照片、老師、領域論文書目、VPN 網址）改從 NAS 網站資料夾讀取，repo 裡只有假資料。
- 登入接上實驗室帳號；工作區要登入才能進。
- 論文書目加上 NAS 上的 QEL 畢業論文與壁報（書目公開，開啟檔案要登入）。
- 修正 GS200 教學的數字位數測試（10 的負次方不精確）。
