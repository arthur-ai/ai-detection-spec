# 135-windows-minimax-code -- MiniMax Code on Windows through npm `@minimax-ai/code`, beside
# MiniMax's mmx-cli, both installed and not run. Read off probe run 47890840351 on
# windows-2025 on 2026-12-07: 0.8.5 under %APPDATA%\npm.
#
# NOT ITS install.ps1, which did not install on the runner (probe run 47891298123): run
# as a file, Windows PowerShell 5.1 refused to parse it, and through
# `irm | iex` it unpacked with Git's GNU tar, first on the runner's PATH, which read `C:` as
# a remote host. It left ~\.minimax-code holding only a lock file and an empty releases\.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

Reset-NpmPrefix
Install-NpmGlobal @('@minimax-ai/code', 'mmx-cli')
Write-Host "--- what npm recorded:"
Get-ChildItem (Join-Path $env:APPDATA 'npm\node_modules') -Directory -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $($_.Name)" }
exit 0
