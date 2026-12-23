# 151-windows-nanobot-installer -- nanobot (HKUDS) through its PowerShell installer,
# raw.githubusercontent.com/HKUDS/nanobot/main/scripts/install.ps1, then `nanobot onboard`.
#
# Downloaded and run with -File rather than `irm | iex`, as 107's is, so its exit is read.
# With no uv or pipx install of nanobot-ai present it makes a venv at ~\.nanobot\venv,
# pip-installs nanobot-ai into it with the runner's Python and writes ~\.local\bin\nanobot.cmd.
# NANOBOT_SKIP_WIZARD=1 skips the wizard; `nanobot onboard` is the non-interactive setup.
#
# HOME IS REMOVED FIRST. install.ps1 prefers $env:HOME to USERPROFILE, a stock Windows session
# has no HOME, and the job's Git Bash exports one.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

Remove-Item Env:\HOME -ErrorAction SilentlyContinue
$env:NANOBOT_SKIP_WIZARD = '1'
$ps1 = Join-Path $env:RUNNER_TEMP 'nanobot-install.ps1'
if (-not (Get-Download 'https://raw.githubusercontent.com/HKUDS/nanobot/main/scripts/install.ps1' $ps1)) {
  Write-Host 'FAIL: the nanobot installer did not download'
  exit 1
}
$home_ = $env:USERPROFILE
$python = Join-Path $home_ '.nanobot\venv\Scripts\python.exe'
# RUNNING OUT EXITS 1: the installer writes ~\.nanobot\venv's selection record before pip
# runs, so a failed run leaves this scenario's only witness.
$ok = Invoke-Retry 'the nanobot installer' {
  (Invoke-Bounded 'the nanobot installer' 15 'powershell.exe' @('-NoProfile',
     '-ExecutionPolicy', 'Bypass', '-File', $ps1)) -and (Test-Path $python)
}
if (-not $ok) {
  Write-Host "FAIL: nanobot did not install; no $python"
  exit 1
}
$cmd = Join-Path $home_ '.local\bin\nanobot.cmd'
[void](Invoke-Try 'nanobot --version' $python @('-I', '-m', 'nanobot', '--version'))
[void](Invoke-Bounded 'nanobot onboard' 2 $python @('-I', '-m', 'nanobot', 'onboard'))
Write-Host "--- what ~\.nanobot holds:"
Get-ChildItem (Join-Path $home_ '.nanobot') -Name -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $_" }
Write-Host "--- the launcher: $(Test-Path $cmd) $cmd"
# What the query will read, as osquery spells it.
& $env:OSQI --json "SELECT path FROM file WHERE path LIKE '$home_\.nanobot%'"
exit 0
