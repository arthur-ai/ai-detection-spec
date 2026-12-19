# 146-windows-minimax-code-desktop -- MiniMax Code's desktop app on Windows, installed and
# not launched.
#
# The x64 NSIS setup its electron-builder feed names,
# file.cdn.minimax.io/public/minimax-agent-prod/release/latest.yml, the file winget's
# MiniMax.MiniMaxCode points at. The feed is read at run time. Read off probe run
# 49363220424 on windows-2025 on 2026-12-14: 3.1.26, silent (/S), per user to
# %LOCALAPPDATA%\Programs\MiniMax Code, with its Uninstall key under HKCU (DisplayName
# "MiniMax Code 3.1.26", publisher "MiniMax").
#
# NOT LAUNCHED: the first launch writes ~\.minimax, ~\.mavis and %APPDATA%\MiniMax Agent
# (the probe), so the key stays the only witness. BOUNDED, NOT Install-Exe, for the reason
# 111's header gives.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$base = 'https://file.cdn.minimax.io/public/minimax-agent-prod/release'
$feed = Join-Path $env:RUNNER_TEMP 'minimax-latest.yml'
$name = ''
if (Get-Download ($base + '/latest.yml') $feed) {
  $m = Get-Content $feed | Where-Object { $_ -match 'url:.*-x64\.exe' } | Select-Object -First 1
  if ($m) { $name = ($m -replace '^.*url:\s*', '').Trim().Trim("'").Trim('"') }
}
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\c3ad25b6-f8e2-5011-aa9b-70457ab9e042'
$exe = Join-Path $env:RUNNER_TEMP 'MiniMax-Code-Setup.exe'
if (-not $name) {
  Write-Host "WARN: latest.yml named no x64 setup, so MiniMax Code was not installed"
} else {
  # An attempt counts only if it left its key; 84 says why.
  [void](Invoke-Retry 'the MiniMax Code setup' {
    (Get-Download ($base + '/' + ($name -replace ' ', '%20')) $exe) -and
    (Invoke-Bounded 'the MiniMax Code setup' 10 $exe @('/S')) -and
    (Test-Path $key)
  })
}

# For the log.
if (Test-Path $key) { $i = Get-ItemProperty $key; Write-Host ('  uninstall: ' + $i.DisplayName + ' / ' + $i.Publisher) }
else { Write-Host ('WARN: no ' + $key) }
exit 0
