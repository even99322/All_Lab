"""量測（Lab Control）、讀檔（LabLogViewer）兩個獨立程式的版本資訊與推播（0.0.27）。

    GET /get/info                      → {apps: [app_info(...), ...]}（下載頁、程式內版本檢查）
    GET /get/watch?app=&version=&wait= → 長輪詢：Hub 發佈了比 version 新的版本就立刻回應（程式內推播）
    GET /get/feed/<app>.json           → LabLogViewer 的更新 feed 格式（version、date、items、downloads）

app_info：
    downloads  各作業系統的安裝檔（.exe / .dmg，整個程式）
    code       「功能更新包」：最新的 Python zip（只有程式碼，約 1 MB）。打包版的 Lab Control 如果執行環境相同
               （requirements 指紋一樣），只下載這個 zip 就能更新功能、幾秒內重開，不用換掉整個 .exe。
    version    最新版本（安裝檔或功能更新包，取新的）
"""
from __future__ import annotations

import hashlib
import re
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .platform import file_platform

_REQ_CACHE: Dict[Tuple[str, float], Dict[str, str]] = {}


def requirements_fingerprint(text: str) -> str:
    """requirements.txt 的指紋：去掉註解、空白、大小寫，排序後的 sha256 前 16 碼。只看套件與版本限制。"""
    lines = []
    for line in str(text or "").splitlines():
        line = line.split("#", 1)[0].strip().lower().replace(" ", "")
        if line:
            lines.append(line)
    return hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()[:16]


def zip_runtime(path: Path) -> Dict[str, str]:
    """Python zip 的執行環境：{requirements: 指紋, python: "3.12"}（快取：檔案沒變就不再打開）。"""
    key = (str(path), path.stat().st_mtime)
    if key in _REQ_CACHE:
        return _REQ_CACHE[key]
    out = {"requirements": "", "python": ""}
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.startswith("__MACOSX/")]

            def shallow(name: str) -> Optional[str]:
                cands = sorted((n for n in names if n.rsplit("/", 1)[-1] == name), key=lambda n: n.count("/"))
                return cands[0] if cands and cands[0].count("/") <= 1 else None
            req = shallow("requirements.txt")
            if req:
                out["requirements"] = requirements_fingerprint(z.read(req).decode("utf-8", "replace"))
            pv = shallow(".python-version")
            if pv:
                out["python"] = z.read(pv).decode("utf-8", "replace").strip()
    except (OSError, zipfile.BadZipFile):
        pass
    _REQ_CACHE[key] = out
    return out


def _pv(v: str):
    from .server import parse_version

    return parse_version(v or "0")


def app_info(plat, mid: str) -> Dict[str, Any]:
    mods = plat.modules()
    m = mods.get(mid) or {}
    notes = {v["version"]: v.get("notes", "") for v in m.get("versions") or []}
    times = {v["version"]: v.get("time") for v in m.get("versions") or []}
    dl = [dict(f, url=f"/get/{mid}/{f['version']}/{_q(f['name'])}", notes=notes.get(f["version"], ""))
          for f in m.get("downloads") or []]
    code = None
    for v in m.get("versions") or []:                      # 新到舊：最新的完整 Python zip（不是安裝檔）
        z = [f for f in v["files"] if f["name"].lower().endswith(".zip") and not f.get("platform")]
        if z:
            f = z[0]
            rt = zip_runtime(plat.modules_dir / mid / v["version"] / f["name"])
            code = {"name": f["name"], "version": v["version"], "size": f["size"], "sha256": f.get("sha256", ""),
                    "url": f"/get/{mid}/{v['version']}/{_q(f['name'])}", "notes": v.get("notes", ""),
                    "time": v.get("time"), **rt}
            break
    vers = [f["version"] for f in dl] + ([code["version"]] if code else [])
    latest = max(vers, key=_pv, default=None)
    return {"id": mid, "name": m.get("name", mid), "app": m.get("app", mid), "description": m.get("description", ""),
            "note": m.get("note", ""),
            "downloads": dl, "code": code, "version": latest,
            "installer_version": max((f["version"] for f in dl), key=_pv, default=None),
            "notes": notes.get(latest or "", ""), "time": times.get(latest or "")}


def all_apps(plat) -> List[Dict[str, Any]]:
    return [app_info(plat, mid) for mid in plat.apps()]      # 1.0.50：含「發佈程式」頁登記的程式


def watch(plat, mid: str, version: str, wait: float) -> Dict[str, Any]:
    """等到 Hub 上有比 version 新的 mid（或 wait 秒到），回傳 {changed, app}。"""
    deadline = time.monotonic() + max(0.0, min(float(wait or 0), 120.0))
    while True:
        with plat.release_cond:
            seq = plat.release_seq
        info = app_info(plat, mid)
        if info["version"] and _pv(info["version"]) > _pv(version):
            return {"changed": True, "app": info}
        left = deadline - time.monotonic()
        if left <= 0:
            return {"changed": False, "app": info}
        with plat.release_cond:
            if plat.release_seq == seq:
                plat.release_cond.wait(timeout=left)


def lablogviewer_feed(plat, mid: str = "lablogviewer") -> Dict[str, Any]:
    """LabLogViewer 的 latest.json 格式（app/core/update_feed.py）＋ 這次的安裝檔清單。"""
    info = app_info(plat, mid)
    ver = info.get("installer_version") or info.get("version") or "0"
    notes = next((f.get("notes") for f in info["downloads"] if f["version"] == ver), "") or info.get("notes") or ""
    items = []
    for line in notes.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if line and not line.startswith("#"):
            items.append({"category": "improved", "zh": line, "en": line})
    t = next((f for f in info["downloads"] if f["version"] == ver), None)
    date = time.strftime("%Y-%m-%d", time.localtime(info.get("time") or time.time())) if t else ""
    return {"version": ver, "date": date, "items": items[:200], "line": 1,   # 1.0.0 正式版起的版號
            "downloads": [f for f in info["downloads"] if f["version"] == ver]}


def _q(name: str) -> str:
    import urllib.parse

    return urllib.parse.quote(name)


# ---- Windows 一鍵安裝（0.0.28）-------------------------------------------------------------------------
SETUP_APPS = ("labcontrol", "lablogviewer")


def is_setup_name(name: str) -> bool:
    n = str(name).lower()
    return n.endswith(".exe") and "setup" in n


def setup_info(plat) -> Optional[Dict[str, Any]]:
    """最新的 QELSetup_v<版本>_windows.exe（下載頁的「Windows 一鍵安裝」）；沒有 → None。"""
    info = app_info(plat, "setup")
    win = [f for f in info["downloads"] if f.get("platform") == "windows"]
    win.sort(key=lambda f: _pv(f["version"]), reverse=True)
    return win[0] if win else None


def _plan_file(plat, mid: str, platform: str, arch: str) -> Optional[Dict[str, Any]]:
    m = plat.modules().get(mid) or {}
    files = [dict(f, version=v["version"], url=f"/get/{mid}/{v['version']}/{_q(f['name'])}")
             for v in m.get("versions") or [] for f in v["files"] if f.get("platform") == platform]
    if platform == "windows":
        files = [f for f in files if is_setup_name(f["name"])]
    else:                                                  # macOS：.dmg；同晶片 > universal > 沒寫
        files = [f for f in files if f["name"].lower().endswith(".dmg")
                 and (f.get("arch") or "") in (arch, "universal2", "")]
    if not files:
        return None
    best = max(_pv(f["version"]) for f in files)
    files = [f for f in files if _pv(f["version"]) == best]
    files.sort(key=lambda f: 0 if (f.get("arch") or "") == arch else 1 if f.get("arch") == "universal2" else 2)
    return files[0]


_NOT_APPS = ("setup", "llvpets")


def plan_apps(plat, apps: Any = None) -> List[str]:
    """1.0.52：清單要列哪些程式。沒指定 → 量測、讀檔（舊的一鍵安裝 QELSetup 只認這兩個）；
    ?apps=qelapp,labcontrol → 只列這幾個（內建或「發佈程式」頁登記的程式，認不得的略過）。"""
    if apps is None or apps == "":
        return list(SETUP_APPS)
    items = apps if isinstance(apps, (list, tuple)) else re.split(r"[\s,]+", str(apps))
    mods = plat.modules()
    out: List[str] = []
    for a in items:
        a = str(a).strip().lower()
        if re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,39}", a) and a in mods and a not in _NOT_APPS and a not in out:
            out.append(a)
    return out[:12]


def win_apps(plat) -> List[str]:
    """/get/win 沒指定程式時列出來讓人選的：下載頁上有 Windows 安裝程式的全部程式（量測、讀檔、平台…）。"""
    return [mid for mid in plat.apps() if mid not in _NOT_APPS and _plan_file(plat, mid, "windows", "x86_64")]


def setup_plan(plat, platform: str = "windows", arch: str = "x86_64", pets: bool = False, apps: Any = None) -> str:
    """一鍵安裝讀的清單（純文字，一行一個程式）：
        app|版本|檔名|大小|sha256|網址路徑
    Windows：每個程式最新的安裝程式（*setup*.exe，Inno Setup，能用 /SILENT 安裝）；
    macOS（?platform=macos&arch=arm64|x86_64）：最新的 .dmg（同晶片優先），給 /get/mac 安裝腳本。
    pets（?pets=1，0.0.30 的一鍵安裝、Mac 腳本、讀檔程式）：多一行 pets|…，讀檔的寵物圖檔 zip。
    舊的一鍵安裝（1.0.0）不帶 pets=1，不會看到這行。
    apps（?apps=qelapp,labcontrol，1.0.52）：只列這幾個程式（見 plan_apps）。"""
    platform = "macos" if str(platform).lower().startswith("mac") else "windows"
    arch = "arm64" if str(arch).lower() in ("arm64", "aarch64") else "x86_64"
    lines = [f"# QEL setup plan v1 ({platform} {arch}): app|version|file|size|sha256|path"]
    for mid in plan_apps(plat, apps):
        f = _plan_file(plat, mid, platform, arch)
        if f is not None:
            lines.append("|".join([mid, f["version"], f["name"], str(f.get("size", 0)), f.get("sha256", ""),
                                   f["url"]]))
    f = pets_file(plat) if pets else None
    if f is not None:                                      # 0.0.30：寵物圖檔（安裝時選擇要不要）
        lines.append("|".join(["pets", f["version"], f["name"], str(f.get("size", 0)), f.get("sha256", ""),
                               f["url"]]))
    return "\n".join(lines) + "\n"


def pets_file(plat) -> Optional[Dict[str, Any]]:
    """最新的讀檔寵物圖檔 LabLogViewerPets_v<版本>.zip（所有作業系統共用）；沒有 → None。"""
    m = plat.modules().get("llvpets") or {}
    for v in m.get("versions") or []:                      # 新到舊
        z = [f for f in v["files"] if f["name"].lower().endswith(".zip")]
        if z:
            return dict(z[0], version=v["version"], url=f"/get/llvpets/{v['version']}/{_q(z[0]['name'])}")
    return None


MAC_SCRIPT = r"""#!/bin/bash
# 量子工程平台 Mac 安裝（從實驗室 NAS）：在「終端機」貼上
#     curl -fsSL __BASE__/get/mac | bash
# 下載平台桌面版（QELApp）、量測（Lab Control）與讀檔（LabLogViewer）這台 Mac 晶片的最新版、檢查 sha256、裝到「應用程式」。
# 用 curl 下載不會被標成「從網路下載」，所以不會出現「已損毀，無法打開」。只裝一個：QEL_APPS=labcontrol
# 其他程式（1.0.52）：網址加 ?apps=，例如 curl -fsSL __BASE__/get/mac?apps=qelapp | bash
# 讀檔程式的桌面寵物（約 220 MB）會問要不要下載；不問直接決定：QEL_PETS=1（要）或 QEL_PETS=0（不要）
set -euo pipefail
# 變數一律 ${VAR}：macOS 的 bash 3.2 會把 $VAR 後面緊接的中文位元組當成變數名稱的一部分
main() {
  local BASE="__BASE__" APPS="${QEL_APPS:-__APPS__}" ARCH DEST TMP PLAN
  ARCH=$(uname -m); [ "${ARCH}" = "arm64" ] || ARCH="x86_64"
  DEST="/Applications"; [ -w "${DEST}" ] || DEST="${HOME}/Applications"; mkdir -p "${DEST}"
  TMP=$(mktemp -d); trap "rm -rf '${TMP}'" EXIT
  echo "量子工程平台：${BASE}（${ARCH}）→ ${DEST}"
  PLAN=$(curl -fsSL "${BASE}/get/setup.txt?platform=macos&arch=${ARCH}&pets=1&apps=${APPS// /,}")
  local n=0 app ver name size sha path mnt src dst PETS_LINE="" WANT
  while IFS='|' read -r app ver name size sha path; do
    case "${app}" in ""|\#*) continue ;; esac
    if [ "${app}" = "pets" ]; then PETS_LINE="${ver}|${name}|${size}|${sha}|${path}"; continue; fi
    case " ${APPS} " in *" ${app} "*) ;; *) continue ;; esac
    echo "⬇ ${name}"
    curl -fL --progress-bar "${BASE}${path}" -o "${TMP}/${name}"
    echo "${sha}  ${TMP}/${name}" | shasum -a 256 -c - >/dev/null || { echo "✖ ${name} 檢查碼不符"; exit 1; }
    mnt=$(mktemp -d)
    hdiutil attach -nobrowse -readonly -noautoopen -mountpoint "${mnt}" "${TMP}/${name}" >/dev/null
    src=$(ls -d "${mnt}"/*.app | head -1)
    dst="${DEST}/$(basename "${src}")"
    osascript -e "quit app \"$(basename "${src}" .app)\"" >/dev/null 2>&1 || true
    rm -rf "${dst}"
    ditto "${src}" "${dst}"
    hdiutil detach "${mnt}" -quiet || true
    xattr -dr com.apple.quarantine "${dst}" 2>/dev/null || true
    echo "✔ ${dst}（${ver}）"
    n=$((n + 1))
  done <<< "${PLAN}"
  [ "${n}" -gt 0 ] || { echo "✖ 平台上還沒有這台 Mac（${ARCH}）的安裝檔"; exit 1; }
  WANT="${QEL_PETS:-}"
  case " ${APPS} " in *" lablogviewer "*) ;; *) WANT="0" ;; esac
  if [ -n "${PETS_LINE}" ] && [ -z "${WANT}" ] && (exec </dev/tty) 2>/dev/null; then
    IFS='|' read -r ver name size sha path <<< "${PETS_LINE}"
    printf "要下載讀檔程式的桌面寵物嗎？（約 %s MB，之後也能在讀檔程式的「設定 → 寵物」下載）[y/N] " \
      "$(( size / 1000000 ))"
    read -r WANT </dev/tty || WANT=""
  fi
  case "${WANT}" in
    y|Y|yes|YES|1) install_pets "${BASE}" "${TMP}" "${PETS_LINE}" ;;
    *) [ -z "${PETS_LINE}" ] || echo "（沒有下載桌面寵物：之後可以在讀檔程式的「設定 → 寵物」下載）" ;;
  esac
  echo "完成。之後程式都會自己收到更新。"
}
install_pets() {
  local BASE="${1}" TMP="${2}" ver name size sha path PETS
  IFS='|' read -r ver name size sha path <<< "${3}"
  PETS="${HOME}/Library/Application Support/LabLogViewer/pets"
  echo "⬇ ${name}"
  curl -fL --progress-bar "${BASE}${path}" -o "${TMP}/${name}"
  echo "${sha}  ${TMP}/${name}" | shasum -a 256 -c - >/dev/null || { echo "✖ ${name} 檢查碼不符"; exit 1; }
  rm -rf "${PETS}.new"; mkdir -p "${PETS}.new"
  ditto -x -k "${TMP}/${name}" "${PETS}.new"
  rm -rf "${PETS}"; mv "${PETS}.new" "${PETS}"
  echo "✔ 桌面寵物（${ver}）→ ${PETS}"
}
main "$@"
"""


MAC_APPS = ("qelapp", "labcontrol", "lablogviewer")      # 1.0.54：Mac 一行安裝預設也裝平台桌面版


def mac_script(base: str, apps: Optional[List[str]] = None) -> str:
    names = " ".join(apps) if apps else " ".join(MAC_APPS)
    return MAC_SCRIPT.replace("__BASE__", base.rstrip("/")).replace("__APPS__", names)


# ---- Windows 一行安裝（1.0.52）-------------------------------------------------------------------------
# 按 Win+R 貼上 powershell -c "irm http://<NAS>:8765/get/win | iex"。用 PowerShell 下載的檔案沒有
# 「從網路下載」的標記（Mark of the Web），所以沒有瀏覽器的「不常下載」、也沒有 SmartScreen「已保護您的電腦」。
# 腳本要能在 Windows 內建的 PowerShell 5.1 跑：不用 emoji（主控台字型沒有）、不用 exit（會關掉視窗）。
WIN_SCRIPT = r"""# 量子工程平台 Windows 安裝（從實驗室 NAS）：按 Win+R，貼上這一行按 Enter
#     powershell -c "irm __BASE__/get/win | iex"
# 列出平台上的程式讓你選（Enter = 全部），下載最新版、檢查 sha256、安裝到你的使用者資料夾（不需要系統管理員）。
# 只裝某幾個：網址加 ?apps=，例如 __BASE__/get/win?apps=qelapp
& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'
  $base = '__BASE__'
  $ask = __ASK__
  $apps = @(__APPS__)
  $names = @{ __NAMES__ }
  $pause = -not $env:QEL_NOPAUSE
  $tmp = Join-Path $env:TEMP ('qel-setup-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
  try {
    Write-Host ''
    Write-Host '  量子工程平台  安裝 / 更新' -ForegroundColor Cyan
    Write-Host "  來源：$base"
    Write-Host ''
    if ($env:QEL_APPS) { $apps = @($env:QEL_APPS -split '[\s,]+' | Where-Object { $_ }); $ask = $false }
    if (-not $apps.Count) { throw '平台上找不到要裝的程式（站長還沒有上傳 Windows 安裝程式，或 ?apps= 寫錯）。' }
    $plan = (Invoke-WebRequest -UseBasicParsing -Uri ("$base/get/setup.txt?pets=1&apps=" + ($apps -join ','))).Content
    $rows = @(); $pets = $null
    foreach ($ln in ($plan -split "`n")) {
      $ln = $ln.Trim()
      if (-not $ln -or $ln.StartsWith('#')) { continue }
      $c = $ln.Split('|')
      if ($c.Count -lt 6) { continue }
      $r = [pscustomobject]@{ app = $c[0]; ver = $c[1]; file = $c[2]; size = [double]$c[3]; sha = $c[4]; path = $c[5]
                              name = $(if ($names[$c[0]]) { $names[$c[0]] } else { $c[0] }) }
      if ($r.app -eq 'pets') { $pets = $r } else { $rows += $r }
    }
    if (-not $rows.Count) { throw '平台上還沒有這些程式的 Windows 安裝程式。' }
    $i = 0
    foreach ($r in $rows) { $i++; Write-Host ('  [{0}] {1}  {2}  ({3:N0} MB)' -f $i, $r.name, $r.ver, ($r.size / 1MB)) }
    Write-Host ''
    $sel = $rows
    if ($ask -and $rows.Count -gt 1) {
      $a = Read-Host '  要裝哪些？直接按 Enter = 全部；或輸入編號，例如 1,3'
      if ($a -and $a.Trim()) {
        $sel = @()
        foreach ($t in ($a -split '[\s,]+')) {
          $n = 0
          if ([int]::TryParse($t, [ref]$n) -and $n -ge 1 -and $n -le $rows.Count -and $sel -notcontains $rows[$n - 1]) { $sel += $rows[$n - 1] }
        }
        if (-not $sel.Count) { throw '沒有選到程式。' }
      }
    }
    New-Item -ItemType Directory -Path $tmp -Force | Out-Null
    foreach ($r in $sel) {
      $f = Join-Path $tmp $r.file
      Write-Host ('  下載 {0} {1} ...' -f $r.name, $r.ver)
      Invoke-WebRequest -UseBasicParsing -Uri ($base + $r.path) -OutFile $f
      $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower()
      if ($r.sha -and $h -ne $r.sha.ToLower()) { throw ('{0} 的檢查碼不符：下載不完整，請再試一次。' -f $r.file) }
      Write-Host ('  安裝 {0} ...' -f $r.name)
      $p = Start-Process -FilePath $f -ArgumentList '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS', '/SP-' -Wait -PassThru
      if ($p.ExitCode -ne 0) { throw ('{0} 安裝失敗（代碼 {1}）。' -f $r.name, $p.ExitCode) }
      Write-Host ('  完成：{0} {1}' -f $r.name, $r.ver) -ForegroundColor Green
    }
    if ($pets -and ($sel | Where-Object { $_.app -eq 'lablogviewer' })) {
      $want = $env:QEL_PETS
      if (-not $want -and $ask) { $want = Read-Host ('  要下載讀檔程式的桌面寵物嗎？（約 {0:N0} MB，之後也能在讀檔程式的「設定 → 寵物」下載）[y/N]' -f ($pets.size / 1MB)) }
      if ($want -match '^(y|yes|1)$') {
        $z = Join-Path $tmp $pets.file
        Write-Host '  下載桌面寵物 ...'
        Invoke-WebRequest -UseBasicParsing -Uri ($base + $pets.path) -OutFile $z
        if ($pets.sha -and (Get-FileHash -Algorithm SHA256 -LiteralPath $z).Hash.ToLower() -ne $pets.sha.ToLower()) { throw '桌面寵物的檢查碼不符。' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $d = Join-Path $env:LOCALAPPDATA 'LabLogViewer\pets'; $n = $d + '.new'
        New-Item -ItemType Directory -Path (Split-Path $d) -Force | Out-Null
        if (Test-Path -LiteralPath $n) { Remove-Item -LiteralPath $n -Recurse -Force }
        [IO.Compression.ZipFile]::ExtractToDirectory($z, $n)
        if (Test-Path -LiteralPath $d) { Remove-Item -LiteralPath $d -Recurse -Force }
        Move-Item -LiteralPath $n -Destination $d
        Write-Host ('  完成：桌面寵物 {0}' -f $pets.ver) -ForegroundColor Green
      }
    }
    Write-Host ''
    Write-Host '  全部裝好了：從開始功能表或桌面打開。之後程式會自己收到更新。' -ForegroundColor Green
  } catch {
    Write-Host ''
    Write-Host ('  安裝沒有完成：' + $_.Exception.Message) -ForegroundColor Red
  } finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
  }
  if ($pause) { Write-Host ''; Read-Host '  按 Enter 關閉' | Out-Null }
}
"""


def _ps(s: str) -> str:
    """PowerShell 單引號字串（站長填的程式名稱可能有 '）。"""
    return "'" + re.sub(r"[\x00-\x1f]", " ", str(s)).replace("'", "''") + "'"


def win_script(plat, base: str, apps: Any = None) -> str:
    chosen = plan_apps(plat, apps) if apps else win_apps(plat)
    mods = plat.modules()
    def label(mid: str) -> str:
        m = mods.get(mid) or {}
        name, app = str(m.get("name") or mid), str(m.get("app") or "")
        return f"{name}（{app}）" if app and app not in (mid, name) else name

    names = "; ".join(f"{_ps(m)} = {_ps(label(m))}" for m in chosen)
    return (WIN_SCRIPT.replace("__BASE__", base.rstrip("/").replace("'", ""))
            .replace("__ASK__", "$false" if apps else "$true")
            .replace("__APPS__", ", ".join(_ps(m) for m in chosen))
            .replace("__NAMES__", names))


def public_file(name: str) -> bool:
    """/get/<app>/… 不用登入可以下載的檔：安裝檔與功能更新包（Python zip）。"""
    return bool(file_platform(name)) or name.lower().endswith(".zip")
