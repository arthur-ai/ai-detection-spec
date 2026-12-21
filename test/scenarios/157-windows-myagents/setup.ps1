# 157-windows-myagents -- MyAgents on Windows through its release's NSIS setup, the app run
# once.
#
# The setup is Tauri's, per user (installMode currentUser): silent with /S, it writes an
# HKCU Uninstall key named for the product. Launched, because the app writes ~\.myagents
# when it starts, before any sign-in or model key; then stopped with the sidecars it starts.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$tag = 'v0.6.3'
# PROBE: the release's assets, for the log, and the setup among them.
$url = ''
try {
  $rel = Invoke-RestMethod -UseBasicParsing "https://api.github.com/repos/hAcKlyc/MyAgents/releases/tags/$tag"
  foreach ($a in $rel.assets) { Write-Host "  asset: $($a.name)" }
  $url = ($rel.assets | Where-Object { $_.name -like '*-setup.exe' } | Select-Object -First 1).browser_download_url
} catch { Write-Host "WARN: could not list the $tag release: $_" }

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\MyAgents'
$setup = Join-Path $env:RUNNER_TEMP 'myagents-setup.exe'
if (-not $url) {
  Write-Host "WARN: the $tag release lists no setup .exe"
} else {
  Write-Host "  setup: $url"
  [void](Invoke-Retry 'the MyAgents setup' {
    (Get-Download $url $setup) -and
    (Invoke-Bounded 'the MyAgents setup' 10 $setup @('/S')) -and
    (Test-Path $key)
  })
}

# For the log: every Uninstall key the setup could have written, named.
Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
              'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue |
  ForEach-Object { $p = Get-ItemProperty $_.PSPath; if ("$($p.DisplayName)" -match 'MyAgents') {
    Write-Host "  uninstall: $($_.PSChildName) | $($p.DisplayName) $($p.DisplayVersion) | $($p.Publisher) | $($p.DisplayIcon) | $($p.InstallLocation)" } }

$app = ''
if (Test-Path $key) {
  $i = Get-ItemProperty $key
  $dir = (Split-Path -Parent ("$($i.DisplayIcon)".Trim('"')))
  if ($i.MainBinaryName) { $app = Join-Path $dir $i.MainBinaryName }
}
if ($app -and (Test-Path $app)) {
  Write-Host "  starting: $app"
  Start-Process $app
  $deadline = (Get-Date).AddSeconds(120)
  while (-not (Test-Path "$HOME\.myagents") -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
  foreach ($pass in 1, 2) {
    Get-Process | Where-Object { $_.Path -like "$dir\*" } |
      Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 5
  }
} else {
  Write-Host "WARN: no MyAgents executable to start under $key"
}
if (Test-Path "$HOME\.myagents") {
  Write-Host "  landed: $HOME\.myagents"
  Get-ChildItem "$HOME\.myagents" | ForEach-Object { Write-Host "      $($_.Name)" }
} else { Write-Host "WARN: no $HOME\.myagents" }
Get-ChildItem $HOME -Force -Directory -Filter '.*' | ForEach-Object { Write-Host "  home: $($_.Name)" }
exit 0
