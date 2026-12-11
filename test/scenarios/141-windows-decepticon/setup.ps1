# 141-windows-decepticon -- Decepticon through its vendor's PowerShell installer
# (decepticon.red/install.ps1, the repository's scripts/install.ps1), installed and not run:
# %USERPROFILE%\.decepticon, its DECEPTICON_HOME, with the launcher in its bin\.
#
# DOCKER IS STOOD IN FOR, AND THE IMAGE PULL SKIPPED, for 36-decepticon's reason. This
# installer has no runtime override, so a docker.cmd that exits 0 goes first on PATH for
# its preflight (`docker info`, `docker compose version`), and SKIP_PULL=true means nothing
# else calls it. The release tag comes from github.com's redirect, as DECEPTICON_VERSION;
# 140 says why.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$loc = & curl.exe --retry 3 -fsS -o NUL -w '%{redirect_url}' 'https://github.com/BitterSecurity/Decepticon/releases/latest'
$tag = if ($loc -match '/releases/tag/v?([A-Za-z0-9._-]+)$') { $Matches[1] } else { '' }
if (-not $tag) { Write-Host 'FAIL: the latest Decepticon release did not resolve'; exit 1 }
Write-Host "--- Decepticon release: $tag"

$shim = Join-Path $env:RUNNER_TEMP 'docker-shim'
New-Item -ItemType Directory -Force -Path $shim | Out-Null
Set-Content -Path (Join-Path $shim 'docker.cmd') -Value '@exit /b 0' -Encoding ASCII
$env:Path = "$shim;$env:Path"
$env:DECEPTICON_VERSION = $tag
$env:SKIP_PULL = 'true'

# Its own process: the script ends in `exit` on failure, which would end this one. An attempt
# counts only if it left the launcher; 84 says why.
$ps1 = Join-Path $env:RUNNER_TEMP 'decepticon-install.ps1'
$exe = Join-Path $HOME '.decepticon\bin\decepticon.exe'
[void](Invoke-Retry 'the Decepticon installer' {
  (Get-Download 'https://decepticon.red/install.ps1' $ps1) -and
  (Invoke-Bounded 'the Decepticon installer' 10 'powershell.exe' @('-NoProfile',
     '-ExecutionPolicy', 'Bypass', '-File', $ps1)) -and
  (Test-Path $exe)
})

# For the log: what the installer left where the enumeration reads.
$d = Join-Path $HOME '.decepticon'
if (Test-Path $d) { Get-ChildItem -Recurse -Depth 1 $d | ForEach-Object { Write-Host "  landed: $($_.FullName)" } }
else { Write-Host "WARN: no $d" }
exit 0
