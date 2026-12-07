# PROBE: MiniMax Code on Windows: install.ps1 and npm @minimax-ai/code.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$out = New-Object System.Collections.Generic.List[string]
function Note([string]$s) { $out.Add($s); Write-Host "PROBE $s" }
function Dirs { (Get-ChildItem -Force -Directory $HOME | Where-Object Name -like '.*' | ForEach-Object Name) -join ' ' }
Note "home before: $(Dirs)"
$ps1 = Join-Path $env:RUNNER_TEMP 'mm-install.ps1'
if (Get-Download 'https://filecdn.minimax.chat/public/install.ps1' $ps1) {
  Note "refs: $((Select-String -Path $ps1 -Pattern 'USERPROFILE[^''`"]*|LOCALAPPDATA[^''`"]*|https://[A-Za-z0-9./_-]+' -AllMatches | ForEach-Object { $_.Matches.Value } | Sort-Object -Unique | Select-Object -First 15) -join ' ')"
  $env:Path = "$env:SystemRoot\System32;$env:Path"
  Note "tar: $((Get-Command tar.exe).Source)"
  $log = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $ps1 *>&1 | Out-String)
  Note "file form exit $LASTEXITCODE; tail: $((($log -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -Last 12) -join ' | ')"
  $r = (& powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "irm https://filecdn.minimax.chat/public/install.ps1 | iex" *>&1 | Out-String); Note "irm form exit $LASTEXITCODE: $((($r -split "`r?`n") | Where-Object { $_.Trim() } | Select-Object -Last 8) -join " | ")"
  Note "logs: $((Get-ChildItem $HOME -Force -Filter '.minimax*' -ErrorAction SilentlyContinue | ForEach-Object Name) -join ' ')"
  Note "local: $((Get-ChildItem $env:LOCALAPPDATA, $env:APPDATA -ErrorAction SilentlyContinue | Where-Object Name -match 'mini|mcode' | ForEach-Object FullName) -join ' ')"
}
Note "home after installer: $(Dirs)"
Note "tree: $((Get-ChildItem "$HOME\.minimax-code" -Recurse -Depth 2 -ErrorAction SilentlyContinue | Select-Object -First 25 | ForEach-Object FullName) -join ' ; ')"
foreach ($k in 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall') {
  Get-ChildItem $k -ErrorAction SilentlyContinue | Where-Object { "$($_.GetValue('DisplayName')) $($_.GetValue('Publisher'))" -match 'mini' } |
    ForEach-Object { Note "uninstall: $($_.PSChildName) = $($_.GetValue('DisplayName')) | $($_.GetValue('Publisher'))" }
}
$mc = Get-ChildItem "$HOME\.minimax-code" -Recurse -Depth 3 -Include 'mcode.exe', 'mcode.cmd', 'mcode.ps1', 'mcode' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($mc) {
  Note "mcode: $($mc.FullName)"
  Note "version: $((& cmd.exe /c "`"$($mc.FullName)`" --version < NUL" 2>&1 | Select-Object -First 2) -join ' ')"
  Note "print: $((& cmd.exe /c "`"$($mc.FullName)`" -p hi < NUL" 2>&1 | Select-Object -Last 2) -join ' ')"
}
Note "home after run: $(Dirs)"
Reset-NpmPrefix
Install-NpmGlobal @('@minimax-ai/code')
Note "npm root: $((Get-ChildItem (& npm.cmd root -g) -Recurse -Depth 1 -Directory | ForEach-Object Name) -join ' ')"
Note "node: $(& node.exe -v)"
Write-Host "::warning title=probe 135::$($out -join '%0A')"
exit 0
