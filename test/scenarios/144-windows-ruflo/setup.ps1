# 144-windows-ruflo -- Ruflo on Windows through both its npm names, `ruflo` and `claude-flow`,
# by npm -g into npm's default prefix, installed and not run. 142-linux-ruflo is the Linux
# twin. Each package is in must_contain_text, so neither stands in for the other.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

# Both packages declare node >=20.0.0; the runner image's Node is printed for the log.
Write-Host "--- node: $(& node.exe --version)"
Reset-NpmPrefix
Install-NpmGlobal @('ruflo', 'claude-flow')
Write-Host "--- what npm recorded:"
Get-ChildItem (Join-Path $env:APPDATA 'npm\node_modules') -Directory -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $($_.Name)" }
exit 0
