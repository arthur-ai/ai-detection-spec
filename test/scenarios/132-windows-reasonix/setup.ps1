# PROBE: Reasonix on Windows: npm reasonix and Reasonix Studio's NSIS installer.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$out = New-Object System.Collections.Generic.List[string]
function Note([string]$s) { $out.Add($s); Write-Host "PROBE $s" }
function Dirs { (Get-ChildItem -Force -Directory $HOME | ForEach-Object Name) -join ' ' }
Reset-NpmPrefix
Install-NpmGlobal @('reasonix')
Note "npm root: $(& npm.cmd root -g)  $((Get-ChildItem (& npm.cmd root -g) | ForEach-Object Name) -join ' ')"
$v = (& cmd.exe /c "reasonix --version < NUL" 2>&1 | Select-Object -First 2) -join ' '
Note "version: $v"
Note "home after version: $(Dirs)"
$exe = Join-Path $env:RUNNER_TEMP 'rsx-setup.exe'
if (Get-Download 'https://github.com/esengine/DeepSeek-Reasonix/releases/download/studio-v2.61.0/ReasonixStudio-windows-amd64-installer.exe' $exe) {
  [void](Invoke-Bounded 'studio setup' 10 $exe @('/S'))
}
foreach ($root in 'HKCU:', 'HKLM:', 'HKLM:\Software\WOW6432Node') {
  $k = "$root\Software\Microsoft\Windows\CurrentVersion\Uninstall"
  if ($root -like '*WOW*') { $k = "HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall" }
  Get-ChildItem $k -ErrorAction SilentlyContinue | Where-Object { "$($_.GetValue('DisplayName')) $($_.GetValue('Publisher'))" -match 'eason' } |
    ForEach-Object { Note "uninstall $k : $($_.PSChildName) = $($_.GetValue('DisplayName')) | $($_.GetValue('Publisher')) | $($_.GetValue('DisplayVersion')) | $($_.GetValue('InstallLocation')) | $($_.GetValue('UninstallString'))" }
}
foreach ($d in $env:LOCALAPPDATA, "$env:LOCALAPPDATA\Programs", $env:APPDATA, $env:ProgramFiles) {
  Note "in $d : $((Get-ChildItem $d -ErrorAction SilentlyContinue | Where-Object Name -match 'eason' | ForEach-Object Name) -join ' ')"
}
$app = Get-ChildItem $env:LOCALAPPDATA, $env:ProgramFiles -Recurse -Depth 2 -Filter '*.exe' -ErrorAction SilentlyContinue | Where-Object FullName -match 'eason' | Select-Object -First 6
Note "exes: $(($app | ForEach-Object FullName) -join ' ; ')"
$main = $app | Where-Object { $_.Name -notmatch 'uninstall' } | Select-Object -First 1
if ($main) {
  Start-Process $main.FullName; Start-Sleep -Seconds 45
  Get-Process | Where-Object { $_.Path -match 'eason' } | ForEach-Object { Note "proc: $($_.Path)"; Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue }
}
Note "home after app: $(Dirs)"
foreach ($d in $env:LOCALAPPDATA, $env:APPDATA) {
  Note "after app in $d : $((Get-ChildItem $d -ErrorAction SilentlyContinue | Where-Object Name -match 'eason' | ForEach-Object Name) -join ' ')"
}
Write-Host "::warning title=probe 132::$($out -join '%0A')"
exit 0
