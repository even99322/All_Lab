# PyInstaller：Windows → dist/QELApp/（資料夾版，給 Inno Setup 包成安裝程式）
#              macOS   → dist/QELApp.app
# QtWebEngine 由 PyInstaller 內建的 hook 收（QtWebEngineProcess、resources、locales）。
import re
import sys
from pathlib import Path

root = Path(SPECPATH).parent
ver = re.search(r'__version__ = "([^"]+)"', (root / "qelapp" / "__init__.py").read_text(encoding="utf-8")).group(1)

if sys.platform == "darwin":
    # PyPI 的 PyQt6-WebEngine-Qt6 在 Mac 裝好後，QtWebEngineCore.framework/Versions 底下除了 A 還多一個 Resources，
    # PyInstaller 的 QtWebEngine hook 會挑到 Resources 當版本 → QtWebEngineProcess 沒收進 App（啟動時
    # 「could not find Qt WebEngine Process」）。只讓它看到 A（Helpers / Resources 由 hook 改從最上層收）。
    import os as _os

    _listdir = _os.listdir

    def _only_a(path):
        names = _listdir(path)
        if str(path).replace("\\", "/").rstrip("/").endswith("QtWebEngineCore.framework/Versions"):
            return [n for n in names if n in ("A", "Current")] or names
        return names
    _os.listdir = _only_a

# 0.3.0：內嵌流量監看（repo 的 NetMeter/netmeter；qelapp/monitor.py 執行時才 import）
nm_mods = ["netmeter." + p.stem for p in (root.parent / "NetMeter" / "netmeter").glob("*.py") if p.stem != "__main__"]
a = Analysis([str(root / "packaging" / "qelapp_main.py")], pathex=[str(root), str(root.parent / "NetMeter")],
             hiddenimports=["PyQt6.QtWebEngineWidgets", "PyQt6.QtWebEngineCore", "PyQt6.QtNetwork", "PyQt6.QtSvg",
                            "psutil", "netmeter"] + nm_mods,
             datas=[(str(root / "qelapp" / "assets"), "qelapp/assets")],
             excludes=["numpy", "PyQt5", "PySide6", "matplotlib", "pandas", "scipy", "pytest", "tkinter",
                       "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.Qt3DCore", "PyQt6.QtMultimedia", "PyQt6.QtBluetooth"])


def _keep(dest: str) -> bool:
    """翻譯只留中文與英文（QtWebEngine 的 locales 全部約 50 MB）。"""
    d = dest.replace("\\", "/")
    if "/translations/" not in d:
        return True
    name = d.rsplit("/", 1)[-1]
    if "qtwebengine_locales" in d:
        return name in ("en-US.pak", "zh-TW.pak", "zh-CN.pak")
    return name.endswith((".qm",)) and any(t in name for t in ("_zh_TW", "_zh_CN", "_en"))


a.datas = [x for x in a.datas if _keep(x[0])]
pyz = PYZ(a.pure)
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)

    nums = tuple(int(x) for x in (ver.split(".") + ["0", "0", "0"])[:4])
    vinfo = VSVersionInfo(
        ffi=FixedFileInfo(filevers=nums, prodvers=nums),
        kids=[StringFileInfo([StringTable("040404b0", [
            StringStruct("CompanyName", "CCU QEL"), StringStruct("FileDescription", "量子工程平台"),
            StringStruct("FileVersion", ver), StringStruct("InternalName", "QELApp"),
            StringStruct("OriginalFilename", "QELApp.exe"), StringStruct("ProductName", "量子工程平台"),
            StringStruct("ProductVersion", ver),
            StringStruct("LegalCopyright", "CCU Quantum Engineering Lab")])]),
            VarFileInfo([VarStruct("Translation", [0x0404, 1200])])])
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="QELApp", console=False, upx=False, version=vinfo,
              icon=str(root / "packaging" / "qelapp.ico"))
    coll = COLLECT(exe, a.binaries, a.datas, name="QELApp", upx=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="QELApp", console=False, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="QELApp", upx=False)
    app = BUNDLE(coll, name="QELApp.app", bundle_identifier="tw.qel.qelapp", version=ver,
                 icon=str(root / "packaging" / "qelapp.icns"),
                 info_plist={"CFBundleDisplayName": "量子工程平台", "CFBundleName": "量子工程平台",
                             "CFBundleShortVersionString": ver, "NSHighResolutionCapable": True,
                             "NSAppTransportSecurity": {"NSAllowsArbitraryLoads": True,
                                                        "NSAllowsLocalNetworking": True}})
