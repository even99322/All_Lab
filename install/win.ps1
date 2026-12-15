# 量子工程平台 Windows 安裝（直接從 GitHub，不經過實驗室 NAS）：按 Win+R，貼上這一行按 Enter
#     powershell -c "[Net.ServicePointManager]::SecurityProtocol='Tls12';irm https://raw.githubusercontent.com/even99322/All_Lab/main/install/win.ps1|iex"
# 在實驗室外、沒開 VPN 也能裝；也不吃 NAS 的流量。列出程式讓你選（Enter = 平台、量測、讀檔），從 GitHub 發佈下載最新版、
# 檢查 sha256、安靜安裝。PowerShell 下載的檔案沒有「從網路下載」的標記，不會跳「不常下載」或「Windows 已保護您的電腦」。
# 不問直接裝：指令前面加 $env:QEL_APPS='qelapp,labcontrol';（代號見下面 $catalog）。
# 要能在 Windows 內建的 PowerShell 5.1 跑：不用 emoji、不用 exit（iex 裡 exit 會關掉視窗）。
& {
  $ErrorActionPreference = 'Stop'
  $ProgressPreference = 'SilentlyContinue'
  try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}
  $repo = if ($env:QEL_GITHUB_REPO) { $env:QEL_GITHUB_REPO } else { 'even99322/All_Lab' }
  $catalog = @(
    [pscustomobject]@{ id = 'qelapp'; name = '量子工程平台（桌面版）'; tag = 'qelapp-v'; file = '^QELApp_v[\d.]+_windows-setup\.exe$'; def = $true }
    [pscustomobject]@{ id = 'labcontrol'; name = '量測（Lab Control）'; tag = 'labcontrol-v'; file = '^LabControl_v[\d.]+_windows-setup\.exe$'; def = $true }
    [pscustomobject]@{ id = 'lablogviewer'; name = '讀檔（LabLogViewer）'; tag = 'lablogviewer-v'; file = '^LabLogViewer_v[\d.]+_windows-setup\.exe$'; def = $true }
    [pscustomobject]@{ id = 'hfss'; name = '模擬（HFSS 自動化工具，要 Ansys）'; tag = 'hfss-v'; file = '^HFSSTool_v[\d.]+_windows-setup\.exe$'; def = $false }
    [pscustomobject]@{ id = 'netmeter'; name = '流量監看（要管理員同意）'; tag = 'netmeter-v'; file = '^QELNetMeter_v[\d.]+_windows-setup\.exe$'; def = $false }
  )
  $pause = -not $env:QEL_NOPAUSE
  $tmp = Join-Path $env:TEMP ('qel-gh-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
  $hdr = @{ 'User-Agent' = 'QEL-installer'; 'Accept' = 'application/vnd.github+json' }
  if ($env:GITHUB_TOKEN) { $hdr['Authorization'] = 'Bearer ' + $env:GITHUB_TOKEN }
  try {
    Write-Host ''
    Write-Host '  量子工程平台  安裝 / 更新（從 GitHub）' -ForegroundColor Cyan
    Write-Host "  來源：https://github.com/$repo/releases"
    Write-Host ''
    $want = $null
    if ($env:QEL_APPS) { $want = @($env:QEL_APPS -split '[\s,]+' | Where-Object { $_ }) }
    $todo = @($catalog | Where-Object { -not $want -or $want -contains $_.id })
    if (-not $todo.Count) { throw ('沒有這些程式：' + $env:QEL_APPS + '（可以用：' + (($catalog | ForEach-Object { $_.id }) -join ', ') + '）') }
    # 每個程式最新的發佈（GitHub 發佈清單，新到舊；找不到就再翻一頁）
    $rows = @(); $pets = $null; $rels = @()
    for ($page = 1; $page -le 3; $page++) {
      # PowerShell 5.1 的 Invoke-RestMethod 把 JSON 陣列當成「一個」物件輸出：先存起來再用管線攤開
      $resp = Invoke-RestMethod -UseBasicParsing -Headers $hdr -Uri "https://api.github.com/repos/$repo/releases?per_page=100&page=$page"
      $got = @($resp | ForEach-Object { $_ })
      $rels += $got
      $missing = @($todo | Where-Object { $t = $_.tag; -not ($rels | Where-Object { $_.tag_name -like "$t*" }) })
      if (-not $missing.Count -or $got.Count -lt 100) { break }
    }
    foreach ($c in $todo) {
      $best = $null; $bv = $null
      foreach ($r in $rels) {
        if ($r.draft -or $r.prerelease -or -not $r.tag_name.StartsWith($c.tag)) { continue }
        $v = $null
        if (-not [version]::TryParse($r.tag_name.Substring($c.tag.Length), [ref]$v)) { continue }
        if (-not ($r.assets | Where-Object { $_.name -match $c.file })) { continue }
        if ($bv -eq $null -or $v -gt $bv) { $best = $r; $bv = $v }
      }
      if (-not $best) { Write-Host ('  （GitHub 上還沒有 {0} 的 Windows 安裝程式）' -f $c.name) -ForegroundColor DarkGray; continue }
      $a = $best.assets | Where-Object { $_.name -match $c.file } | Select-Object -First 1
      $rows += [pscustomobject]@{ app = $c.id; name = $c.name; ver = $bv.ToString(); file = $a.name; size = [double]$a.size
                                  url = $a.browser_download_url; sha = ([string]$a.digest -replace '^sha256:', ''); def = $c.def }
      if ($c.id -eq 'lablogviewer') {
        $z = $best.assets | Where-Object { $_.name -match '^LabLogViewerPets_v[\d.]+\.zip$' } | Select-Object -First 1
        if ($z) { $pets = [pscustomobject]@{ file = $z.name; size = [double]$z.size; url = $z.browser_download_url
                                             sha = ([string]$z.digest -replace '^sha256:', '') } }
      }
    }
    if (-not $rows.Count) { throw 'GitHub 上找不到可以裝的程式。' }
    $i = 0
    foreach ($r in $rows) { $i++; Write-Host ('  [{0}] {1}  {2}  ({3:N0} MB)' -f $i, $r.name, $r.ver, ($r.size / 1MB)) }
    Write-Host ''
    $sel = $rows
    if (-not $want) {
      $sel = @($rows | Where-Object { $_.def })
      $d = @(); $i = 0; foreach ($r in $rows) { $i++; if ($r.def) { $d += $i } }
      $a = Read-Host ('  要裝哪些？直接按 Enter = {0}；或輸入編號，例如 1,4' -f ($d -join ','))
      if ($a -and $a.Trim()) {
        $sel = @()
        foreach ($t in ($a -split '[\s,]+')) {
          $n = 0
          if ([int]::TryParse($t, [ref]$n) -and $n -ge 1 -and $n -le $rows.Count -and $sel -notcontains $rows[$n - 1]) { $sel += $rows[$n - 1] }
        }
      }
      if (-not $sel.Count) { throw '沒有選到程式。' }
    }
    New-Item -ItemType Directory -Path $tmp -Force | Out-Null
    foreach ($r in $sel) {
      $f = Join-Path $tmp $r.file
      Write-Host ('  下載 {0} {1}（{2:N0} MB）...' -f $r.name, $r.ver, ($r.size / 1MB))
      Invoke-WebRequest -UseBasicParsing -Uri $r.url -OutFile $f -Headers @{ 'User-Agent' = 'QEL-installer' }
      $h = (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower()
      if ($r.sha -and $h -ne $r.sha.ToLower()) { throw ('{0} 的檢查碼不符：下載不完整，請再試一次。' -f $r.file) }
      Write-Host ('  安裝 {0} ...' -f $r.name)
      $p = Start-Process -FilePath $f -ArgumentList '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS', '/SP-' -Wait -PassThru
      if ($p.ExitCode -ne 0) { throw ('{0} 安裝失敗（代碼 {1}）。' -f $r.name, $p.ExitCode) }
      Write-Host ('  完成：{0} {1}' -f $r.name, $r.ver) -ForegroundColor Green
    }
    if ($pets -and ($sel | Where-Object { $_.app -eq 'lablogviewer' })) {
      $yes = $env:QEL_PETS
      if (-not $yes -and -not $want) { $yes = Read-Host ('  要下載讀檔程式的桌面寵物嗎？（約 {0:N0} MB，之後也能在讀檔程式的「設定 → 寵物」下載）[y/N]' -f ($pets.size / 1MB)) }
      if ($yes -match '^(y|yes|1)$') {
        $z = Join-Path $tmp $pets.file
        Write-Host '  下載桌面寵物 ...'
        Invoke-WebRequest -UseBasicParsing -Uri $pets.url -OutFile $z -Headers @{ 'User-Agent' = 'QEL-installer' }
        if ($pets.sha -and (Get-FileHash -Algorithm SHA256 -LiteralPath $z).Hash.ToLower() -ne $pets.sha.ToLower()) { throw '桌面寵物的檢查碼不符。' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $d = Join-Path $env:LOCALAPPDATA 'LabLogViewer\pets'; $n = $d + '.new'
        New-Item -ItemType Directory -Path (Split-Path $d) -Force | Out-Null
        if (Test-Path -LiteralPath $n) { Remove-Item -LiteralPath $n -Recurse -Force }
        [IO.Compression.ZipFile]::ExtractToDirectory($z, $n)
        if (Test-Path -LiteralPath $d) { Remove-Item -LiteralPath $d -Recurse -Force }
        Move-Item -LiteralPath $n -Destination $d
        Write-Host '  完成：桌面寵物' -ForegroundColor Green
      }
    }
    Write-Host ''
    Write-Host '  全部裝好了：從開始功能表或桌面打開。之後程式會自己收到更新（在實驗室外要開 VPN 才連得到平台）。' -ForegroundColor Green
  } catch {
    Write-Host ''
    Write-Host ('  安裝沒有完成：' + $_.Exception.Message) -ForegroundColor Red
  } finally {
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
  }
  if ($pause) { Write-Host ''; Read-Host '  按 Enter 關閉' | Out-Null }
}
