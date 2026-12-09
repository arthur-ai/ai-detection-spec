# PROBE ONLY, never merged: what OpenWorker, Capy and Qoder serve on Windows. Finds each
# installer, installs it silently by the installer type it finds, prints the Uninstall keys,
# directories and processes the install added, launches the app for a while and prints what
# it wrote. Every line is also joined into ::warning annotations. Exits 1 on purpose.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$script:log = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { Write-Host $s; $script:log.Add($s) }
function Emit {
  $n = 40
  for ($i = 0; $i -lt $script:log.Count -and $i -lt 360; $i += $n) {
    $part = $script:log.GetRange($i, [Math]::Min($n, $script:log.Count - $i)) | ForEach-Object {
      $l = $_; if ($l.Length -gt 320) { $l = $l.Substring(0, 320) }; $l.Replace('%', '%25') }
    Write-Host ("::warning title=probe Windows part " + ($i / $n + 1) + "::" + ($part -join '%0A'))
  }
}
$ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
function Get-Keys {
  $roots = @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
             'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
             'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')
  foreach ($r in $roots) { if (Test-Path $r) { Get-ChildItem $r | ForEach-Object { $_.PSPath } } }
}
function Get-Dirs {
  foreach ($d in @($env:LOCALAPPDATA, (Join-Path $env:LOCALAPPDATA 'Programs'), $env:APPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:USERPROFILE, (Join-Path $env:USERPROFILE '.local\bin'))) {
    if ($d -and (Test-Path $d)) { Get-ChildItem -Force $d -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName } }
  }
}

function Probe([string]$label, [string]$url) {
  Say "===== $label <- $url"
  if (-not $url) { Say "no url"; return }
  $keys0 = @(Get-Keys); $dirs0 = @(Get-Dirs); $proc0 = @(Get-Process | ForEach-Object { $_.Id })
  $f = Join-Path $env:RUNNER_TEMP ($label + '-download')
  $r = & curl.exe -sSL -A $ua --retry 2 --max-time 900 -o $f -w '%{http_code} %{url_effective}' $url 2>&1
  Say "GET -> $r"
  if (-not (Test-Path $f)) { return }
  $bytes = [IO.File]::ReadAllBytes($f)
  $kind = 'unknown'
  if ($bytes[0] -eq 0x4D -and $bytes[1] -eq 0x5A) { $kind = 'exe' }
  elseif ($bytes[0] -eq 0xD0 -and $bytes[1] -eq 0xCF) { $kind = 'msi' }
  elseif ($bytes[0] -eq 0x50 -and $bytes[1] -eq 0x4B) { $kind = 'zip' }
  Say ("size " + $bytes.Length + ", kind " + $kind)
  $sig = Get-AuthenticodeSignature $f
  Say ("signature: " + $sig.Status + " / " + $sig.SignerCertificate.Subject)
  $ascii = [Text.Encoding]::ASCII.GetString($bytes)
  $markers = @('Nullsoft', 'Inno Setup', 'Squirrel', 'electron-builder', 'WiX', 'Advanced Installer', 'Velopack', 'Tauri', 'NSIS') | Where-Object { $ascii.Contains($_) }
  Say ("installer markers: " + ($markers -join ', '))
  if ($kind -eq 'exe') {
    $exe = "$f.exe"; Copy-Item $f $exe -Force
    $a = @('/S')
    if ($markers -contains 'Inno Setup') { $a = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', '/MERGETASKS=!runcode') }
    elseif ($markers -contains 'Squirrel' -or $markers -contains 'Velopack') { $a = @('--silent') }
    Say ("installing with " + ($a -join ' ') + ": " + (Invoke-Bounded $label 10 $exe $a))
  } elseif ($kind -eq 'msi') {
    Say ("msiexec: " + (Invoke-Bounded $label 10 "$env:SystemRoot\System32\msiexec.exe" @('/i', $f, '/qn', '/norestart')))
  } elseif ($kind -eq 'zip') {
    $z = Join-Path $env:RUNNER_TEMP "$label-zip"; Expand-Archive $f $z -Force
    Say ("zip: " + ((Get-ChildItem -Recurse $z | Select-Object -First 20 | ForEach-Object { $_.FullName.Replace($z, '') }) -join ' '))
  }
  Start-Sleep -Seconds 10
  $launch = $null
  foreach ($k in (Get-Keys | Where-Object { $keys0 -notcontains $_ })) {
    $p = Get-ItemProperty $k
    Say ("uninstall key " + ($k -replace '^.*::', '') + " | " + $p.DisplayName + " | " + $p.Publisher + " | " + $p.DisplayVersion + " | loc=" + $p.InstallLocation + " | icon=" + $p.DisplayIcon)
    if ($p.DisplayIcon) { $c = ($p.DisplayIcon -split ',')[0].Trim('"'); if ($c -like '*.exe' -and (Test-Path $c)) { $launch = $c } }
  }
  foreach ($d in (Get-Dirs | Where-Object { $dirs0 -notcontains $_ })) { Say "new path $d" }
  foreach ($p in (Get-Process | Where-Object { $proc0 -notcontains $_.Id -and $_.Path })) { Say ("new process " + $p.Path) }
  if ($launch) {
    $dirs1 = @(Get-Dirs); $proc1 = @(Get-Process | ForEach-Object { $_.Id })
    Say "launching $launch for 45s"
    Start-Process $launch; Start-Sleep -Seconds 45
    foreach ($d in (Get-Dirs | Where-Object { $dirs1 -notcontains $_ })) { Say "after launch: new path $d" }
    foreach ($p in (Get-Process | Where-Object { $proc1 -notcontains $_.Id -and $_.Path })) { Say ("after launch: process " + $p.Path) }
    Get-Process | Where-Object { $proc0 -notcontains $_.Id -and $_.Path } | Stop-Process -Force -ErrorAction SilentlyContinue
  }
}

try {
  Say ("runner: " + [Environment]::OSVersion.VersionString)
  foreach ($q in 'openworker', 'capy', 'qoder') {
    try {
      $w = & winget search $q --accept-source-agreements 2>&1 | Select-Object -Last 5
      Say ("winget search ${q}: " + (($w | ForEach-Object { "$_".Trim() }) -join ' | '))
    } catch { Say "winget: not available ($_)" }
  }

  # OpenWorker: the latest release's Windows asset.
  $rel = & curl.exe -sSL --max-time 60 'https://api.github.com/repos/andrewyng/openworker/releases?per_page=4' | Out-String | ConvertFrom-Json
  $stable = @($rel | Where-Object { -not $_.prerelease })[0]
  Say ("openworker " + $stable.tag_name + ": " + (($stable.assets | ForEach-Object { $_.name }) -join ' '))
  $ow = @($stable.assets | Where-Object { $_.name -match '(?i)(win|setup).*\.(exe|msi)$' -or $_.name -match '(?i)\.(exe|msi)$' } | ForEach-Object { $_.browser_download_url })
  Say ("openworker windows assets: " + ($ow -join ' '))
  if ($ow.Count -gt 0) { Probe 'openworker' $ow[0] }

  # Capy: electron-builder's latest.yml.
  $yml = & curl.exe -sS --max-time 60 'https://downloads.capy.ai/stable/latest.yml' | Out-String
  Say ("capy latest.yml: " + ($yml -replace "`r?`n", ' '))
  $m = [regex]::Match($yml, '(?m)^path:\s*(\S+)')
  if ($m.Success) { Probe 'capy' ("https://downloads.capy.ai/stable/" + $m.Groups[1].Value) }

  # Qoder: whatever the download page links for Windows.
  $page = & curl.exe -sSL -A $ua --max-time 60 'https://qoder.com/download' | Out-String
  $links = @([regex]::Matches($page, 'https?://[^"''\s<>)\\]+\.(exe|msi)') | ForEach-Object { $_.Value } | Sort-Object -Unique)
  Say ("qoder page exe links: " + ($links -join ' '))
  $ql = @($links | Where-Object { $_ -match '(?i)x64|user|win' -and $_ -notmatch '(?i)arm64' })
  if ($ql.Count -eq 0) { $ql = $links }
  if ($ql.Count -gt 0) { Probe 'qoder' $ql[0] }

  Say ("home dot entries at end: " + ((Get-ChildItem -Force $env:USERPROFILE | Where-Object { $_.Name -like '.*' } | ForEach-Object { $_.Name }) -join ' '))
} catch {
  Say "probe error: $_"
} finally {
  Emit
}
exit 1
