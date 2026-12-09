LabLogViewer 1.1.0 Mac 測試版（原始碼，2026-12-09）
==============================================

這不是 .app 安裝檔，是原始碼，在 Mac 上直接用 Python 執行。

一、開啟程式
1. 需要 Python 3.12（python.org 或 Homebrew：brew install python@3.12）。
2. 雙擊 run_LabLogViewer.command。
   - 第一次若出現「無法打開，因為來自未識別的開發者」：
     在檔案上按右鍵 › 打開 › 再按「打開」，之後就能直接雙擊。
   - 第一次會在這個資料夾建立 .venv 並安裝套件（需要網路，約 3–10 分鐘），之後直接開啟。
3. 程式用的是這台電腦自己的資料夾（~/LabLogViewerData），跟安裝版相同。

二、自動測試（可選，約 1 小時）
雙擊 run_tests.command。測試用暫存資料夾，不會動到你的 LabLogViewerData。
結果在 test_result.txt。已知會失敗、和這次修改無關的：
- test_appearance_page_is_independent_from_quick_theme（舊問題）
- test_v020_native_tags 兩項（需要真實資料）

三、這版內容
和 Windows 版是同一份程式碼（含 Windows 工作列修正；那部分在 Mac 上會自動跳過）。
詳細修改見「更改說明_LabLogViewer_1.1.0_Windows修正.md」與 update.txt。

四、回報
把畫面截圖或 test_result.txt 傳回來即可。
