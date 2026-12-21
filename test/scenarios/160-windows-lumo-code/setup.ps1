# PROBE, not a scenario: Lumo Code's install.ps1 on Windows, what it and a run without a
# login leave, and whether winget offers Proton's Lumo desktop app.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$before = @(Get-ChildItem $HOME -Force -ErrorAction SilentlyContinue | ForEach-Object Name)
$beforeL = @(Get-ChildItem $env:LOCALAPPDATA -Force -ErrorAction SilentlyContinue | ForEach-Object Name)
$beforeR = @(Get-ChildItem $env:APPDATA -Force -ErrorAction SilentlyContinue | ForEach-Object Name)
$ps1 = Join-Path $env:RUNNER_TEMP 'lumo-install.ps1'
$exe = Join-Path $env:LOCALAPPDATA 'Programs\lumo\lumo.exe'
[void](Invoke-Retry 'the Lumo Code installer' {
  (Get-Download 'https://lumo.protondownload.com/code/latest/install.ps1' $ps1) -and
  (Invoke-Bounded 'the Lumo Code installer' 10 'powershell.exe' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ps1)) -and
  (Test-Path $exe)
})
Write-Host "--- Programs\lumo:"
Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Programs\lumo') -Force -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "      $($_.FullName) $($_.Length)" }
Write-Host "--- new in home / LOCALAPPDATA / APPDATA after install:"
Get-ChildItem $HOME -Force | Where-Object { $before -notcontains $_.Name } | ForEach-Object { Write-Host "      ~\$($_.Name)" }
Get-ChildItem $env:LOCALAPPDATA -Force | Where-Object { $beforeL -notcontains $_.Name } | ForEach-Object { Write-Host "      LOCALAPPDATA\$($_.Name)" }
Get-ChildItem $env:APPDATA -Force | Where-Object { $beforeR -notcontains $_.Name } | ForEach-Object { Write-Host "      APPDATA\$($_.Name)" }
Write-Host "--- user Path: $([Environment]::GetEnvironmentVariable('Path', 'User'))"
Write-Host "--- HKCU Uninstall keys:"
Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "      $($_.PSChildName)" }
if (Test-Path $exe) {
  Write-Host "--- version:"
  [void](Invoke-Bounded 'lumo --version' 1 $exe @('--version'))
  Write-Host "--- lumo -p hi (no login):"
  [void](Invoke-Bounded 'lumo -p hi' 2 $exe @('-p', 'hi'))
  Write-Host "--- new in home / LOCALAPPDATA / APPDATA after -p:"
  Get-ChildItem $HOME -Force | Where-Object { $before -notcontains $_.Name } | ForEach-Object { Write-Host "      ~\$($_.Name)" }
  Get-ChildItem $env:LOCALAPPDATA -Force | Where-Object { $beforeL -notcontains $_.Name } | ForEach-Object { Write-Host "      LOCALAPPDATA\$($_.Name)" }
  Get-ChildItem $env:APPDATA -Force | Where-Object { $beforeR -notcontains $_.Name } | ForEach-Object { Write-Host "      APPDATA\$($_.Name)" }
  Get-ChildItem (Join-Path $HOME '.lumo') -Force -Recurse -ErrorAction SilentlyContinue | Select-Object -First 30 | ForEach-Object { Write-Host "      $($_.FullName)" }
}
Write-Host "--- winget search Lumo / Proton:"
$wg = Get-Command winget.exe -ErrorAction SilentlyContinue
if ($wg) {
  & winget.exe search Lumo --accept-source-agreements 2>&1 | Select-Object -Last 15 | ForEach-Object { Write-Host "      $_" }
  & winget.exe search Proton --accept-source-agreements 2>&1 | Select-Object -Last 25 | ForEach-Object { Write-Host "      $_" }
} else { Write-Host "      no winget on this runner" }
exit 0
