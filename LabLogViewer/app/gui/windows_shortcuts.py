"""Keep the Windows shortcuts in step with the app icon chosen in Settings.

A Windows shortcut (.lnk) keeps its own icon, so changing the app icon inside the program
does not change the Desktop / Start-menu shortcuts the installer made. This module rewrites
the icon of those shortcuts (only ones that start this program and are named LabLogViewer)
and can create a fresh Desktop shortcut. Shortcuts the user pinned or made by hand elsewhere
are left alone. Nothing here runs on macOS / Linux.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from app.gui import app_icon

SHORTCUT_NAME = "LabLogViewer.lnk"
_NO_WINDOW = 0x08000000


def is_supported() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False) or os.environ.get("LABLOGVIEWER_FORCE_SHORTCUTS"))


def icon_file(number: int) -> Path:
    """The .ico of one icon design: installed beside the program, else inside the icons folder."""
    if int(number) == app_icon.CUSTOM:                    # the imported picture
        custom = app_icon.custom_icon_path().with_suffix(".ico")
        if custom.is_file():
            return custom
    number = number if 1 <= int(number) <= app_icon.COUNT else app_icon.DEFAULT
    beside = Path(sys.executable).parent / "shortcut_icons" / f"app_icon_{number}.ico"
    return beside if beside.exists() else app_icon.icon_path(number).with_suffix(".ico")


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _powershell(script: str) -> str:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW,
    )
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or f"PowerShell exited with {result.returncode}")
    return result.stdout


def shortcut_folders() -> list[Path]:
    """Where the installer puts its shortcuts: the Desktop and the Start-menu group."""
    folders: list[Path] = []
    appdata = os.environ.get("APPDATA")
    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        folders.append(Path(userprofile) / "Desktop")
        folders.append(Path(userprofile) / "OneDrive" / "Desktop")
    if appdata:
        folders.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "LabLogViewer")
        folders.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return folders


def pinned_folder() -> Path | None:
    """Where Windows keeps the shortcuts of programs pinned to the taskbar."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch" / "User Pinned" / "TaskBar"


def can_sync() -> bool:
    """Shortcuts of this program are kept in step on Windows, installed or run from source (only shortcuts that
    start this program or carry its taskbar ID are touched)."""
    return sys.platform == "win32"


def _candidates(folders: list[Path] | None, pinned: Path | None) -> list[Path]:
    links = [folder / SHORTCUT_NAME for folder in (folders if folders is not None else shortcut_folders())
             if (folder / SHORTCUT_NAME).is_file()]
    if pinned is not None and pinned.is_dir():           # a pin may have any name: the check below decides
        links += sorted(p for p in pinned.glob("*.lnk") if p.is_file())
    seen, out = set(), []
    for link in links:
        key = str(link).lower()
        if key not in seen:
            seen.add(key)
            out.append(link)
    return out


def update_shortcut_icons(number: int, folders: list[Path] | None = None, program: str | None = None,
                          pinned: Path | None | bool = True) -> list[str]:
    """Point this program's shortcuts at icon ``number`` and give them its taskbar ID; returns those changed.

    Looked at: the installer's Desktop / Start-menu shortcuts and every shortcut pinned to the taskbar. Changed
    only when the shortcut starts this program or already carries LabLogViewer's taskbar ID (a pin made from a
    running window); other programs' pins are left alone. A pinned LabLogViewer then shows the chosen icon and
    groups with the open windows — no need to unpin and pin again after an update."""
    program = str(Path(program or sys.executable))
    icon = icon_file(number)
    if not icon.exists():
        return []
    app_id = app_icon.WINDOWS_APP_IDS["main"]
    if pinned is True:
        pinned = pinned_folder()
    changed: list[str] = []
    for link in _candidates(folders, pinned or None):
        want = str(icon) + ",0"
        script = (
            _APP_ID_TYPE
            + f"$l={_quote(str(link))};$s=(New-Object -ComObject WScript.Shell).CreateShortcut($l);"
            + f"$id='';try{{$id=[LabLogViewerLnk]::GetAppId($l)}}catch{{}};"
            + f"if($s.TargetPath -ieq {_quote(program)} -or $id -eq {_quote(app_id)}){{"
            + f"if($s.IconLocation -ne {_quote(want)}){{$s.IconLocation={_quote(want)};$s.Save()}};"
            + f"if($id -ne {_quote(app_id)}){{[LabLogViewerLnk]::SetAppId($l,{_quote(app_id)})}};'changed'}}"
        )
        try:
            if "changed" in _powershell(script):
                changed.append(str(link))
        except (OSError, subprocess.SubprocessError):
            continue
    if changed:
        refresh_shell(changed)
    return changed


def sync_at_start(number: int, version: str) -> list[str]:
    """Once per version and icon: bring this program's shortcuts and taskbar pins in step (first start after an
    update, or after the icon changed while the program was not running). Remembered in the state folder."""
    if not can_sync():
        return []
    import json

    from app.core.external_state import default_state_path

    marker = default_state_path("windows_shortcuts.json")
    want = {"version": str(version), "icon": int(number), "program": str(Path(sys.executable)).lower()}
    try:
        if json.loads(marker.read_text(encoding="utf-8")) == want:
            return []
    except (OSError, ValueError):
        pass
    changed = update_shortcut_icons(number)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps(want), encoding="utf-8")
    except OSError:
        pass
    return changed


# WScript.Shell cannot write a shortcut's AppUserModelID (the property that lets Windows file the
# shortcut and the running program under one taskbar button), so a little C# does it through
# IPropertyStore. Kept apart from the f-strings below because of its braces.
_APP_ID_TYPE = r"""
if (-not ('LabLogViewerLnk' -as [type])) { Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("00021401-0000-0000-C000-000000000046")] class LlvShellLink {}
[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("0000010b-0000-0000-C000-000000000046")]
interface LlvPersistFile {
    void GetClassID(out Guid id);
    [PreserveSig] int IsDirty();
    void Load([MarshalAs(UnmanagedType.LPWStr)] string file, uint mode);
    void Save([MarshalAs(UnmanagedType.LPWStr)] string file, bool remember);
    void SaveCompleted([MarshalAs(UnmanagedType.LPWStr)] string file);
    void GetCurFile([MarshalAs(UnmanagedType.LPWStr)] out string file);
}
[StructLayout(LayoutKind.Sequential, Pack = 4)] struct LlvPropertyKey { public Guid fmtid; public uint pid; }
[StructLayout(LayoutKind.Explicit, Size = 24)] struct LlvPropVariant { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }
[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
interface LlvPropertyStore {
    void GetCount(out uint count);
    void GetAt(uint index, out LlvPropertyKey key);
    void GetValue(ref LlvPropertyKey key, out LlvPropVariant value);
    void SetValue(ref LlvPropertyKey key, ref LlvPropVariant value);
    void Commit();
}
public static class LabLogViewerLnk {
    static LlvPropertyKey Key() {
        LlvPropertyKey key = new LlvPropertyKey();
        key.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"); key.pid = 5;   // PKEY_AppUserModel_ID
        return key;
    }
    public static void SetAppId(string path, string appId) {
        object link = new LlvShellLink();
        ((LlvPersistFile)link).Load(path, 2);                                           // STGM_READWRITE
        LlvPropertyKey key = Key();
        LlvPropVariant value = new LlvPropVariant();
        value.vt = 31; value.p = Marshal.StringToCoTaskMemUni(appId);                   // VT_LPWSTR
        try { ((LlvPropertyStore)link).SetValue(ref key, ref value); ((LlvPropertyStore)link).Commit(); }
        finally { Marshal.FreeCoTaskMem(value.p); }
        ((LlvPersistFile)link).Save(path, true);
    }
    public static string GetAppId(string path) {
        object link = new LlvShellLink();
        ((LlvPersistFile)link).Load(path, 0);
        LlvPropertyKey key = Key();
        LlvPropVariant value;
        ((LlvPropertyStore)link).GetValue(ref key, out value);
        return value.vt == 31 ? Marshal.PtrToStringUni(value.p) : "";
    }
}
'@ }
"""


def set_shortcut_app_id(link: str | Path, app_id: str | None = None) -> None:
    """Give a shortcut the program's AppUserModelID (see app_icon.set_windows_app_id)."""
    app_id = app_id or app_icon.WINDOWS_APP_IDS["main"]
    _powershell(_APP_ID_TYPE + f"[LabLogViewerLnk]::SetAppId({_quote(str(link))},{_quote(app_id)})")


def shortcut_app_id(link: str | Path) -> str:
    """The AppUserModelID stored in a shortcut ('' when it has none)."""
    return _powershell(_APP_ID_TYPE + f"[LabLogViewerLnk]::GetAppId({_quote(str(link))})").strip()


def create_desktop_shortcut(number: int) -> str:
    """Create (or replace) the Desktop shortcut with icon ``number``; returns its path.

    The shortcut carries the same AppUserModelID as the running program, so it and the open
    window share one taskbar button (and pinning the window pins this shortcut).
    """
    program = Path(sys.executable)
    link = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop" / SHORTCUT_NAME
    script = (
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_quote(str(link))});"
        f"$s.TargetPath={_quote(str(program))};$s.WorkingDirectory={_quote(str(program.parent))};"
        f"$s.IconLocation={_quote(str(icon_file(number)) + ',0')};$s.Save()"
    )
    _powershell(script)
    try:
        set_shortcut_app_id(link)
    except (OSError, subprocess.SubprocessError):
        pass                                    # the shortcut still works, just without the shared ID
    refresh_shell()
    return str(link)


def refresh_shell(paths: list[str] | None = None) -> None:
    """Tell Explorer that icons changed (SHCNE_ASSOCCHANGED, and SHCNE_UPDATEITEM for each changed shortcut, which
    the taskbar's pins listen to), so it redraws without a restart."""
    try:
        import ctypes

        for path in paths or []:
            ctypes.windll.shell32.SHChangeNotify(0x00002000, 0x0005, ctypes.c_wchar_p(path), None)   # UPDATEITEM, PATHW
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except (AttributeError, OSError):
        pass
