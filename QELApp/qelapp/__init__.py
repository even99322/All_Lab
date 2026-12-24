"""量子工程平台（桌面版）：在電腦上直接用 Hub 與論文庫，不用開瀏覽器。

* 兩條通道連 NAS 上的 Hub：實驗室內網（http://192.168.50.2:8765；328、330 都連得到）與 VPN（http://100.114.33.20:8765），
  自動選連得到的那條、斷線自動換另一條，不用憑證、不用 https。
* 內嵌 Hub 現有的網頁（量測查看、電磁鐵、數據查看、實驗記錄…）與論文庫；登入一次兩邊都登入。
* 系統匣常駐：量測結束（完成 / 停止 / 失敗）跳系統通知。
* 0.3.0：背景監控網路用量與 HFSS 授權（monitor.py；取代單獨的流量監看）。
* 從 Hub 自動更新（程式代號 qelapp，GitHub 標籤 qelapp-v<版本>）。

Hub 1.0.82 起電腦瀏覽器改用這個程式（手機瀏覽器照舊）；這裡顯示的仍是 Hub 的網頁。
"""
__version__ = "0.3.12"
APP_ID = "qelapp"                 # Hub「發佈程式」登記的代號
APP_NAME = "量子工程平台"
FILE_PREFIX = "QELApp"            # 安裝檔檔名前綴：QELApp_v<版本>_windows-setup.exe
WIN_APP_ID = "CCUQEL.QELApp"
#: 0.2.2：程式開著的時候持有這個 Windows mutex；安裝程式等它放掉（程式真的結束了）才開始換檔案
WIN_MUTEX = "CCUQEL.QELApp.Running"      # Windows 工作列 / 捷徑的 AppUserModelID
