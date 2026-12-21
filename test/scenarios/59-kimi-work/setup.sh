#!/bin/bash
# PROBE ONLY, never merged: what Moonshot's Kimi desktop app ships on macOS, and whether it
# is Kimi Work. Reads kimi.com's download pages for links, fetches the dmg the Homebrew
# `kimi` cask names and the vendor's latest-macos redirect, prints each bundle's Info.plist
# keys and signature, launches the app once and prints what it wrote.
# Exits 1 on purpose: there is nothing to assert yet.
set -u
say() { echo "PROBE $*"; }
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"
WORK=$(mktemp -d)
for u in https://www.kimi.com/download https://www.kimi.com/kimi-work https://www.kimi.com/work https://www.kimi.com/en/download https://kimi.moonshot.cn/download; do
  p="$WORK/page.html"; code=$(curl -sSL -A "$UA" --max-time 60 -o "$p" -w '%{http_code} %{url_effective}' "$u" 2>&1)
  say "GET $u -> $code, $(wc -c < "$p" 2>/dev/null) bytes, title $(grep -o -i '<title>[^<]*' "$p" 2>/dev/null | head -1)"
  say "  links: $(grep -o -E 'https?://[^"'"'"' <>)\\]+\.(dmg|zip|exe|msi|pkg)' "$p" | sort -u | tr '\n' ' ' | cut -c1-800)"
  say "  download-ish: $(grep -o -i -E '"[^"]*(download|/pkg/|kimi-work|kimiwork)[^"]*"' "$p" | sort -u | head -25 | tr '\n' ' ' | cut -c1-900)"
done
for u in https://appsupport.moonshot.cn/api/app/pkg/latest/macos/download https://appsupport.moonshot.cn/api/app/pkg/latest/mac/download https://appsupport.moonshot.cn/api/app/pkg/latest/windows/download https://appsupport.moonshot.cn/api/app/pkg/latest/win/download; do
  say "HEAD $u -> $(curl -sS -A "$UA" --max-time 60 -o /dev/null -w '%{http_code} -> %{redirect_url}' "$u" 2>&1)"
done
if [ -x /opt/homebrew/bin/brew ]; then
  say "brew info --cask kimi: $(/opt/homebrew/bin/brew info --cask kimi 2>&1 | head -12 | tr '\n' ' ' | cut -c1-600)"
  say "brew search kimi: $(/opt/homebrew/bin/brew search kimi 2>&1 | tr '\n' ' ' | cut -c1-300)"
fi
home_snapshot() {
  { ls -1A "$HOME"; ls -1A "$HOME/Library/Application Support" "$HOME/Library/LaunchAgents" \
      "$HOME/Library/Preferences" "$HOME/Library/Caches" "$HOME/Library/Containers" 2>/dev/null; ls -1 /Applications /Library/LaunchAgents /Library/LaunchDaemons /Library/PrivilegedHelperTools 2>/dev/null; } | sort
}
show_app() {
  local app="$1" k
  say "== app $app"
  for k in CFBundleIdentifier CFBundleName CFBundleDisplayName CFBundleExecutable CFBundleShortVersionString CFBundleVersion LSMinimumSystemVersion; do
    say "  $k=$(/usr/libexec/PlistBuddy -c "Print :$k" "$app/Contents/Info.plist" 2>/dev/null)"
  done
  codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier)' | while IFS= read -r l; do say "  codesign $l"; done
  say "  Frameworks: $(ls "$app/Contents/Frameworks" 2>/dev/null | tr '\n' ' ' | cut -c1-300)"
  say "  Helpers/LoginItems/PlugIns: $(ls "$app/Contents/Helpers" "$app/Contents/Library/LoginItems" "$app/Contents/PlugIns" 2>/dev/null | tr '\n' ' ' | cut -c1-300)"
  say "  Resources: $(ls "$app/Contents/Resources" 2>/dev/null | tr '\n' ' ' | cut -c1-500)"
  local asar; asar=$(find "$app/Contents/Resources" -maxdepth 2 -name '*.asar' 2>/dev/null | head -3 | tr '\n' ' ')
  say "  asar: $asar"
  for f in $asar; do
    say "    $f mentions: work=$(grep -a -o -i -E 'kimi[-_ ]?work' "$f" | sort | uniq -c | tr '\n' ' ' | cut -c1-200) webbridge=$(grep -a -c -i 'webbridge' "$f") shell=$(grep -a -o -E 'child_process|node-pty|spawn\(' "$f" | sort | uniq -c | tr '\n' ' ')"
  done
  say "  binaries mentioning kimi-work: $(grep -r -l -a -i -E 'kimi[-_]work' "$app/Contents" 2>/dev/null | head -8 | tr '\n' ' ' | cut -c1-600)"
}
mount_and_show() {
  local f="$1" mnt; mnt=$(mktemp -d /tmp/dmg.XXXXXX)
  say "file: $(file -b "$f" | cut -c1-80), $(wc -c < "$f") bytes"
  if hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$f" >/dev/null 2>&1; then
    say "dmg contents: $(ls "$mnt" | tr '\n' ' ')"
    for app in "$mnt"/*.app "$mnt"/*.app/Contents/Helpers/*.app; do
      [ -d "$app" ] && show_app "$app"
    done
    hdiutil detach "$mnt" >/dev/null 2>&1
  else say "dmg did not mount"; fi
}
# The URL the cask names, read from the cask at run time, and the vendor's own redirect.
cask=$(curl -sSL --max-time 60 https://raw.githubusercontent.com/Homebrew/homebrew-cask/main/Casks/k/kimi.rb)
ver=$(printf '%s\n' "$cask" | sed -n 's/^ *version "\(.*\)"/\1/p' | head -1)
say "cask version $ver"
curl -sSL -A "$UA" --retry 2 --max-time 900 -o "$WORK/cask.dmg" "https://kimi-img.moonshot.cn/app/download/mac/kimi_${ver}.dmg" && mount_and_show "$WORK/cask.dmg"
latest=$(curl -sS -A "$UA" --max-time 60 -o /dev/null -w '%{redirect_url}' https://appsupport.moonshot.cn/api/app/pkg/latest/macos/download)
if [ -n "$latest" ]; then
  curl -sSL -A "$UA" --retry 2 --max-time 900 -o "$WORK/latest.dmg" "$latest" && { say "latest: $latest"; mount_and_show "$WORK/latest.dmg"; }
fi
before=$(mktemp); home_snapshot > "$before"
say "brew install --cask kimi: $(/opt/homebrew/bin/brew install --cask kimi 2>&1 | tail -4 | tr '\n' ' ')"
after=$(mktemp); home_snapshot > "$after"
say "new after install: $(comm -13 "$before" "$after" | tr '\n' ' ')"
app=$(ls -d /Applications/Kimi*.app 2>/dev/null | head -1)
if [ -n "$app" ]; then
  show_app "$app"
  say "== launching $app for 60s"
  open -g "$app" & sleep 60
  ps -axo pid,command | grep -i -E 'kimi|moonshot' | grep -v grep | cut -c1-220 | head -12 | while IFS= read -r l; do say "  ps $l"; done
  after2=$(mktemp); home_snapshot > "$after2"
  say "new after launch: $(comm -13 "$after" "$after2" | tr '\n' ' ')"
  for d in "$HOME"/.kimi* "$HOME/Library/Application Support"/kimi*; do [ -e "$d" ] && say "  $d: $(ls -A "$d" | head -20 | tr '\n' ' ')"; done
  pkill -f "$app" 2>/dev/null
fi
OSQ=$(command -v osqueryi || echo /usr/local/bin/osqueryi)
[ -x "$OSQ" ] && say "osquery apps: $("$OSQ" --json "select path, bundle_identifier, bundle_short_version from apps where lower(path) like '%kimi%' or lower(bundle_identifier) like '%moonshot%';" 2>&1 | tr -d '\n ' | cut -c1-600)"
exit 1
