# 132-windows-reasonix -- Reasonix on Windows through npm `reasonix` and Reasonix Studio's
# NSIS installer, the app run once. Read off probe run 47890099262 on windows-2025 on
# 2026-12-07: 2.61.0, the final release.
#
# Studio's setup, silent (/S), installs per user to %LOCALAPPDATA%\Programs\Reasonix Studio
# and writes its Uninstall key under HKCU (DisplayName "Reasonix Studio 2.61.0", publisher
# "esengine"). Launched, because the app writes ~\.reasonix when it first starts, before any
# key is set; then stopped with the reasonix-studio-host.exe it starts. Pinned to
# studio-v2.61.0, for 131's reason. The npm package is installed and not run.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

Reset-NpmPrefix
Install-NpmGlobal @('reasonix')

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\21c8f645-6bff-5f13-9496-7c7b6ee3f3d9'
$setup = Join-Path $env:RUNNER_TEMP 'reasonix-studio-setup.exe'
# An attempt counts only if it left its key; 84 says why.
[void](Invoke-Retry 'the Reasonix Studio setup' {
  (Get-Download 'https://github.com/esengine/DeepSeek-Reasonix/releases/download/studio-v2.61.0/ReasonixStudio-windows-amd64-installer.exe' $setup) -and
  (Invoke-Bounded 'the Reasonix Studio setup' 10 $setup @('/S')) -and
  (Test-Path $key)
})

$dir = Join-Path $env:LOCALAPPDATA 'Programs\Reasonix Studio'
$app = Join-Path $dir 'Reasonix Studio.exe'
if (Test-Path $app) {
  Start-Process $app
  # Waited for, rather than slept: the probe saw the directory within 45 seconds.
  $deadline = (Get-Date).AddSeconds(90)
  while (-not (Test-Path "$HOME\.reasonix") -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
  # Twice, because the app can start its host after the first sweep.
  foreach ($pass in 1, 2) {
    Get-Process | Where-Object { $_.Path -like "$dir\*" } |
      Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 5
  }
} else {
  Write-Host "WARN: the setup left no $app"
}

# For the log.
if (Test-Path $key) { $i = Get-ItemProperty $key; Write-Host "  uninstall: $($i.DisplayName) $($i.DisplayVersion)" }
else { Write-Host "WARN: no $key" }
if (Test-Path "$HOME\.reasonix") { Write-Host "  landed: $HOME\.reasonix" } else { Write-Host "WARN: no $HOME\.reasonix" }
exit 0
