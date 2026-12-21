# 162-windows-jcode-installer -- jcode (1jehuang/jcode) through its PowerShell installer,
# jcode.sh/install.ps1, run as a file and not followed by a run. Read off probe run
# 50871615909 on windows-2025 on 2026-12-21: v1.11.7, which downloads
# jcode-windows-x86_64.exe, checks it against the release's SHA256SUMS, keeps each release
# under %LOCALAPPDATA%\jcode\builds\ and copies the stable one to the launcher,
# %LOCALAPPDATA%\jcode\bin\jcode.exe. That launcher is the only witness: the installer also
# writes ~\.jcode, which is not a value (the catalog entry says why). No Uninstall key, and
# the hotkey and Alacritty setup are opt-in, so neither ran.
#
# DO_NOT_TRACK and JCODE_NO_TELEMETRY: 161 says why. As its own process, for 110's reason.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$env:DO_NOT_TRACK = '1'
$env:JCODE_NO_TELEMETRY = '1'
$launcher = Join-Path $env:LOCALAPPDATA 'jcode\bin\jcode.exe'
$ps1 = Join-Path $env:RUNNER_TEMP 'jcode-install.ps1'
# An attempt counts only if it left the launcher, as 120's do.
[void](Invoke-Retry 'the jcode installer' {
  (Get-Download 'https://jcode.sh/install.ps1' $ps1) -and
  (Invoke-Bounded 'the jcode installer' 10 'powershell.exe' @('-NoProfile', '-ExecutionPolicy', 'Bypass',
                                                              '-File', $ps1)) -and
  (Test-Path $launcher)
})
foreach ($f in $launcher, (Join-Path $HOME '.jcode')) {
  if (Test-Path $f) { Write-Host "  landed: $f" } else { Write-Host "WARN: no $f" }
}
exit 0
