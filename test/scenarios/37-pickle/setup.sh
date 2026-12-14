#!/bin/bash
# PROBE ONLY, never merged: what Pickle's cask installs. Installs cask pickle-app, prints the
# bundle's Info.plist keys and signature, launches it, prints what the launch wrote, and
# prints what osquery reads. Also prints where pickle.com's Windows links lead. Every line
# is joined into ::warning annotations. Exits 1 on purpose: nothing is asserted yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 5 ]; do
    chunk=$(sed -n "$((i*45+1)),$((i*45+45))p" "$LOG" | cut -c1-300 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=pickle probe macOS part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"
eval "$(/opt/homebrew/bin/brew shellenv)"
brew update >/dev/null 2>&1
say "brew info --cask pickle-app: $(brew info --cask pickle-app 2>&1 | head -4 | tr '\n' ' ' | cut -c1-250)"
WORK=$(mktemp -d)
snap() {
  { ls -1 ~/Library/Application\ Support ~/Library/Group\ Containers ~/Library/Containers ~/Library/LaunchAgents ~/Library/Preferences 2>/dev/null
    ls -1a ~ 2>/dev/null; ls -1 /Library/LaunchAgents /Library/LaunchDaemons /Library/PrivilegedHelperTools 2>/dev/null; } | sort -u > "$1"
}
snap "$WORK/s0"
out=$(brew install --cask pickle-app 2>&1); say "brew install rc=$?: $(echo "$out" | tail -3 | tr '\n' ' ' | cut -c1-250)"
snap "$WORK/s1"
say "new after install: $(comm -13 "$WORK/s0" "$WORK/s1" | tr '\n' ' ' | cut -c1-280)"
for app in /Applications/*[Pp]ickle*.app; do
  [ -d "$app" ] || continue
  say "== app $app"
  for k in CFBundleIdentifier CFBundleName CFBundleExecutable CFBundleShortVersionString CFBundleVersion LSMinimumSystemVersion SUFeedURL; do
    say "  $k=$(/usr/libexec/PlistBuddy -c "Print :$k" "$app/Contents/Info.plist" 2>/dev/null)"
  done
  codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier)' | sed 's/^/  codesign /' | tee -a "$LOG"
  say "  MacOS: $(ls "$app/Contents/MacOS" 2>/dev/null | tr '\n' ' ')"
  say "  Frameworks: $(ls "$app/Contents/Frameworks" 2>/dev/null | tr '\n' ' ' | cut -c1-250)"
  say "  Library: $(ls -R "$app/Contents/Library" 2>/dev/null | tr '\n' ' ' | cut -c1-250)"
  [ -f "$app/Contents/Resources/app-update.yml" ] && say "  app-update.yml: $(tr '\n' ' ' < "$app/Contents/Resources/app-update.yml" | cut -c1-250)"
  say "== launching $app for 30s"
  open -g "$app" & sleep 30
  ps -axo pid,comm | grep -i pickle | grep -v grep | head -6 | sed 's/^/  ps /' | tee -a "$LOG"
  snap "$WORK/s2"
  say "  new after launch: $(comm -13 "$WORK/s1" "$WORK/s2" | tr '\n' ' ' | cut -c1-280)"
done
if [ -x /usr/local/bin/osqueryi ]; then
  say "osquery apps: $(/usr/local/bin/osqueryi --json "select path, bundle_identifier, bundle_short_version from apps where lower(path) like '%pickle%' or lower(bundle_identifier) like '%pickle%';" 2>&1 | tr -d '\n ' | cut -c1-280)"
  say "osquery brew: $(/usr/local/bin/osqueryi --json "select name, version, type from homebrew_packages where name like '%pickle%';" 2>&1 | tr -d '\n ' | cut -c1-280)"
  say "osquery procs: $(/usr/local/bin/osqueryi --json "select name, path from processes where lower(path) like '%pickle%';" 2>&1 | tr -d '\n ' | cut -c1-280)"
fi
pkill -f Pickle 2>/dev/null
for u in https://pickle.com/download/mac https://pickle.com/download/windows https://pickle.com/download/pc https://pickle.com/download/win https://pickle.com/download; do
  say "== HEAD chain $u"
  curl -sSIL -A "$UA" --max-time 60 "$u" 2>&1 | tr -d '\r' \
    | grep -i -E '^(HTTP|location|content-type|content-disposition|content-length|curl)' \
    | head -12 | sed 's/^/  /' | tee -a "$LOG"
done
curl -sSL -A "$UA" --max-time 60 -o "$WORK/page" https://pickle.com/ 2>/dev/null
say "pickle.com links: $(grep -o -E 'https?://[^"'"'"' <>)]*(download|\.exe|\.msi|\.msix|\.dmg)[^"'"'"' <>)]*' "$WORK/page" | sort -u | head -10 | tr '\n' ' ' | cut -c1-280)"
say "pickle.com download paths: $(grep -o -E '"/download[^"]*"' "$WORK/page" | sort -u | head -10 | tr '\n' ' ')"
exit 1
