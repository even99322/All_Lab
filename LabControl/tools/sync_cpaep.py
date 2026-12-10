"""把讀檔程式（LabLogViewer）的 CPA-EP §4 n 值擬合套件複製到 Lab Control（labcontrol/analysis/ep/cpaep/）。

即時數據的 EP n 擬合直接用讀檔程式的同一份程式與參數（CPAEPConfig），所以不另寫一份：
讀檔程式那邊改了 → 跑這個腳本同步 → 跑 tests/test_1040_ep_cpaep.py（會檢查兩邊一致）。

    python LabControl/tools/sync_cpaep.py          # 複製
    python LabControl/tools/sync_cpaep.py --check  # 只檢查，不一致時回傳 1

複製的檔案內容不改，只把 ``from ..report_lang import`` 改成 ``from .report_lang import``
（讀檔程式的 report_lang.py 在上一層，這裡放在同一層）。
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "LabLogViewer" / "app" / "analysis" / "yig_fitting"
DST = REPO / "LabControl" / "labcontrol" / "analysis" / "ep" / "cpaep"
#: (讀檔程式裡的路徑, 複製到 cpaep/ 的檔名)
FILES = [("cpaep/config.py", "config.py"), ("cpaep/models.py", "models.py"),
         ("cpaep/preprocess.py", "preprocess.py"), ("cpaep/progress.py", "progress.py"),
         ("cpaep/fit_quartic.py", "fit_quartic.py"), ("report_lang.py", "report_lang.py")]
HEADER = "# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/{src} 複製，請勿直接修改。\n"


def converted(src: str) -> str:
    text = (SRC / src).read_text(encoding="utf-8")
    return HEADER.format(src=src) + text.replace("from ..report_lang import", "from .report_lang import")


def main(argv=None) -> int:
    check = "--check" in (argv if argv is not None else sys.argv[1:])
    if not SRC.is_dir():
        print(f"找不到讀檔程式的原始碼：{SRC}")
        return 2
    stale = []
    for src, dst in FILES:
        want = converted(src)
        path = DST / dst
        if not path.is_file() or path.read_text(encoding="utf-8") != want:
            stale.append(dst)
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(want, encoding="utf-8")
    if check:
        print("一致" if not stale else "與讀檔程式不一致：" + "、".join(stale))
        return 1 if stale else 0
    print("已同步：" + ("、".join(stale) if stale else "（原本就一致）"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
