# 105-windows-desktop-apps -- Claude Desktop, Cursor and Windsurf on Windows.
#
# Claude Desktop ships as a signed MSIX, which Server 2025 installs without the Store; its
# identity is the package family name. Cursor and Windsurf ship Inno Setup user installers,
# whose identity is the Uninstall key they write under HKEY_CURRENT_USER. Claude Desktop's
# browser bridge is proved in 104-windows-browser, which has the Chrome profile it needs.
#
# LAUNCHED: Cursor, because a running Cursor is what process_paths reads. Windsurf is
# installed only.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$dl = Join-Path $env:RUNNER_TEMP 'desktop'
New-Item -ItemType Directory -Force -Path $dl | Out-Null

$msix = Join-Path $dl 'claude.msix'
if (Get-Download 'https://claude.ai/api/desktop/win32/x64/msix/latest/redirect' $msix) {
  try { Add-AppxPackage -Path $msix } catch { Write-Host "WARN: Claude Desktop failed: $_" }
}
$cursor = Join-Path $dl 'cursor.exe'
if (Get-Download 'https://api2.cursor.sh/updates/download/golden/win32-x64-user/cursor/latest' $cursor) {
  [void](Install-Exe 'Cursor' $cursor $InnoSilent)
}
# Windsurf's update endpoint names the current user installer.
try {
  $ws = (Invoke-RestMethod 'https://windsurf-stable.codeium.com/api/update/win32-x64-user/stable/latest').url
  $windsurf = Join-Path $dl 'windsurf.exe'
  if (Get-Download $ws $windsurf) { [void](Install-Exe 'Windsurf' $windsurf $InnoSilent) }
} catch { Write-Host "WARN: Windsurf's update endpoint did not answer: $_" }

$exe = Join-Path $env:LOCALAPPDATA 'Programs\cursor\Cursor.exe'
if (Test-Path $exe) { Start-Process $exe }
Start-Sleep -Seconds 15

# PROBE, NOT FOR MAIN: print what each installer wrote, then exit 3 so nothing is asserted.
# The registry first, because it needs nothing else to work.
$roots = @(
  'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
  'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
  'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
)
foreach ($root in $roots) {
  Get-ChildItem $root -ErrorAction SilentlyContinue | ForEach-Object {
    $p = Get-ItemProperty $_.PSPath
    $hay = "$($_.PSChildName) $($p.DisplayName) $($p.Publisher) $($p.InstallLocation)"
    if ($_.PSChildName -like '*_is1' -or $hay -match 'grok|cursor|x\.ai|xai|anysphere') {
      $line = "root=$root key=$($_.PSChildName) DisplayName=[$($p.DisplayName)] " +
              "DisplayVersion=[$($p.DisplayVersion)] Publisher=[$($p.Publisher)] " +
              "InstallLocation=[$($p.InstallLocation)]"
      Write-Host "PROBE registry $line"
      Write-Host "::notice title=registry::$line"
    }
  }
}
Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs') -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "PROBE dir $($_.FullName)" }
Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\cursor') -Filter '*.exe' -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "PROBE exe $($_.Name) ProductName=[$($_.VersionInfo.ProductName)] ProductVersion=[$($_.VersionInfo.ProductVersion)]" }

# Then the rows as the query emits them.
try {
  $sql = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\osquery\dist\discovery-windows.sql')).Path
  $out = Join-Path $env:RUNNER_TEMP 'probe.json'
  $q = Start-Process -FilePath $env:OSQI -ArgumentList '--json' -RedirectStandardInput $sql `
         -RedirectStandardOutput $out -NoNewWindow -Wait -PassThru
  Write-Host "PROBE osqueryi exit $($q.ExitCode)"
  $rows = Get-Content -Raw -Encoding UTF8 $out | ConvertFrom-Json
  Write-Host "PROBE rows $($rows.Count)"
  foreach ($r in $rows) {
    $hay = "$($r.id) $($r.loc) $($r.extra)"
    $want = ($r.kind -eq 'uninstall' -and ($r.id -like '*_is1' -or $hay -match 'grok|cursor|x\.ai|xai|anysphere')) -or
            ($r.kind -ne 'uninstall' -and $hay -match 'grok|cursor')
    if ($want) {
      Write-Host "PROBE row kind=$($r.kind) id=[$($r.id)] ver=[$($r.ver)] loc=[$($r.loc)] extra=[$($r.extra)]"
    }
  }
} catch { Write-Host "PROBE osquery read failed: $_" }
exit 3
