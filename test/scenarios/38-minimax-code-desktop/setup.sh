#!/bin/bash
# PROBE ONLY, never merged: what MiniMax Code's desktop app for macOS ships. Reads the
# electron-builder feed latest-mac.yml, downloads each dmg/zip it names, installs the app,
# prints its Info.plist keys and signature, launches it once and prints what it wrote.
# Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "PROBE $*" | tee -a "$LOG" >/dev/null; echo "PROBE $*"; }
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"
BASE=https://file.cdn.minimax.io/public/minimax-agent-prod/release
WORK=$(mktemp -d)
for feed in latest-mac.yml latest.yml latest-linux.yml; do
  code=$(curl -sSL -A "$UA" --max-time 60 -o "$WORK/$feed" -w '%{http_code}' "$BASE/$feed" 2>&1)
  say "== $feed -> $code"
  [ -s "$WORK/$feed" ] && head -30 "$WORK/$feed" | sed 's/^/  /' | while IFS= read -r l; do say "$l"; done
done
if [ -x /opt/homebrew/bin/brew ]; then
  say "brew search minimax: $(/opt/homebrew/bin/brew search minimax 2>&1 | tr '\n' ' ' | cut -c1-250)"
fi

home_snapshot() {
  { ls -1A "$HOME"; ls -1A "$HOME/Library/Application Support" "$HOME/Library/LaunchAgents" \
      "$HOME/Library/Preferences" "$HOME/Library/Caches" 2>/dev/null; ls -1 /Library/LaunchAgents /Library/LaunchDaemons /Library/PrivilegedHelperTools 2>/dev/null; } | sort
}
show_app() {
  local app="$1" k
  say "== app $app"
  for k in CFBundleIdentifier CFBundleName CFBundleDisplayName CFBundleExecutable CFBundleShortVersionString CFBundleVersion LSMinimumSystemVersion; do
    say "  $k=$(/usr/libexec/PlistBuddy -c "Print :$k" "$app/Contents/Info.plist" 2>/dev/null)"
  done
  codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier)' | while IFS= read -r l; do say "  codesign $l"; done
  say "  lipo: $(lipo -archs "$app/Contents/MacOS/"* 2>&1 | head -2 | tr '\n' ' ')"
  say "  Frameworks: $(ls "$app/Contents/Frameworks" 2>/dev/null | tr '\n' ' ' | cut -c1-300)"
  say "  helpers: $(ls "$app/Contents/Library/LaunchServices" "$app/Contents/Library/LoginItems" "$app/Contents/Helpers" 2>/dev/null | tr '\n' ' ' | cut -c1-200)"
  [ -f "$app/Contents/Resources/app-update.yml" ] && say "  app-update.yml: $(tr '\n' ' ' < "$app/Contents/Resources/app-update.yml" | cut -c1-300)"
  say "  Resources bin: $(ls "$app/Contents/Resources" 2>/dev/null | tr '\n' ' ' | cut -c1-300)"
}

before=$(mktemp); home_snapshot > "$before"
# Each file the feed names, dmgs first. The feed's url values are relative to BASE.
urls=$(grep -E '^\s*-?\s*url:' "$WORK/latest-mac.yml" 2>/dev/null | sed -E 's/^.*url:[[:space:]]*//' | tr -d "'\"" | sort -u)
say "feed files: $(echo $urls)"
installed=""
for u in $urls; do
  case "$u" in http*) full="$u" ;; *) full="$BASE/$(echo "$u" | sed 's/ /%20/g')" ;; esac
  f="$WORK/$(basename "$u" | tr ' ' '_')"
  r=$(curl -sSL -A "$UA" --retry 2 --max-time 900 -o "$f" -w '%{http_code} %{size_download}' "$full" 2>&1)
  say "GET $full -> $r; $(file -b "$f" | cut -c1-80)"
  case "$u" in
    *.dmg)
      mnt=$(mktemp -d /tmp/dmg.XXXXXX)
      if hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$f" >/dev/null 2>&1; then
        say "dmg contents: $(ls "$mnt" | tr '\n' ' ')"
        for app in "$mnt"/*.app; do
          [ -d "$app" ] || continue
          show_app "$app"
          if [ -z "$installed" ]; then
            ditto "$app" "/Applications/$(basename "$app")" && installed="/Applications/$(basename "$app")"
          fi
        done
        hdiutil detach "$mnt" >/dev/null 2>&1
      else
        say "dmg did not mount"
      fi ;;
  esac
done
after=$(mktemp); home_snapshot > "$after"
say "new after install: $(comm -13 "$before" "$after" | tr '\n' ' ')"
if [ -n "$installed" ]; then
  say "== launching $installed for 40s"
  open -g "$installed" & sleep 40
  ps -axo pid,command | grep -i -E 'minimax|mcode' | grep -v grep | cut -c1-200 | head -8 | while IFS= read -r l; do say "  ps $l"; done
  after2=$(mktemp); home_snapshot > "$after2"
  say "new after launch: $(comm -13 "$after" "$after2" | tr '\n' ' ')"
  for d in "$HOME"/.minimax*; do [ -e "$d" ] && say "  $d: $(ls -A "$d" | head -15 | tr '\n' ' ')"; done
  pkill -f "$installed" 2>/dev/null
fi
OSQ=$(command -v osqueryi || echo /usr/local/bin/osqueryi)
if [ -x "$OSQ" ]; then
  say "osquery apps: $("$OSQ" --json "select path, bundle_identifier, bundle_short_version, bundle_name from apps where lower(path) like '%minimax%' or lower(bundle_identifier) like '%minimax%';" 2>&1 | tr -d '\n ' | cut -c1-400)"
fi
exit 1
