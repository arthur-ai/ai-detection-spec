# 123-windows-mistral-vibe -- Mistral Vibe on Windows through the three installers that write
# an Uninstall key, and the CLI run once. Read off probe runs 46485669897 and 46487616191 on
# windows-2025.
#
#   Vibe Desktop  its electron-builder setup, silent (/S), from the app's own update feed: per
#                 user, under %LOCALAPPDATA%\Programs\le-chat-desktop, and a GUID key under
#                 HKCU. The setup does not start the app.
#   winget        MistralAI.MistralVibe, the CLI, and MistralAI.MistralVibe.ACP, vibe-acp:
#                 portable packages, a key named for each package and its source, and files
#                 where no query reads
#   vibe -p hi    the CLI run once without a key, which writes ~\.vibe and stops at the
#                 missing MISTRAL_API_KEY
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')

$keys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
$desktopKey = '102a3a1f-fbe2-52e4-bb21-8e6b977cc08e'

# The feed names the current setup. Retried like a download; the name comes back through
# $script:name and the reason for a failure through Write-Host, as 114 does.
$feed = 'https://storage.googleapis.com/mistralai-ci-desktop-app/latest.yml'
$script:name = ''
$named = Invoke-Retry "reading Vibe Desktop's update feed" {
  $yml = (& curl.exe -fsSL $feed) -join "`n"
  if ($LASTEXITCODE -ne 0) { Write-Host "  the update feed: curl exit $LASTEXITCODE" }
  $script:name = ([regex]'(?m)^path:\s*(\S+\.exe)\s*$').Match($yml).Groups[1].Value
  [bool]$script:name
}
if (-not $named) {
  Write-Host "WARN: Vibe Desktop's update feed named no setup"
} else {
  $exe = Join-Path $env:RUNNER_TEMP $script:name
  # An attempt counts only if it left its key; 84 says why.
  [void](Invoke-Retry 'the Vibe Desktop setup' {
    (Get-Download "https://storage.googleapis.com/mistralai-ci-desktop-app/$($script:name)" $exe) -and
    (Invoke-Bounded 'the Vibe Desktop setup' 10 $exe @('/S')) -and
    (Test-Path (Join-Path $keys $desktopKey))
  })
}

# By the key and not winget's exit code, for 121's reason. Without winget this WARNs, and the
# assertion names the missing keys.
$wg = Get-Command winget.exe -ErrorAction SilentlyContinue
if ($wg) {
  foreach ($id in 'MistralAI.MistralVibe', 'MistralAI.MistralVibe.ACP') {
    [void](Invoke-Retry "winget install $id" {
      [void](Invoke-Bounded "winget install $id" 10 $wg.Source @('install',
             '--id', $id, '--exact', '--source', 'winget',
             '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity'))
      Test-Path (Join-Path $keys "${id}_Microsoft.Winget.Source_8wekyb3d8bbwe")
    })
  }
} else { Write-Host 'WARN: no winget.exe on this runner' }

# The CLI winget installed, run once. Found under winget's package directory rather than
# through its Links shim, which the probe did not see written for this package. Bounded,
# because a CLI that wants a terminal can wait on stdin; echo. answers it.
$vibe = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Depth 2 `
          -Filter vibe.exe -ErrorAction SilentlyContinue | Select-Object -First 1
if ($vibe) {
  $j = Start-Job { param($e) & cmd.exe /c "echo.| `"$e`" -p hi 2>&1" } -ArgumentList $vibe.FullName
  if (Wait-Job $j -Timeout 120) {
    Receive-Job $j | Select-Object -First 3 | ForEach-Object { Write-Host "  vibe -p hi: $_" }
  } else { Write-Host 'WARN: vibe -p hi did not return in 120s and was stopped'; Stop-Job $j }
  Get-Process | Where-Object { $_.Path -like "$($vibe.DirectoryName)*" } |
    Stop-Process -Force -ErrorAction SilentlyContinue
} else { Write-Host 'WARN: winget left no vibe.exe' }

# For the log: each key, and the directory the run wrote.
Get-ChildItem $keys | Where-Object { $_.GetValue('Publisher') -eq 'Mistral AI' } |
  ForEach-Object { Write-Host "  uninstall: $($_.PSChildName) = $($_.GetValue('DisplayName')) $($_.GetValue('DisplayVersion'))" }
if (Test-Path "$HOME\.vibe") { Write-Host "  landed: $HOME\.vibe" } else { Write-Host "WARN: no $HOME\.vibe" }
exit 0
