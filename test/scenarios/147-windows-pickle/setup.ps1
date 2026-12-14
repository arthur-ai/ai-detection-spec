# PROBE ONLY, never merged: what Pickle's Windows download serves, if any. Follows pickle.com,
# prints the redirect chain, final URL, file type and signer, installs it silently by the
# installer type it finds, and prints the Uninstall keys, Appx packages, directories and
# processes the install added. Every line is also joined into ::warning annotations.
# Exits 1 on purpose: there is nothing to assert yet.
. (Join-Path $PSScriptRoot '..\..\lib\guest-windows.ps1')
$script:log = New-Object System.Collections.Generic.List[string]
function Say([string]$s) { Write-Host $s; $script:log.Add($s) }
function Emit {
  $n = 40
  for ($i = 0; $i -lt $script:log.Count; $i += $n) {
    $part = $script:log.GetRange($i, [Math]::Min($n, $script:log.Count - $i)) | ForEach-Object {
      $l = $_; if ($l.Length -gt 300) { $l = $l.Substring(0, 300) }; $l.Replace('%', '%25') }
    Write-Host ("::warning title=pickle probe Windows part " + ($i / $n + 1) + "::" + ($part -join '%0A'))
  }
}
$ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
try {
  Say ("runner: " + [Environment]::OSVersion.VersionString)
  try {
    $w = & winget search pickle --accept-source-agreements 2>&1 | Select-Object -Last 8
    Say ("winget search pickle: " + (($w | ForEach-Object { "$_".Trim() }) -join ' | '))
  } catch { Say "winget: not available ($_)" }

  foreach ($u in @('https://pickle.com/download/windows', 'https://pickle.com/download/pc', 'https://pickle.com/download/win')) {
    Say "== HEAD chain $u"
    $h = & curl.exe -sSIL -A $ua --max-time 60 $u 2>&1
    $h | ForEach-Object { "$_".Trim() } | Where-Object { $_ -match '^(HTTP|location|content-type|content-disposition|content-length|curl)' } |
      Select-Object -First 14 | ForEach-Object { Say "  $_" }
  }

  function Get-Keys {
    $roots = @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
               'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
               'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')
    foreach ($r in $roots) { if (Test-Path $r) { Get-ChildItem $r | ForEach-Object { $_.PSPath } } }
  }
  function Get-Dirs {
    foreach ($d in @($env:LOCALAPPDATA, (Join-Path $env:LOCALAPPDATA 'Programs'), $env:APPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:USERPROFILE)) {
      if ($d -and (Test-Path $d)) { Get-ChildItem -Force -Directory $d -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName } }
    }
  }
  $keys0 = @(Get-Keys); $dirs0 = @(Get-Dirs)
  $appx0 = @(Get-AppxPackage | ForEach-Object { $_.PackageFullName })
  $proc0 = @(Get-Process | ForEach-Object { $_.Id })

  $dir = Join-Path $env:RUNNER_TEMP 'pickle'; New-Item -ItemType Directory -Force $dir | Out-Null
  $f = Join-Path $dir 'pickle-download'
  $final = & curl.exe -sSL -A $ua --retry 2 --max-time 900 -o $f -w '%{http_code} %{url_effective}' 'https://pickle.com/download/windows' 2>&1
  Say "GET pickle.com/download/windows -> $final"

  function Inspect([string]$path) {
    if (-not (Test-Path $path)) { Say "no file at $path"; return }
    $bytes = [IO.File]::ReadAllBytes($path)
    $head = ($bytes[0..7] | ForEach-Object { $_.ToString('X2') }) -join ' '
    Say ("size " + $bytes.Length + ", first bytes " + $head)
    $kind = 'unknown'
    if ($bytes[0] -eq 0x4D -and $bytes[1] -eq 0x5A) { $kind = 'exe' }
    elseif ($bytes[0] -eq 0xD0 -and $bytes[1] -eq 0xCF) { $kind = 'msi' }
    elseif ($bytes[0] -eq 0x50 -and $bytes[1] -eq 0x4B) { $kind = 'zip' }
    elseif ($bytes[0] -eq 0x3C -or $bytes[0] -eq 0x0A -or $bytes[0] -eq 0x0D -or $bytes[0] -eq 0x20) { $kind = 'text' }
    Say "kind: $kind"
    if ($kind -eq 'text') {
      $t = [Text.Encoding]::UTF8.GetString($bytes)
      $links = [regex]::Matches($t, 'https?://[^"''\s<>)]+\.(exe|msi|msix|msixbundle|appinstaller|zip)[^"''\s<>)]*') | ForEach-Object { $_.Value } | Sort-Object -Unique | Select-Object -First 8
      Say ("page links: " + ($links -join ' '))
      $m = [regex]::Match($t, '<title>[^<]*'); Say ("page title: " + $m.Value)
      return $links
    }
    $sig = Get-AuthenticodeSignature $path
    Say ("signature: " + $sig.Status + " / " + $sig.SignerCertificate.Subject)
    $ascii = [Text.Encoding]::ASCII.GetString($bytes)
    $markers = @('Nullsoft', 'Inno Setup', 'Squirrel', 'electron-builder', 'WiX', 'Advanced Installer', 'InstallShield', 'Velopack', 'Tauri', 'NSIS', 'MSIX') | Where-Object { $ascii.Contains($_) }
    Say ("installer markers: " + ($markers -join ', '))
    $vi = (Get-Item $path).VersionInfo
    Say ("version info: product=" + $vi.ProductName + " company=" + $vi.CompanyName + " version=" + $vi.ProductVersion + " desc=" + $vi.FileDescription)
    if ($kind -eq 'exe') {
      $exe = "$path.exe"; Copy-Item $path $exe -Force
      $a = @('/S')
      if ($markers -contains 'Inno Setup') { $a = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER') }
      elseif ($markers -contains 'Squirrel' -or $markers -contains 'Velopack') { $a = @('--silent') }
      Say ("installing with " + ($a -join ' ') + ": " + (Invoke-Bounded 'the Pickle installer' 10 $exe $a))
    } elseif ($kind -eq 'msi') {
      Say ("msiexec: " + (Invoke-Bounded 'the Pickle msi' 10 "$env:SystemRoot\System32\msiexec.exe" @('/i', $path, '/qn', '/norestart')))
    } elseif ($kind -eq 'zip') {
      $p = "$path.msix"; Copy-Item $path $p -Force
      try { Add-AppxPackage -Path $p -ErrorAction Stop; Say "Add-AppxPackage: ok" } catch { Say "Add-AppxPackage: $_" }
    }
    return @()
  }
  $links = @(Inspect $f)
  if ($links.Count -gt 0) {
    $g = Join-Path $dir 'pickle-link'
    $r = & curl.exe -sSL -A $ua --max-time 900 -o $g -w '%{http_code} %{url_effective}' $links[0] 2>&1
    Say "GET page link -> $r"
    [void](Inspect $g)
  }
  Start-Sleep -Seconds 20

  Say "== what the install added"
  foreach ($k in (Get-Keys | Where-Object { $keys0 -notcontains $_ })) {
    $p = Get-ItemProperty $k
    Say ("uninstall key " + ($k -replace '^.*::', '') + " | " + $p.DisplayName + " | " + $p.Publisher + " | " + $p.DisplayVersion + " | loc=" + $p.InstallLocation + " | " + $p.UninstallString)
  }
  foreach ($a in (Get-AppxPackage | Where-Object { $appx0 -notcontains $_.PackageFullName })) {
    Say ("appx " + $a.Name + " | " + $a.PackageFamilyName + " | " + $a.Version + " | " + $a.Publisher)
  }
  foreach ($d in (Get-Dirs | Where-Object { $dirs0 -notcontains $_ })) { Say "new dir $d" }
  foreach ($p in (Get-Process | Where-Object { $proc0 -notcontains $_.Id -and $_.Path })) { Say ("new process " + $p.Path) }
  $lnk = Get-ChildItem -Recurse -Filter '*.lnk' "$env:APPDATA\Microsoft\Windows\Start Menu", "$env:ProgramData\Microsoft\Windows\Start Menu" -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'pickle' }
  foreach ($l in $lnk) { Say ("shortcut " + $l.FullName) }
} catch {
  Say "probe error: $_"
} finally {
  Emit
}
exit 1
