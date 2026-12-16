"""CI：給 Android 模擬器測的 Hub ＋ 測試用論文庫（帳號 admin / adminpw）。模擬器裡的 10.0.2.2 = 這台的 127.0.0.1。

    python test_hub.py <資料夾> <Hub 埠> <論文庫埠>     → 印出 ready 後一直服務
"""
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "LabControl"
sys.path.insert(0, str(ROOT))

from labhub.server import Config, make_server  # noqa: E402
from tests import fake_paperlib  # noqa: E402

data, port, plport = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
psrv, _, purl = fake_paperlib.start(plport)
srv, state = make_server(Config(data, token="ci-device-token", paperlib_url=purl,
                                paperlib_public=f"http://10.0.2.2:{plport}"), "127.0.0.1", port)
print("ready", flush=True)
srv.serve_forever()
