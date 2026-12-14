# 144-windows-ruflo -- Ruflo on Windows through npm `ruflo`, by npm -g into npm's default
# prefix, installed and not run. 142-linux-ruflo is the Linux twin.
#
# NOT claude-flow, its former name: its hnswlib-node native module did not build on
# windows-2025, because npm's node-gyp 11.5.0 read the runner's Visual Studio 18 as an
# "unknown version" (run 48882566220), and three attempts took half an hour. `ruflo` installs
# without that module; 142 reads claude-flow on Linux. Rejected: a newer node-gyp in its own
# prefix, which would prove the runner's toolchain, not a value.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

# The package declares node >=20.0.0; the runner image's Node is printed for the log.
Write-Host "--- node: $(& node.exe --version)"
Reset-NpmPrefix
Install-NpmGlobal @('ruflo')
Write-Host "--- what npm recorded:"
Get-ChildItem (Join-Path $env:APPDATA 'npm\node_modules') -Directory -ErrorAction SilentlyContinue |
  ForEach-Object { Write-Host "      $($_.Name)" }
exit 0
