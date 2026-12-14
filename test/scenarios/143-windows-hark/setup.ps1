# 143-windows-hark -- Hark on Windows, installed and running.
#
# Through the installer hark.com/windows links, an NSIS per-user setup that writes
# ~\AppData\Local\Hark and an HKCU Uninstall key named `Hark`. The page is read at run time
# for its .exe link. Launched, because the running process is what process_paths reads.
#
# BOUNDED, NOT Install-Exe, for the reason 111's header gives: Start-Process -Wait waits for
# every process an installer starts.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$page = Join-Path $env:RUNNER_TEMP 'hark-windows.html'
$url = ''
if (Get-Download 'https://hark.com/windows' $page) {
  $m = [regex]::Match([IO.File]::ReadAllText($page), 'https://[^"''\s<>)\\]+\.exe')
  if ($m.Success) { $url = $m.Value }
}
$exe = Join-Path $env:RUNNER_TEMP 'Hark-Setup.exe'
if (-not $url) {
  Write-Host "WARN: hark.com/windows linked no .exe, so Hark was not installed"
} elseif (Get-Download $url $exe) {
  [void](Invoke-Bounded 'the Hark installer' 10 $exe @('/S'))
}

# TYPED, as run 48675072156 found it, not searched for: any process under the install
# directory satisfies process_paths, so launching the uninstaller instead would pass with
# Hark never run, and that file's name is whatever the NSIS script chose.
$app = Join-Path $env:LOCALAPPDATA 'Hark\hark-desktop.exe'
if (Test-Path $app) {
  Start-Process $app
  Start-Sleep -Seconds 20
} else {
  Write-Host "WARN: the installer left no $app"
}
exit 0
