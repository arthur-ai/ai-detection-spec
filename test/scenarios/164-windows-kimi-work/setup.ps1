# PROBE ONLY, never merged: what Moonshot's Kimi desktop app (Kimi Work) writes on Windows.
# Reads winget, kimi.com's download pages and the vendor's latest-windows redirect, installs
# the setup silently (/S), prints the Uninstall keys, directories and processes it added,
# launches the app once and prints what that wrote.
# Exits 1 on purpose: there is nothing to assert yet.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
function Say([string]$s) { Write-Host ('PROBE ' + $s) }
$ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
$work = Join-Path $env:RUNNER_TEMP 'kimiprobe'
New-Item -ItemType Directory -Force $work | Out-Null

function Get-Keys {
  foreach ($r in @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
                   'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
                   'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')) {
    if (Test-Path $r) { Get-ChildItem $r | ForEach-Object { $_.PSPath } }
  }
}
function Get-Dirs {
  foreach ($d in @($env:LOCALAPPDATA, (Join-Path $env:LOCALAPPDATA 'Programs'), $env:APPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:USERPROFILE, (Join-Path $env:USERPROFILE '.local\bin'))) {
    if ($d -and (Test-Path $d)) { Get-ChildItem -Force $d -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName } }
  }
}
function Get-Shortcuts {
  Get-ChildItem -Recurse -Filter '*.lnk' (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu'), (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu'), ([Environment]::GetFolderPath('Desktop')) -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
}
$state = @{}
function Snap { $state.uninst = @(Get-Keys); $state.dirs = @(Get-Dirs); $state.lnk = @(Get-Shortcuts)
  $state.appx = @(Get-AppxPackage | ForEach-Object { $_.PackageFullName }); $state.proc = @(Get-Process | ForEach-Object { $_.Id }) }
function Show-Added([string]$what) {
  Say ('== what ' + $what + ' added')
  foreach ($k in (Get-Keys | Where-Object { $state.uninst -notcontains $_ })) {
    $p = Get-ItemProperty $k
    Say ('  uninstall key ' + ($k -replace '^.*::', '') + ' | ' + $p.DisplayName + ' | ' + $p.Publisher + ' | ' + $p.DisplayVersion + ' | loc=' + $p.InstallLocation + ' | ' + $p.UninstallString)
  }
  foreach ($a in (Get-AppxPackage | Where-Object { $state.appx -notcontains $_.PackageFullName })) { Say ('  appx ' + $a.PackageFamilyName) }
  foreach ($d in (Get-Dirs | Where-Object { $state.dirs -notcontains $_ })) { Say ('  new path ' + $d) }
  foreach ($l in (Get-Shortcuts | Where-Object { $state.lnk -notcontains $_ })) { Say ('  shortcut ' + $l) }
  foreach ($p in (Get-Process | Where-Object { $state.proc -notcontains $_.Id -and $_.Path })) { Say ('  new process ' + $p.Path) }
}

try {
  Say ('runner: ' + [Environment]::OSVersion.VersionString)
  foreach ($q in @('Kimi', 'Moonshot')) {
    try {
      $w = & winget search $q --accept-source-agreements 2>&1 | Select-Object -Last 10
      Say ('winget search ' + $q + ': ' + (($w | ForEach-Object { "$_".Trim() }) -join ' | '))
    } catch { Say ('winget: ' + $_) }
  }
  $cands = @()
  foreach ($u in @('https://www.kimi.com/download', 'https://www.kimi.com/kimi-work', 'https://www.kimi.com/en/download')) {
    $f = Join-Path $work 'page.html'
    $code = & curl.exe -sSL -A $ua --max-time 60 -o $f -w '%{http_code}' $u 2>&1
    $links = @()
    if (Test-Path $f) { $links = @([regex]::Matches([IO.File]::ReadAllText($f), 'https?://[^"''\s<>)\\]+\.(exe|msi|msix|zip)') | ForEach-Object { $_.Value } | Sort-Object -Unique) }
    Say ('GET ' + $u + ' -> ' + $code + ' links: ' + ($links -join ' '))
    $cands += $links
  }
  foreach ($u in @('https://appsupport.moonshot.cn/api/app/pkg/latest/windows/download', 'https://appsupport.moonshot.cn/api/app/pkg/latest/win/download', 'https://appsupport.moonshot.cn/api/app/pkg/latest/win32/download')) {
    $r = & curl.exe -sS -A $ua --max-time 60 -o NUL -w '%{http_code} %{redirect_url}' $u 2>&1
    Say ('HEAD ' + $u + ' -> ' + $r)
    $parts = "$r".Split(' ')
    if ($parts.Count -ge 2 -and $parts[1] -match '^https?://') { $cands += $parts[1] }
  }
  $setup = $null
  foreach ($u in ($cands | Sort-Object -Unique)) {
    if ($u -notmatch '\.(exe|msi)$') { continue }
    $dest = Join-Path $work ('kimi-setup' + [IO.Path]::GetExtension($u))
    $r = & curl.exe -sSL -A $ua --retry 2 --max-time 900 -o $dest -w '%{http_code} %{size_download}' $u 2>&1
    Say ('GET ' + $u + ' -> ' + $r)
    if ((Test-Path $dest) -and (Get-Item $dest).Length -gt 1000000) { $setup = $dest; break }
  }
  if ($setup) {
    $sig = Get-AuthenticodeSignature $setup
    Say ('signature: ' + $sig.Status + ' / ' + $sig.SignerCertificate.Subject)
    $vi = (Get-Item $setup).VersionInfo
    Say ('version info: product=' + $vi.ProductName + ' company=' + $vi.CompanyName + ' version=' + $vi.ProductVersion + ' desc=' + $vi.FileDescription)
    Snap
    if ($setup -match '\.msi$') {
      Say ('msiexec: ' + (Invoke-Bounded 'the Kimi msi' 10 'msiexec.exe' @('/i', $setup, '/qn')))
    } else {
      Say ('setup /S: ' + (Invoke-Bounded 'the Kimi setup' 10 $setup @('/S')))
    }
    Start-Sleep -Seconds 10
    Show-Added 'the setup'
    $exe = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs'), $env:LOCALAPPDATA, $env:ProgramFiles -Recurse -Depth 2 -Filter '*.exe' -ErrorAction SilentlyContinue |
      Where-Object { $_.FullName -match 'kimi' -and $_.Name -notmatch '^(Uninstall|unins)' } | Select-Object -First 1
    if ($exe) {
      Say ('== launching ' + $exe.FullName + ' for 60s')
      Snap
      Start-Process $exe.FullName
      Start-Sleep -Seconds 60
      Show-Added 'the first launch'
      Get-ChildItem $HOME -Force -Filter '.kimi*' -ErrorAction SilentlyContinue | ForEach-Object {
        Say ('  ' + $_.FullName + ' holds ' + ((Get-ChildItem -Force $_.FullName -ErrorAction SilentlyContinue | Select-Object -First 15 | ForEach-Object Name) -join ' '))
      }
      Get-Process | Where-Object { $_.Path -like ($exe.DirectoryName + '\*') } | Stop-Process -Force -ErrorAction SilentlyContinue
    } else { Say 'no Kimi exe found after the setup' }
  } else { Say 'no setup downloaded' }
} catch {
  Say ('probe error: ' + $_)
}
exit 1
