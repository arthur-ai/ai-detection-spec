# 162-windows-jcode-installer -- jcode (1jehuang/jcode) through its PowerShell installer,
# jcode.sh/install.ps1. PROBE: prints what it left.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$env:DO_NOT_TRACK = '1'
$env:JCODE_NO_TELEMETRY = '1'
$launcher = Join-Path $env:LOCALAPPDATA 'jcode\bin\jcode.exe'
$ps1 = Join-Path $env:RUNNER_TEMP 'jcode-install.ps1'
[void](Invoke-Retry 'the jcode installer' {
  (Get-Download 'https://jcode.sh/install.ps1' $ps1) -and
  (Invoke-Bounded 'the jcode installer' 10 'powershell.exe' @('-NoProfile', '-ExecutionPolicy', 'Bypass',
                                                              '-File', $ps1)) -and
  (Test-Path $launcher)
})
if (Test-Path $launcher) { Write-Host "  landed: $launcher" } else { Write-Host "WARN: no $launcher" }
Write-Host "--- PROBE:"
Get-ChildItem -Recurse -Depth 3 (Join-Path $env:LOCALAPPDATA 'jcode') -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $($_.FullName)" }
Get-ChildItem -Force $HOME -Directory | Where-Object { $_.Name -like '.*' } |
  ForEach-Object { Write-Host "      dot: $($_.FullName)" }
Get-ChildItem -Recurse -Depth 2 (Join-Path $HOME '.jcode') -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $($_.FullName)" }
Get-ChildItem (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs') -Recurse -Filter '*jcode*' -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      start: $($_.FullName)" }
Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue |
  Where-Object { ($_.GetValue('DisplayName') -match 'jcode') } |
  ForEach-Object { Write-Host "  uninstall: $($_.PSChildName) = $($_.GetValue('DisplayName'))" }
Get-Process | Where-Object { $_.Path -like '*jcode*' } | ForEach-Object { Write-Host "      proc: $($_.Path)" }
exit 0
