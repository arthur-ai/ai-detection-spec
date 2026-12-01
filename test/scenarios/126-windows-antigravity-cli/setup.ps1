# 126-windows-antigravity-cli -- the Antigravity CLI, `agy`, through Google's two Windows
# routes, installed and not run. Read off probe run 46563319771 on windows-2025.
#
#   install.ps1   antigravity.google/cli/install.ps1, run with -File: copies agy.exe to
#                 %LOCALAPPDATA%\agy\bin\, read by filesystem-windows.sql
#   winget        Google.AntigravityCLI, a portable package: an Uninstall key named for the
#                 package and its source, and files where no query reads
#
# The two share this host because each leaves a witness the other does not, which
# expected.json holds separately; 121 shares one host the same way.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$keys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$agy = Join-Path $env:LOCALAPPDATA 'agy\bin\agy.exe'
# An attempt counts only if it left its binary. The script runs as its own process, so an
# `exit` in it cannot end this one.
$ps1 = Join-Path $env:RUNNER_TEMP 'agy-install.ps1'
[void](Invoke-Retry 'the Antigravity CLI installer' {
  (Get-Download 'https://antigravity.google/cli/install.ps1' $ps1) -and
  (Invoke-Bounded 'the Antigravity CLI installer' 15 'powershell.exe' @('-NoProfile',
   '-ExecutionPolicy', 'Bypass', '-File', $ps1)) -and
  (Test-Path $agy)
})

# By the key and not winget's exit code: a second attempt at an installed package exits
# non-zero. Without winget this WARNs, and the assertion names the missing key.
$wg = Get-Command winget.exe -ErrorAction SilentlyContinue
if ($wg) {
  [void](Invoke-Retry 'winget install Google.AntigravityCLI' {
    [void](Invoke-Bounded 'winget install Google.AntigravityCLI' 10 $wg.Source @('install',
           '--id', 'Google.AntigravityCLI', '--exact', '--source', 'winget',
           '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity'))
    Test-Path (Join-Path $keys 'Google.AntigravityCLI_Microsoft.Winget.Source_8wekyb3d8bbwe')
  })
} else { Write-Host 'WARN: no winget.exe on this runner' }

# For the log: the binary the enumeration reads, and winget's key.
if (Test-Path $agy) { Write-Host "  landed: $agy $((Get-Item $agy).Length)" } else { Write-Host "WARN: no $agy" }
Get-ChildItem $keys | Where-Object { ($_.GetValue('DisplayName') -match 'Antigravity') } |
  ForEach-Object { Write-Host "  uninstall: $($_.PSChildName) = $($_.GetValue('DisplayName')) $($_.GetValue('DisplayVersion'))" }
exit 0
