#!/bin/bash
# 量子工程平台 Mac 安裝（直接從 GitHub，不經過實驗室 NAS）：在「終端機」貼上
#     curl -fsSL https://raw.githubusercontent.com/even99322/All_Lab/main/install/mac.sh | bash
# 在實驗室外、沒開 VPN 也能裝；也不吃 NAS 的流量。下載這台 Mac 晶片的最新版、檢查 sha256、裝到「應用程式」。
# 用 curl 下載不會被標成「從網路下載」，所以不會出現「已損毀，無法打開」。
# 預設裝平台（桌面版）、量測、讀檔；只裝某幾個：curl … | QEL_APPS="qelapp labcontrol" bash
#   代號：qelapp（量子工程平台）、labcontrol（量測）、lablogviewer（讀檔）、netmeter（流量監看）
# 讀檔程式的桌面寵物（約 220 MB）會問要不要下載；不問直接決定：QEL_PETS=1（要）或 QEL_PETS=0（不要）
set -euo pipefail
# 變數一律 ${VAR}：macOS 的 bash 3.2 會把 $VAR 後面緊接的中文位元組當成變數名稱的一部分
main() {
  local REPO="${QEL_GITHUB_REPO:-even99322/All_Lab}" APPS="${QEL_APPS:-qelapp labcontrol lablogviewer}" ARCH DEST TMP
  ARCH=$(uname -m); [ "${ARCH}" = "arm64" ] || ARCH="x86_64"
  DEST="/Applications"; [ -w "${DEST}" ] || DEST="${HOME}/Applications"; mkdir -p "${DEST}"
  TMP=$(mktemp -d); trap "rm -rf '${TMP}'" EXIT
  echo "量子工程平台（從 GitHub：${REPO}，${ARCH}）→ ${DEST}"
  local AUTH=()
  [ -z "${GITHUB_TOKEN:-}" ] || AUTH=(-H "Authorization: Bearer ${GITHUB_TOKEN}")
  local page
  for page in 1 2 3; do
    curl -fsSL ${AUTH[@]+"${AUTH[@]}"} -H "Accept: application/vnd.github+json" \
      "https://api.github.com/repos/${REPO}/releases?per_page=100&page=${page}" -o "${TMP}/rel${page}.json"
  done
  # GitHub 的 JSON → 一行一個：app|版本|檔名|大小|sha256|網址（macOS 內建的 JavaScript，不用另外裝 python / jq）
  local PLAN
  PLAN=$(osascript -l JavaScript - "${TMP}" "${ARCH}" "${APPS}" <<'JXA'
function run(argv) {
  ObjC.import('Foundation');
  var dir = argv[0], arch = argv[1], apps = argv[2].split(/[\s,]+/).filter(String);
  var rels = [];
  for (var p = 1; p <= 3; p++) {
    var s = $.NSString.stringWithContentsOfFileEncodingError(dir + '/rel' + p + '.json', $.NSUTF8StringEncoding, null);
    if (s && !s.isNil()) { try { rels = rels.concat(JSON.parse(s.js)); } catch (e) {} }
  }
  var cat = {qelapp: ['qelapp-v', 'QELApp'], labcontrol: ['labcontrol-v', 'LabControl'],
             lablogviewer: ['lablogviewer-v', 'LabLogViewer'], netmeter: ['netmeter-v', 'QELNetMeter']};
  var cmp = function (a, b) { a = a.split('.').map(Number); b = b.split('.').map(Number);
    for (var i = 0; i < Math.max(a.length, b.length); i++) { var d = (a[i] || 0) - (b[i] || 0); if (d) return d; } return 0; };
  var out = [];
  apps.forEach(function (id) {
    var c = cat[id]; if (!c) return;
    var re = new RegExp('^' + c[1] + '_v[\\d.]+_macos-(' + arch + '|universal2?)\\.dmg$');
    var best = null, bv = null, asset = null;
    rels.forEach(function (r) {
      if (r.draft || r.prerelease || r.tag_name.indexOf(c[0]) !== 0) return;
      var v = r.tag_name.slice(c[0].length);
      if (!/^\d+(\.\d+)*$/.test(v)) return;
      var as = r.assets.filter(function (a) { return re.test(a.name); });
      as.sort(function (x, y) { return (x.name.indexOf(arch) >= 0 ? 0 : 1) - (y.name.indexOf(arch) >= 0 ? 0 : 1); });
      if (as.length && (bv === null || cmp(v, bv) > 0)) { best = r; bv = v; asset = as[0]; }
    });
    if (!asset) { out.push('missing|' + id); return; }
    var dg = String(asset.digest || '').replace(/^sha256:/, '');
    out.push([id, bv, asset.name, asset.size, dg, asset.browser_download_url].join('|'));
    if (id === 'lablogviewer') {
      var z = best.assets.filter(function (a) { return /^LabLogViewerPets_v[\d.]+\.zip$/.test(a.name); })[0];
      if (z) out.push(['pets', bv, z.name, z.size, String(z.digest || '').replace(/^sha256:/, ''), z.browser_download_url].join('|'));
    }
  });
  return out.join('\n');
}
JXA
)
  local n=0 app ver name size sha url mnt src dst PETS_LINE="" WANT
  while IFS='|' read -r app ver name size sha url; do
    case "${app}" in "") continue ;; missing) echo "（GitHub 上還沒有 ${ver} 的 Mac ${ARCH} 版）"; continue ;; esac
    if [ "${app}" = "pets" ]; then PETS_LINE="${ver}|${name}|${size}|${sha}|${url}"; continue; fi
    echo "⬇ ${name}（$(( size / 1000000 )) MB）"
    curl -fL --progress-bar "${url}" -o "${TMP}/${name}"
    if [ -n "${sha}" ]; then
      echo "${sha}  ${TMP}/${name}" | shasum -a 256 -c - >/dev/null || { echo "✖ ${name} 檢查碼不符"; exit 1; }
    fi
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
  [ "${n}" -gt 0 ] || { echo "✖ GitHub 上找不到這台 Mac（${ARCH}）可以裝的程式"; exit 1; }
  WANT="${QEL_PETS:-}"
  if [ -n "${PETS_LINE}" ] && [ -z "${WANT}" ] && (exec </dev/tty) 2>/dev/null; then
    IFS='|' read -r ver name size sha url <<< "${PETS_LINE}"
    printf "要下載讀檔程式的桌面寵物嗎？（約 %s MB，之後也能在讀檔程式的「設定 → 寵物」下載）[y/N] " "$(( size / 1000000 ))"
    read -r WANT </dev/tty || WANT=""
  fi
  case "${WANT}" in
    y|Y|yes|YES|1) install_pets "${TMP}" "${PETS_LINE}" ;;
    *) [ -z "${PETS_LINE}" ] || echo "（沒有下載桌面寵物：之後可以在讀檔程式的「設定 → 寵物」下載）" ;;
  esac
  echo "完成。之後程式都會自己收到更新（在實驗室外要開 VPN 才連得到平台）。"
}
install_pets() {
  local TMP="${1}" ver name size sha url PETS
  IFS='|' read -r ver name size sha url <<< "${2}"
  PETS="${HOME}/Library/Application Support/LabLogViewer/pets"
  echo "⬇ ${name}"
  curl -fL --progress-bar "${url}" -o "${TMP}/${name}"
  if [ -n "${sha}" ]; then
    echo "${sha}  ${TMP}/${name}" | shasum -a 256 -c - >/dev/null || { echo "✖ ${name} 檢查碼不符"; exit 1; }
  fi
  rm -rf "${PETS}.new"; mkdir -p "${PETS}.new"
  ditto -x -k "${TMP}/${name}" "${PETS}.new"
  rm -rf "${PETS}"; mv "${PETS}.new" "${PETS}"
  echo "✔ 桌面寵物（${ver}）→ ${PETS}"
}
main "$@"
