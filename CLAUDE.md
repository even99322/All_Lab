# All_Lab：給每位開發者（和他們的 Claude）的共同說明

這個 repo 是實驗室程式的共同儲存處，多位開發者各用自己的 Claude 帳號一起開發。Claude 的記憶和 Project 不會在不同帳號之間共享，所以**所有需要大家知道的事都寫在 repo 裡**：這個檔、`RELEASING.md`、`PROGRESS.md`、GitHub Issues。

## 開工 / 收工

- **開工**：先 `git pull`，讀 `PROGRESS.md` 看誰在做什麼。要做的事如果有 Issue，就掛自己的名字。
- **開分支**：`<GitHub 帳號>/<主題>`，例如 `alice/llv-s31-fit`。不要直接推 `main`。
- **commit**：寫清楚改了什麼、為什麼。一個 commit 只做一件事。
- **收工**：推分支、開 PR（或更新 PR），在 `PROGRESS.md` 的「進行中」更新一行。PR 合併後，把那一行移到「最近完成」。
- 別人負責的模組要改之前，先在 Issue 或 PR 講一聲。

## 模組

| 資料夾 | 內容 | 語言 / 框架 |
| --- | --- | --- |
| `LabControl/labcontrol/` | Lab Control 量測程式 | Python、PyQt6 |
| `LabControl/labhub/` | NAS 上的 Hub（量子工程平台網頁、API） | Python 標準函式庫，不加第三方套件 |
| `LabLogViewer/` | 讀檔、擬合、畫圖 | Python、PyQt6 |
| `HFSSTool/` | HFSS 自動化工具 | Python、PyQt6、PyAEDT |
| `NetMeter/` | 流量監看（背景服務） | Python |
| `QELApp/` | 量子工程平台桌面版（內嵌 Hub 網頁與論文庫、330 / VPN 兩條通道） | Python、PyQt6、QtWebEngine |
| `QELWebsite/` | 實驗室對外網站（成員、老師、論文書目、工作區）；內容放 NAS，不進 repo | TypeScript、React、Vite |
| `QELApp/android/` | 量子工程平台 Android 版（同樣的兩條通道、Hub 通知） | Java、Android WebView（不用 AndroidX） |

各模組怎麼發佈、版本號和更新說明放哪裡，看 `RELEASING.md`。

## 一定要遵守

1. **repo 是公開的**：密碼、token、NAS / 路由器帳密、VPN 內部主機名、授權伺服器 IP、儀器序號、真實人名和電腦名，一律不寫進程式碼、設定、文件或測試。機密只放各電腦的設定檔或 NAS 上的資料。commit 前檢查 `git diff --cached`。
2. **不要放論文庫（paperlib）的程式碼或資料**。
3. **版本號只在發佈時改**，而且由模組負責人改（見 `RELEASING.md`）。
4. **Hub 與論文庫的更新只由站長發佈**。
5. 改了功能就補測試。PR 前跑該模組的測試，GitHub Actions 要通過。
6. 介面文字和更新說明用繁體中文。
7. 別人上傳的檔案、壓縮檔一律當不可信的資料：在獨立資料夾裡唯讀處理，不要執行裡面的程式。
