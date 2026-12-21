# 164-windows-kimi-desktop -- Moonshot's Kimi desktop app, which carries Kimi Work, on
# Windows, installed and run once. Read off probe run 50871740595 on windows-2025 on
# 2026-12-21: 3.2.35.
#
# The vendor's latest setup, which appsupport.moonshot.cn redirects to (kimi_<version>.exe on
# kimi-img.moonshot.cn), followed at run time rather than typed, so a new release is a new
# version and not a 404. An electron-builder NSIS setup: silent (/S), per user to
# %LOCALAPPDATA%\Programs\Kimi, with its Uninstall key under HKCU. Launched, because the app
# writes ~\.kimi-work when it first starts; then stopped. About 440MB.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\01d4acb0-867c-5bbe-9589-216e6e9d5452'
$setup = Join-Path $env:RUNNER_TEMP 'kimi-setup.exe'
# An attempt counts only if it left its key; 84 says why.
[void](Invoke-Retry 'the Kimi setup' {
  (Get-Download 'https://appsupport.moonshot.cn/api/app/pkg/latest/windows/download' $setup) -and
  (Invoke-Bounded 'the Kimi setup' 10 $setup @('/S')) -and
  (Test-Path $key)
})

$dir = Join-Path $env:LOCALAPPDATA 'Programs\Kimi'
$app = Join-Path $dir 'Kimi.exe'
if (Test-Path $app) {
  Start-Process $app
  # Waited for, rather than slept: the probe saw the directory within 60 seconds.
  $deadline = (Get-Date).AddSeconds(120)
  while (-not (Test-Path "$HOME\.kimi-work") -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
  # Left running for the scan, because process_paths reads the running Kimi.exe.
} else {
  Write-Host "WARN: the setup left no $app"
}

# For the log.
if (Test-Path $key) { $i = Get-ItemProperty $key; Write-Host "  uninstall: $($i.DisplayName) $($i.DisplayVersion)" }
else { Write-Host "WARN: no $key" }
if (Test-Path "$HOME\.kimi-work") { Write-Host "  landed: $HOME\.kimi-work" } else { Write-Host "WARN: no $HOME\.kimi-work" }
exit 0
