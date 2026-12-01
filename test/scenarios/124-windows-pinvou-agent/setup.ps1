# 124-windows-pinvou-agent -- Pinvou Agent on Windows through its release's NSIS setup,
# installed and run once. Read off probe run 46485669897 on windows-2025.
#
# The setup, silent (/S), installs per machine to C:\Program Files\pinvou3 and writes the key
# `pinvou3` under HKLM. Launched, because the app writes ~\.pinvou3 when it first starts,
# before any sign-in; then stopped. The version comes from the latest release's redirect,
# for 27's reason.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$latest = (& curl.exe --retry 3 -fsS -o (Join-Path $env:RUNNER_TEMP 'pinvou-latest.html') `
  -w '%{redirect_url}' 'https://github.com/Pinvou/pinvou-agent/releases/latest') -join ''
if ($latest -notmatch '/releases/tag/v([A-Za-z0-9._-]+)$') {
  Write-Host "FAIL: the latest Pinvou Agent release did not resolve ('$latest')"; exit 1
}
$v = $Matches[1]
$key = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\pinvou3'
$setup = Join-Path $env:RUNNER_TEMP 'pinvou-agent-setup.exe'
# An attempt counts only if it left its key; 84 says why.
[void](Invoke-Retry 'the Pinvou Agent setup' {
  (Get-Download "https://github.com/Pinvou/pinvou-agent/releases/download/v$v/pinvou-agent_$v-windows-x64-setup.exe" $setup) -and
  (Invoke-Bounded 'the Pinvou Agent setup' 10 $setup @('/S')) -and
  (Test-Path $key)
})

$app = Join-Path $env:ProgramFiles 'pinvou3\pinvou3-tauri.exe'
if (Test-Path $app) {
  Start-Process $app
  # Waited for, rather than slept: the probe saw the directory within 45 seconds.
  $deadline = (Get-Date).AddSeconds(90)
  while (-not (Test-Path "$HOME\.pinvou3") -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
  Get-Process | Where-Object { $_.Path -like "$env:ProgramFiles\pinvou3\*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
} else {
  Write-Host "WARN: the setup left no $app"
}

# For the log.
if (Test-Path $key) { $i = Get-ItemProperty $key; Write-Host "  uninstall: pinvou3 = $($i.DisplayName) $($i.DisplayVersion)" }
else { Write-Host "WARN: no $key" }
if (Test-Path "$HOME\.pinvou3") { Write-Host "  landed: $HOME\.pinvou3" } else { Write-Host "WARN: no $HOME\.pinvou3" }
exit 0
