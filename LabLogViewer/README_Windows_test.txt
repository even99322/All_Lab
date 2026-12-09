LabLogViewer 1.1.0 Windows 測試版（原始碼，2026-12-09）
==============================================

這不是安裝檔：Mac 無法產生 Windows 的 .exe，所以這包是原始碼，在 Windows 上直接用 Python 執行。

一、開啟程式
1. 需要 Python 3.12（python.org 下載，安裝時勾「Add python.exe to PATH」）。
2. 雙擊 run_LabLogViewer.bat。
   第一次會在這個資料夾建立 .venv 並安裝套件（需要網路，約 3–10 分鐘），之後直接開啟。
3. 程式用的是這台電腦自己的資料夾（文件\LabLogViewerData），跟安裝版相同。

二、自動測試（可選，約 1 小時）
雙擊 run_tests.bat。測試用暫存資料夾，不會動到你的 LabLogViewerData。
結果在 test_result.txt。已知會失敗、和 Windows 無關的：
- test_appearance_page_is_independent_from_quick_theme（舊問題）
- test_v020_native_tags 兩項（需要真實資料）

三、這次建議特別看的地方
1. 設定 › 診斷與關於：在清單最上面；logo 下四個按鈕，最下面「新手教學」與「© 2026」那行對齊（Windows 字型較大）。
2. 介面 › 線上論文庫：在實驗室網路開內網、在家用 VPN；兩個都連不到要出現提示，不應該卡住。
   Windows 防火牆若擋連線，會顯示連不到（不會當掉）。
3. 示意圖（DXF）：金屬層拉絲銅、YIG 黑亮球、自旋方向預設關；拖曳物件要順（這版已把銅紋繪製加速約 15 倍）。
4. 擬合後桌寵經驗值：單條約 5、連續擬合依條數增加、最多 20。
5. Compare Traces 顯示 (Beta)／（測試）。
6. 液態玻璃配色主題、淺色主題的數據圖底色、Help 新圖片（英文 Solara）。
7. 舊提醒：Windows 雙顯示卡「高效能／省電」、直式螢幕實機。

四、回報
把畫面截圖或 test_result.txt 傳回來即可。
