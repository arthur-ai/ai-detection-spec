# 134-windows-hark -- Hark on Windows, installed and running.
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

# The executable's name was not read by the probe, so it is found rather than typed: any
# .exe in the install directory but the uninstaller.
$dir = Join-Path $env:LOCALAPPDATA 'Hark'
$app = Get-ChildItem -Path $dir -Filter '*.exe' -ErrorAction SilentlyContinue |
  Where-Object { $_.Name -ne 'uninstall.exe' } | Select-Object -First 1
if ($app) {
  Write-Host "launching $($app.FullName)"
  Start-Process $app.FullName
  Start-Sleep -Seconds 20
} else {
  Write-Host "WARN: the installer left no app executable in $dir"
}
exit 0
