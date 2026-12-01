# PROBE for 126-windows-antigravity-cli: what Google's Windows installers for the Antigravity
# CLI write. Logs everything; the final scenario is written from this run.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$keys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$hklm = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
function Show-State([string]$Tag) {
  Write-Host "=== state after $Tag ==="
  foreach ($d in (Join-Path $env:LOCALAPPDATA 'agy'), (Join-Path $env:LOCALAPPDATA 'Antigravity'),
                 (Join-Path $env:LOCALAPPDATA 'Programs\Antigravity'), (Join-Path $env:LOCALAPPDATA 'Google'),
                 (Join-Path $HOME '.local\bin'), (Join-Path $HOME '.antigravity'), (Join-Path $HOME '.agy'),
                 (Join-Path $HOME '.gemini'), (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'),
                 (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages')) {
    if (Test-Path $d) {
      Get-ChildItem $d -Recurse -Depth 3 -ErrorAction SilentlyContinue |
        Select-Object -First 60 | ForEach-Object { Write-Host "  landed: $($_.FullName) $($_.Length)" }
    } else { Write-Host "  absent: $d" }
  }
  foreach ($k in $keys, $hklm) {
    Get-ChildItem $k -ErrorAction SilentlyContinue |
      Where-Object { ($_.PSChildName + ' ' + $_.GetValue('DisplayName')) -match 'agy|ntigravity|Google' } |
      ForEach-Object { Write-Host "  uninstall: $k\$($_.PSChildName) = $($_.GetValue('DisplayName')) $($_.GetValue('DisplayVersion')) loc=$($_.GetValue('InstallLocation'))" }
  }
  Get-ChildItem $env:LOCALAPPDATA -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -gt (Get-Date).AddMinutes(-30) } |
    ForEach-Object { Write-Host "  recent LOCALAPPDATA dir: $($_.FullName)" }
  & $env:OSQI --json "SELECT path, size FROM file WHERE path LIKE '$HOME\AppData\Local\agy\bin\%' OR path LIKE '$HOME\.local\bin\%'"
}

$ps1 = Join-Path $env:RUNNER_TEMP 'agy-install.ps1'
if (Get-Download 'https://antigravity.google/cli/install.ps1' $ps1) {
  Write-Host '=== install.ps1 (head) ==='
  Get-Content $ps1 -TotalCount 200 | ForEach-Object { Write-Host "  | $_" }
  [void](Invoke-Bounded 'the Antigravity CLI installer' 15 'powershell.exe' @('-NoProfile',
         '-ExecutionPolicy', 'Bypass', '-File', $ps1))
} else { Write-Host 'WARN: install.ps1 did not download' }
Show-State 'install.ps1'
$agy = Join-Path $env:LOCALAPPDATA 'agy\bin\agy.exe'
if (Test-Path $agy) { [void](Invoke-Bounded 'agy --version' 2 $agy @('--version')) }

$wg = Get-Command winget.exe -ErrorAction SilentlyContinue
if ($wg) {
  [void](Invoke-Bounded 'winget show' 5 $wg.Source @('show', '--id', 'Google.AntigravityCLI',
         '--exact', '--source', 'winget', '--accept-source-agreements', '--disable-interactivity'))
  [void](Invoke-Bounded 'winget search agy' 5 $wg.Source @('search', 'Antigravity', '--source', 'winget',
         '--accept-source-agreements', '--disable-interactivity'))
  [void](Invoke-Bounded 'winget install' 10 $wg.Source @('install', '--id', 'Google.AntigravityCLI',
         '--exact', '--source', 'winget', '--accept-package-agreements', '--accept-source-agreements',
         '--disable-interactivity'))
  Show-State 'winget'
} else { Write-Host 'WARN: no winget.exe on this runner' }
exit 0
