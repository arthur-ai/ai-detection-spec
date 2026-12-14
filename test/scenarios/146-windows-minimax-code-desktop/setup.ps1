# PROBE ONLY, never merged: what MiniMax Code's desktop app for Windows writes. Reads winget's
# manifest and the electron-builder feed latest.yml, installs the setup silently (/S), prints
# the Uninstall keys, directories and processes it added, launches the app once, then runs
# MiniMax's install.ps1 with Windows' own tar first on PATH and prints what that added.
# Exits 1 on purpose: there is nothing to assert yet.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
function Say([string]$s) { Write-Host ('PROBE ' + $s) }
$ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
$base = 'https://file.cdn.minimax.io/public/minimax-agent-prod/release'
$work = Join-Path $env:RUNNER_TEMP 'mmprobe'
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
  $state.appx = @(Get-AppxPackage | ForEach-Object { $_.PackageFullName }); $state.proc = @(Get-Process | ForEach-Object { $_.Id })
  $state.path = [Environment]::GetEnvironmentVariable('Path', 'User') }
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
  $np = [Environment]::GetEnvironmentVariable('Path', 'User')
  if ($np -ne $state.path) { Say ('  user Path now ' + $np) }
}

try {
  Say ('runner: ' + [Environment]::OSVersion.VersionString)
  try {
    & winget search MiniMax --accept-source-agreements 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -match 'MiniMax' } | ForEach-Object { Say ('  winget search ' + $_) }
    & winget show --id MiniMax.MiniMaxCode.CN --exact 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ -match 'Installer|Product|Version|Found|No package' } | ForEach-Object { Say ('  winget show CN ' + $_) }
    $s = & winget show --id MiniMax.MiniMaxCode --exact --accept-source-agreements 2>&1
    $s | ForEach-Object { "$_".Trim() } | Where-Object { $_ } | ForEach-Object { Say ('  winget show ' + $_) }
  } catch { Say ('winget: ' + $_) }

  foreach ($feed in @('latest.yml', 'latest-mac.yml')) {
    $f = Join-Path $work $feed
    $code = & curl.exe -sSL -A $ua --max-time 60 -o $f -w '%{http_code}' ($base + '/' + $feed) 2>&1
    Say ('== ' + $feed + ' -> ' + $code)
    if (Test-Path $f) { Get-Content $f -TotalCount 30 | ForEach-Object { Say ('  ' + $_) } }
  }
  $urls = @()
  $yml = Join-Path $work 'latest.yml'
  if (Test-Path $yml) {
    $urls = @(Get-Content $yml | Where-Object { $_ -match '^\s*-?\s*url:' } | ForEach-Object { ($_ -replace '^.*url:\s*', '').Trim().Trim("'").Trim('"') } | Sort-Object -Unique)
  }
  Say ('feed files: ' + ($urls -join ' ; '))
  $setup = Join-Path $work 'minimax-setup.exe'
  $got = $false
  foreach ($u in $urls) {
    if ($u -notmatch '-x64\.exe$') { continue }
    $full = $u; if ($u -notmatch '^https?://') { $full = $base + '/' + ($u -replace ' ', '%20') }
    $r = & curl.exe -sSL -A $ua --retry 2 --max-time 900 -o $setup -w '%{http_code} %{size_download}' $full 2>&1
    Say ('GET ' + $full + ' -> ' + $r)
    if ((Test-Path $setup) -and (Get-Item $setup).Length -gt 1000000) { $got = $true; break }
  }
  if ($got) {
    $sig = Get-AuthenticodeSignature $setup
    Say ('signature: ' + $sig.Status + ' / ' + $sig.SignerCertificate.Subject)
    $vi = (Get-Item $setup).VersionInfo
    Say ('version info: product=' + $vi.ProductName + ' company=' + $vi.CompanyName + ' version=' + $vi.ProductVersion)
    Snap
    Say ('setup /S: ' + (Invoke-Bounded 'the MiniMax Code setup' 10 $setup @('/S')))
    Start-Sleep -Seconds 10
    Show-Added 'the setup'
    $exe = Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs'), $env:ProgramFiles -Recurse -Depth 2 -Filter '*.exe' -ErrorAction SilentlyContinue |
      Where-Object { $_.FullName -match 'mini' -and $_.Name -notmatch '^Uninstall' } | Select-Object -First 1
    if ($exe) {
      Say ('== launching ' + $exe.FullName + ' for 45s')
      Snap
      Start-Process $exe.FullName
      Start-Sleep -Seconds 45
      Show-Added 'the first launch'
      Get-ChildItem $HOME -Force -Filter '.minimax*' -ErrorAction SilentlyContinue | ForEach-Object {
        Say ('  ' + $_.FullName + ' holds ' + ((Get-ChildItem -Force $_.FullName -ErrorAction SilentlyContinue | Select-Object -First 15 | ForEach-Object Name) -join ' '))
      }
      foreach ($pass in 1, 2) {
        Get-Process | Where-Object { $_.Path -like ($exe.DirectoryName + '\*') } | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 5
      }
    } else { Say 'no app exe found after the setup' }
  } else { Say 'no setup downloaded' }

  Say '== install.ps1 with System32 tar first on PATH'
  $ps1 = Join-Path $work 'mm-install.ps1'
  if (Get-Download 'https://filecdn.minimax.chat/public/install.ps1' $ps1) {
    Snap
    $env:Path = (Join-Path $env:SystemRoot 'System32') + ';' + $env:Path
    Say ('tar is ' + (Get-Command tar.exe).Source)
    $out = & powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ('$env:Path = ''' + (Join-Path $env:SystemRoot 'System32') + ';'' + $env:Path; irm https://filecdn.minimax.chat/public/install.ps1 | iex') *>&1 | Out-String
    Say ('irm|iex exit ' + $LASTEXITCODE + '; tail ' + ((($out -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -Last 12) -join ' | '))
    Show-Added 'install.ps1'
    Say ('tree ' + ((Get-ChildItem (Join-Path $HOME '.minimax-code') -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object -First 30 | ForEach-Object FullName) -join ' ; '))
  } else { Say 'install.ps1 did not download' }
} catch {
  Say ('probe error: ' + $_)
}
exit 1
