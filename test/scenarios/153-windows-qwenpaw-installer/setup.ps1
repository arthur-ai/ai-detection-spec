# 153-windows-qwenpaw-installer -- QwenPaw (Alibaba AgentScope) through its PowerShell
# installer, qwenpaw.agentscope.io/install.ps1, the script its README pipes into iex.
#
# Downloaded and run with -File rather than `irm | iex`, as 151's is, so its exit is read. It
# fetches uv when none is found, has uv make a Python 3.12 venv at ~\.qwenpaw\venv, installs
# PyPI's `qwenpaw` into it and writes wrappers to ~\.qwenpaw\bin. Nothing is run beyond what
# the installer runs: `qwenpaw init --defaults` would send install telemetry.
#
# RE-SAVED WITH A UTF-8 BOM: the script carries no BOM and has non-ASCII text, and Windows
# PowerShell 5.1 reads a BOM-less -File as the ANSI code page.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$env:QWENPAW_TELEMETRY_DISABLED = '1'
$ps1 = Join-Path $env:RUNNER_TEMP 'qwenpaw-install.ps1'
if (-not (Get-Download 'https://qwenpaw.agentscope.io/install.ps1' $ps1)) {
  Write-Host 'FAIL: the QwenPaw installer did not download'
  exit 1
}
$text = [IO.File]::ReadAllText($ps1, [Text.Encoding]::UTF8)
[IO.File]::WriteAllText($ps1, $text, (New-Object Text.UTF8Encoding $true))
$home_ = $env:USERPROFILE
$python = Join-Path $home_ '.qwenpaw\venv\Scripts\python.exe'
# RUNNING OUT EXITS 1: the installer creates ~\.qwenpaw\venv before the package installs, so
# a failed run leaves this scenario's only witness.
$ok = Invoke-Retry 'the QwenPaw installer' {
  (Invoke-Bounded 'the QwenPaw installer' 20 'powershell.exe' @('-NoProfile',
     '-ExecutionPolicy', 'Bypass', '-File', $ps1)) -and
  (Invoke-Try 'import qwenpaw' $python @('-I', '-c', 'import qwenpaw'))
}
if (-not $ok) {
  Write-Host "FAIL: QwenPaw did not install; no working $python"
  exit 1
}
Write-Host "--- what ~\.qwenpaw holds:"
Get-ChildItem (Join-Path $home_ '.qwenpaw') -Name -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $_" }
# What the query will read, as osquery spells it.
& $env:OSQI --json "SELECT path FROM file WHERE path LIKE '$home_\.qwenpaw%'"
exit 0
