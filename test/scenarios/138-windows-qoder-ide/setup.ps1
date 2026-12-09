# 138-windows-qoder-ide -- the Qoder IDE on Windows, global and China editions, through the
# Inno Setup user installers winget's manifests name. Read off probe run 48376146950 on
# windows-2025 on 2026-12-09, both 1.106.3.
#
# THE MANIFEST, NOT A PINNED URL: `winget show` names the current installer, and the setup is
# then run silently here rather than by winget, so a failure prints the installer's own exit.
# Each writes a per-user key under HKCU named for its Inno AppId. The China edition is then
# launched, because it writes ~\.qoder-cn when it first starts, before any sign-in; the global
# edition is not, because its ~\.qoder is the CLI's directory, which 84 and 96 hold.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$uninstall = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$editions = @(
  @{ Id = 'Alibaba.QoderIDE';    Key = '{943D6004-554E-4B49-A1D5-52F999A1B3C9}_is1' },
  @{ Id = 'Alibaba.QoderIDE.CN'; Key = '{5D8EA147-6C69-472E-B958-C37C7EFE95A2}_is1' }
)
foreach ($e in $editions) {
  $show = & winget show --id $e.Id --exact --accept-source-agreements 2>&1 | ForEach-Object { "$_".Trim() }
  $url = ($show | Where-Object { $_ -match '^Installer Url:\s*(https://\S+\.exe)$' } | Select-Object -First 1) -replace '^Installer Url:\s*', ''
  if (-not $url) { Write-Host "WARN: winget named no installer for $($e.Id): $($show -join ' | ')"; continue }
  Write-Host "  $($e.Id): $url"
  $setup = Join-Path $env:RUNNER_TEMP "$($e.Id).exe"
  # An attempt counts only if it left its key; 84 says why.
  [void](Invoke-Retry "the $($e.Id) setup" {
    (Get-Download $url $setup) -and
    (Invoke-Bounded "the $($e.Id) setup" 10 $setup @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-', '/MERGETASKS=!runcode')) -and
    (Test-Path "$uninstall\$($e.Key)")
  })
}

$app = Join-Path $env:LOCALAPPDATA 'Programs\Qoder CN IDE\Qoder CN IDE.exe'
if (Test-Path $app) {
  Start-Process $app
  # Waited for, rather than slept: the probe saw the directory within 45 seconds.
  $deadline = (Get-Date).AddSeconds(90)
  while (-not (Test-Path "$HOME\.qoder-cn") -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
  Get-Process | Where-Object { $_.Path -like "$env:LOCALAPPDATA\Programs\Qoder CN IDE\*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
} else {
  Write-Host "WARN: the setup left no $app"
}

# For the log.
foreach ($e in $editions) {
  $k = "$uninstall\$($e.Key)"
  if (Test-Path $k) { $i = Get-ItemProperty $k; Write-Host "  uninstall: $($e.Key) = $($i.DisplayName) $($i.DisplayVersion)" }
  else { Write-Host "WARN: no $k" }
}
if (Test-Path "$HOME\.qoder-cn") { Write-Host "  landed: $HOME\.qoder-cn" } else { Write-Host "WARN: no $HOME\.qoder-cn" }
exit 0
