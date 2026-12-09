"""v1.0.11: preferences go through app.core.prefs, which tests point at a temporary INI file."""

import os
import re
from pathlib import Path


def test_tests_never_touch_the_real_preferences(tmp_path):
    from app.core.prefs import prefs

    store = prefs()
    assert store.fileName() == os.environ["LABLOGVIEWER_PREFS_FILE"]
    store.setValue("check/value", "1")
    store.sync()
    assert Path(os.environ["LABLOGVIEWER_PREFS_FILE"]).is_file()


def test_no_direct_qsettings_for_the_app_store():
    root = Path(__file__).resolve().parents[1] / "app"
    offenders = [str(path) for path in root.rglob("*.py")
                 if path.name != "prefs.py" and re.search(r'QSettings\("CCU QEL"', path.read_text(encoding="utf-8"))]
    assert offenders == []
