# 147-windows-pickle -- Pickle on Windows, by its MSIX package family name.
#
# pickle.com/download/windows redirects to a signed MSIX on downloads.pickle.com, which
# Server 2025 installs without the Store, as 105 installs Claude Desktop's. No winget
# manifest names it. Not launched: an MSIX runs from WindowsApps, which no route reads.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$msix = Join-Path $env:RUNNER_TEMP 'pickle.msix'
if (Get-Download 'https://pickle.com/download/windows' $msix) {
  try { Add-AppxPackage -Path $msix } catch { Write-Host "WARN: Pickle's MSIX failed: $_" }
}
exit 0
