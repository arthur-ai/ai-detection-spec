# 154-windows-cowagent -- CowAgent's desktop app on Windows, installed and not run.
#
# The 2.3.1 GitHub release's electron-builder NSIS setup, silent and per user (/S
# /currentuser), which installs under %LOCALAPPDATA%\Programs\CowAgent and writes an HKCU
# Uninstall key named for the UUIDv5 of the app's id. Pinned, so a new release cannot move
# the value under the run.
#
# BOUNDED, NOT Install-Exe, for the reason 111's header gives: Start-Process -Wait waits for
# every process an installer starts.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$root = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$key = "$root\777f4b22-cd2b-5e44-9194-a7a5e8532d54"
$setup = Join-Path $env:RUNNER_TEMP 'CowAgent-Setup-2.3.1-x64.exe'
# An attempt counts only if it left its key; 84 says why.
[void](Invoke-Retry 'the CowAgent setup' {
  (Get-Download 'https://github.com/zhayujie/CowAgent/releases/download/2.3.1/CowAgent-Setup-2.3.1-x64.exe' $setup) -and
  (Invoke-Bounded 'the CowAgent setup' 15 $setup @('/S', '/currentuser')) -and
  (Test-Path $key)
})

# For the log: every per-user key whose DisplayName names CowAgent, so a key under another
# name is read here rather than guessed at.
Get-ChildItem $root -ErrorAction SilentlyContinue | ForEach-Object {
  $i = Get-ItemProperty $_.PSPath
  if ("$($i.DisplayName)" -like 'CowAgent*') {
    Write-Host "  uninstall: $($_.PSChildName) = $($i.DisplayName) $($i.DisplayVersion), $($i.Publisher), $($i.InstallLocation)"
  }
}
if (-not (Test-Path $key)) { Write-Host "WARN: no $key" }
exit 0
