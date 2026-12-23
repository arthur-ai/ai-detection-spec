# 160-windows-lumo-code -- Lumo Code, Proton's terminal coding agent, through its Windows
# installer, lumo.protondownload.com/code/latest/install.ps1, and not run. Read off probe run
# 50871806284 on windows-2025 on 2026-12-21: 0.6.10, one file,
# %LOCALAPPDATA%\Programs\lumo\lumo.exe, that folder added to the user PATH, and no
# Uninstall key. `lumo -p hi` without a sign-in stopped at the missing account and wrote
# nothing, so running it here would add no witness.
#
# Run as its own process, for 110's reason: a script that ends in `exit` would end this one.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$ps1 = Join-Path $env:RUNNER_TEMP 'lumo-install.ps1'
$exe = Join-Path $env:LOCALAPPDATA 'Programs\lumo\lumo.exe'
# An attempt counts only if it left lumo.exe, and is retried, as 120's are: a CDN can reset a
# transfer mid-download.
[void](Invoke-Retry 'the Lumo Code installer' {
  (Get-Download 'https://lumo.protondownload.com/code/latest/install.ps1' $ps1) -and
  (Invoke-Bounded 'the Lumo Code installer' 10 'powershell.exe' @('-NoProfile', '-ExecutionPolicy',
                                                                  'Bypass', '-File', $ps1)) -and
  (Test-Path $exe)
})
if (Test-Path $exe) {
  [void](Invoke-Try 'lumo --version' $exe @('--version'))
  Write-Host "--- lumo: $(& $exe --version 2>&1 | Select-Object -First 1)"
} else {
  Write-Host "WARN: no $exe; the assertion names Lumo Code as missing"
}
exit 0
