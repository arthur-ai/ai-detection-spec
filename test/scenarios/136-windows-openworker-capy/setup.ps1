# 136-windows-openworker-capy -- OpenWorker and Capy on Windows through their NSIS setups.
# Read off probe run 48375103651 on windows-2025 on 2026-12-09, OpenWorker 0.3.1 and Capy
# 0.11.1.
#
# OpenWorker: the latest release's OpenWorker-windows-setup.exe, an unversioned asset name, so
# the latest/download redirect keeps the scenario on the current build. Silent (/S), it
# installs per user to %LOCALAPPDATA%\OpenWorker and writes the key `OpenWorker` under HKCU.
# Not launched: its first start opened a browser in the probe, and nothing it wrote is a value.
#
# Capy: the setup its electron-builder feed, latest.yml, names, silent. It writes the per-user
# key electron-builder derives from the bundle id, and the app writes ~\.capy when it first
# starts, before any sign-in, so it is launched, waited for and stopped.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$uninstall = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'

$owKey = "$uninstall\OpenWorker"
$owSetup = Join-Path $env:RUNNER_TEMP 'openworker-setup.exe'
# An attempt counts only if it left its key; 84 says why.
[void](Invoke-Retry 'the OpenWorker setup' {
  (Get-Download 'https://github.com/andrewyng/openworker/releases/latest/download/OpenWorker-windows-setup.exe' $owSetup) -and
  (Invoke-Bounded 'the OpenWorker setup' 10 $owSetup @('/S')) -and
  (Test-Path $owKey)
})

$yml = (& curl.exe --retry 3 -fsS 'https://downloads.capy.ai/stable/latest.yml') -join "`n"
if ($yml -notmatch '(?m)^path:\s*(Capy-[A-Za-z0-9._-]+\.exe)\s*$') {
  Write-Host "FAIL: Capy's latest.yml named no setup"; exit 1
}
$capyName = $Matches[1]
$capyKey = "$uninstall\d89e4b24-4483-56ca-99a8-66fce4abd5aa"
$capySetup = Join-Path $env:RUNNER_TEMP 'capy-setup.exe'
[void](Invoke-Retry 'the Capy setup' {
  (Get-Download "https://downloads.capy.ai/stable/$capyName" $capySetup) -and
  (Invoke-Bounded 'the Capy setup' 10 $capySetup @('/S')) -and
  (Test-Path $capyKey)
})

$app = Join-Path $env:LOCALAPPDATA 'Programs\Capy\Capy.exe'
if (Test-Path $app) {
  Start-Process $app
  # Waited for, rather than slept: the probe saw the directory within 45 seconds.
  $deadline = (Get-Date).AddSeconds(90)
  while (-not (Test-Path "$HOME\.capy") -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
  Get-Process | Where-Object { $_.Path -like "$env:LOCALAPPDATA\Programs\Capy\*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
} else {
  Write-Host "WARN: the Capy setup left no $app"
}

# For the log.
foreach ($k in $owKey, $capyKey) {
  if (Test-Path $k) { $i = Get-ItemProperty $k; Write-Host "  uninstall: $(Split-Path $k -Leaf) = $($i.DisplayName) $($i.DisplayVersion)" }
  else { Write-Host "WARN: no $k" }
}
if (Test-Path "$HOME\.capy") { Write-Host "  landed: $HOME\.capy" } else { Write-Host "WARN: no $HOME\.capy" }
exit 0
