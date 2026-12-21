#!/bin/bash
# PROBE ONLY, never merged: what Freebuff's desktop app ships on macOS (freebuff.com's
# /api/desktop/download/mac-arm64), and what it writes on first launch.
# Exits 1 on purpose: there is nothing to assert yet.
set -u
say() { echo "PROBE $*"; }
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"
WORK=$(mktemp -d)
for t in mac-arm64 mac-x64 mac linux-x64 linux-arm64 linux linux-deb linux-appimage win-x64 windows-x64 windows win32-x64; do
  say "HEAD /api/desktop/download/$t -> $(curl -sS -A "$UA" --max-time 60 -o /dev/null -w '%{http_code} -> %{redirect_url}' "https://freebuff.com/api/desktop/download/$t" 2>&1)"
done
p=$(mktemp); curl -sSL -A "$UA" --max-time 60 -o "$p" https://freebuff.com
say "all /api/desktop links on the page: $(grep -o -E '/api/desktop/download/[A-Za-z0-9_.-]+' "$p" | sort -u | tr '\n' ' ')"
[ -x /opt/homebrew/bin/brew ] && say "brew search buff: $(/opt/homebrew/bin/brew search freebuff codebuff 2>&1 | tr '\n' ' ' | cut -c1-200)"
home_snapshot() {
  { ls -1A "$HOME" "$HOME/.config"; ls -1A "$HOME/Library/Application Support" "$HOME/Library/LaunchAgents" \
      "$HOME/Library/Preferences" "$HOME/Library/Caches" 2>/dev/null; ls -1 /Applications /Library/LaunchAgents /Library/LaunchDaemons /Library/PrivilegedHelperTools 2>/dev/null; } | sort
}
show_app() {
  local app="$1" k
  say "== app $app"
  for k in CFBundleIdentifier CFBundleName CFBundleDisplayName CFBundleExecutable CFBundleShortVersionString CFBundleVersion LSMinimumSystemVersion; do
    say "  $k=$(/usr/libexec/PlistBuddy -c "Print :$k" "$app/Contents/Info.plist" 2>/dev/null)"
  done
  codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier)' | while IFS= read -r l; do say "  codesign $l"; done
  say "  Frameworks: $(ls "$app/Contents/Frameworks" 2>/dev/null | tr '\n' ' ' | cut -c1-300)"
  say "  Resources: $(ls "$app/Contents/Resources" 2>/dev/null | tr '\n' ' ' | cut -c1-400)"
  [ -f "$app/Contents/Resources/app-update.yml" ] && say "  app-update.yml: $(tr '\n' ' ' < "$app/Contents/Resources/app-update.yml" | cut -c1-300)"
}
f="$WORK/freebuff-download"
r=$(curl -sSL -A "$UA" --retry 2 --max-time 900 -o "$f" -w '%{http_code} %{size_download} %{url_effective}' https://freebuff.com/api/desktop/download/mac-arm64 2>&1)
say "GET mac-arm64 -> $r; $(file -b "$f" | cut -c1-80)"
before=$(mktemp); home_snapshot > "$before"
installed=""
case "$(file -b "$f")" in
  *zlib*|*bzip2*|*Apple*|*disk*|*lzfse*|*data*)
    mnt=$(mktemp -d /tmp/dmg.XXXXXX)
    if hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$f" >/dev/null 2>&1; then
      say "dmg contents: $(ls "$mnt" | tr '\n' ' ')"
      for app in "$mnt"/*.app; do [ -d "$app" ] || continue; show_app "$app"
        [ -z "$installed" ] && ditto "$app" "/Applications/$(basename "$app")" && installed="/Applications/$(basename "$app")"; done
      hdiutil detach "$mnt" >/dev/null 2>&1
    else say "dmg did not mount"; fi ;;
  *Zip*) d=$(mktemp -d); ditto -x -k "$f" "$d"; for app in "$d"/*.app; do [ -d "$app" ] || continue; show_app "$app"
        [ -z "$installed" ] && ditto "$app" "/Applications/$(basename "$app")" && installed="/Applications/$(basename "$app")"; done ;;
esac
after=$(mktemp); home_snapshot > "$after"
say "new after install: $(comm -13 "$before" "$after" | tr '\n' ' ')"
if [ -n "$installed" ]; then
  say "== launching $installed for 45s"
  open -g "$installed" & sleep 45
  ps -axo pid,command | grep -i -E 'buff|manicode' | grep -v grep | cut -c1-220 | head -10 | while IFS= read -r l; do say "  ps $l"; done
  after2=$(mktemp); home_snapshot > "$after2"
  say "new after launch: $(comm -13 "$after" "$after2" | tr '\n' ' ')"
  for d in "$HOME"/.freebuff* "$HOME"/.codebuff* "$HOME"/.config/manicode "$HOME/Library/Application Support"/*[Bb]uff*; do [ -e "$d" ] && say "  $d: $(ls -A "$d" | head -20 | tr '\n' ' ')"; done
  pkill -f "$installed" 2>/dev/null
fi
OSQ=$(command -v osqueryi || echo /usr/local/bin/osqueryi)
[ -x "$OSQ" ] && say "osquery apps: $("$OSQ" --json "select path, bundle_identifier, bundle_short_version from apps where lower(path) like '%buff%';" 2>&1 | tr -d '\n ' | cut -c1-500)"
exit 1
