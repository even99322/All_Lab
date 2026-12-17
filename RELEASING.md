# 各模組發佈規則

這個 repo 放實驗室所有程式。每個模組有自己的版本號、更新說明和 GitHub 發佈標籤。Hub「控制台 → 從 GitHub 取得新版」依標籤前綴認得是哪個模組。

## 共通規則

1. **版本號**：純數字、用點分開（`1.0.12`），只在發佈時加一。改版本號由該模組負責人做，在發佈用的那個 PR 或 commit 裡改，避免兩個人同時改造成衝突。
2. **更新說明一定要寫**：每一版都要寫給使用者看的說明（改了什麼、影響什麼），位置見下表。Hub 和 GitHub Release 都從這裡取。
3. **先測再發**：發佈前跑該模組的測試（見下表），GitHub Actions 的打包也要成功。
4. **標籤 = 發佈**：`<前綴><版本>` 的 GitHub Release 一建立，Hub 就可以抓去發給所有電腦。沒有要發佈就不要建這種標籤或 Release。
5. **不放機密**：這個 repo 是公開的。密碼、token、NAS 或路由器帳密、VPN 內部主機名、授權伺服器 IP、儀器序號、真實人名和電腦名都不能進 repo（測試裡用假名）。每次 commit 前用 `git diff --cached` 檢查。
6. **Hub 與論文庫只有站長發佈**。GitHub 上的 Hub 更新，就算開了自動模式也只下載到暫存，要站長在控制台按發佈（Hub 1.0.51 起）。

## 各模組

| 模組 | 資料夾 | 版本號在 | 更新說明在 | 測試 | GitHub 標籤 | 怎麼發佈 |
| --- | --- | --- | --- | --- | --- | --- |
| Hub（NAS 平台） | `LabControl/labhub/` | `labhub/__init__.py` | `LabControl/docs/releases/hub/v<版本>.md`（`## 摘要`）＋ `HUB_CHANGELOG.md` | `hub.yml` 列的測試 | `hub-v<版本>` | Actions → **Build Hub** → Run workflow，勾 release。站長在 Hub 控制台更新 |
| Lab Control（量測） | `LabControl/` | `labcontrol/__init__.py` | `LabControl/docs/releases/v<版本>.md`（`## 摘要`）＋ `CHANGELOG.md` | `LabControl/tests/` | `labcontrol-v<版本>` | 只改程式碼：`python tools/make_release.py out --only labcontrol` 產生 `LabControl_v<版本>.zip`，上傳到 Hub。要新安裝檔：推標籤 `labcontrol-v<版本>` → **Build Lab Control** → **Publish release**（填那次的 run id 和標籤） |
| LabLogViewer（讀檔） | `LabLogViewer/` | `app/__init__.py` | `LabLogViewer/help/whats_new/<版本>.zh.md`、`.en.md` | `LabLogViewer/tests/` | `lablogviewer-v<版本>` | 推標籤 `lablogviewer-v<版本>` → **Build LabLogViewer** → **Publish release** |
| HFSS 自動化工具 | `HFSSTool/` | `config.py` 的 `APP_VERSION` | `HFSSTool/README.md` 的 `### v<版本>` | `HFSSTool` 的 pytest | `hfss-v<版本>` | Actions → **Build HFSS tool** → Run workflow，勾 release |
| QEL 流量監看 | `NetMeter/` | `netmeter/__init__.py` | `NetMeter/README.md` 的 `### v<版本>` | `NetMeter/tests/` | `netmeter-v<版本>` | Actions → **Build NetMeter** → Run workflow，勾 release |
| 量子工程平台（桌面版、Android） | `QELApp/`（Android 在 `QELApp/android/`） | `qelapp/__init__.py`（Android 同一個版本號） | `QELApp/README.md` 的 `### v<版本>` | `QELApp/tests/`（會用到 `LabControl/labhub`） | `qelapp-v<版本>` | Actions → **Build QELApp** → Run workflow，勾 release。Hub 要先在「發佈程式」登記 `qelapp`（GitHub 標籤前綴 `qelapp-v`） |
| 實驗室網站 | `QELWebsite/` | `package.json` 的 `version` | `QELWebsite/README.md` 的 `### v<版本>` | `npx vitest run`（`QELWebsite/`） | `qelweb-v<版本>` | Actions → **Build QEL website** → Run workflow，勾 release。成員、照片等內容在 NAS 網站資料夾，不在 repo |
| 其他登記的程式 | 自訂 | 自訂 | zip 的 `qel-module.json` 或 Release 說明 | 自訂 | 登記的 GitHub 標籤前綴（例如 `specfit-v`） | Hub「發佈程式」頁上傳，或建 Release。規則見 `LabControl/labhub/static/publishing.md` |

檔名規則一律是 `<程式名>_v<版本>_<windows|macos|android>[-晶片]….exe/.dmg/.apk`，各打包流程已經照這個格式產生。

## 發佈步驟（每個模組都一樣）

1. 從最新的 `main` 開分支，改完、測試過，開 PR。
2. 發佈用的 PR 裡：版本號加一，寫好更新說明。
3. 合併到 `main` 之後，照上表「怎麼發佈」執行對應的 Actions。
4. 到 GitHub Releases 確認檔案和說明都對；再到 Hub 控制台「從 GitHub 取得新版」（或等自動模式）。
5. 在 `PROGRESS.md` 更新「目前版本」。

## 出問題時

- **打包失敗**：看 Actions 的 log 修好後重跑，版本號不用改。
- **已經發出去但有問題**：不要刪掉後用同一個版本號重發，改發下一個版本號。急的話，站長可以在 Hub「發佈程式 → 程式」把那一版下架。
