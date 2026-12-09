#!/bin/bash
# PROBE ONLY, never merged: what Hark's macOS download serves. Follows hark.com/mac, prints
# the redirect chain, the final URL and file type, then installs what it got and prints the
# bundle's Info.plist keys, its signature, any update feed and what osquery reads. Every
# line is also joined into ::warning annotations, because the run's log is not reachable
# from where the probe is read. Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 4 ]; do
    chunk=$(sed -n "$((i*45+1)),$((i*45+45))p" "$LOG" | cut -c1-300 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=hark probe macOS part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"

if [ -x /opt/homebrew/bin/brew ]; then
  eval "$(/opt/homebrew/bin/brew shellenv)"
  brew update >/dev/null 2>&1
  say "brew search hark: $(brew search hark 2>&1 | tr '\n' ' ' | cut -c1-250)"
  say "brew info --cask hark: $(brew info --cask hark 2>&1 | head -4 | tr '\n' ' ' | cut -c1-250)"
fi

for u in https://hark.com/mac https://www.hark.com/mac https://hark.com/download/mac; do
  say "== HEAD chain $u"
  curl -sSIL -A "$UA" --max-time 60 "$u" 2>&1 | tr -d '\r' \
    | grep -i -E '^(HTTP|location|content-type|content-disposition|content-length|curl)' \
    | head -14 | sed 's/^/  /' | tee -a "$LOG"
done

WORK=$(mktemp -d)
show_app() {
  local app="$1" k v
  say "== app $app"
  for k in CFBundleIdentifier CFBundleName CFBundleExecutable CFBundleShortVersionString CFBundleVersion LSMinimumSystemVersion SUFeedURL SUPublicEDKey; do
    v=$(/usr/libexec/PlistBuddy -c "Print :$k" "$app/Contents/Info.plist" 2>/dev/null)
    say "  $k=$v"
  done
  codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|Authority|TeamIdentifier)' | sed 's/^/  codesign /' | tee -a "$LOG"
  say "  Frameworks: $(ls "$app/Contents/Frameworks" 2>/dev/null | tr '\n' ' ' | cut -c1-250)"
  say "  LaunchServices/LoginItems/Helpers: $(ls "$app/Contents/Library/LaunchServices" "$app/Contents/Library/LoginItems" "$app/Contents/Helpers" 2>/dev/null | tr '\n' ' ' | cut -c1-250)"
  [ -f "$app/Contents/Resources/app-update.yml" ] && say "  app-update.yml: $(tr '\n' ' ' < "$app/Contents/Resources/app-update.yml" | cut -c1-250)"
  local feed
  feed=$(/usr/libexec/PlistBuddy -c "Print :SUFeedURL" "$app/Contents/Info.plist" 2>/dev/null)
  if [ -n "$feed" ]; then
    say "  feed enclosures: $(curl -sSL --max-time 60 "$feed" | tr -d '\n' | grep -o -E '(<sparkle:shortVersionString>[^<]*|url="[^"]*")' | head -4 | tr '\n' ' ' | cut -c1-280)"
  fi
}

inspect() {
  local f="$1" t mnt app
  t=$(file -b "$f")
  say "file: $t; size $(stat -f %z "$f"); sha256 $(shasum -a 256 "$f" | cut -c1-16)"
  if hdiutil imageinfo "$f" >/dev/null 2>&1; then
    mnt=$(mktemp -d /tmp/dmg.XXXXXX)
    hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$f" >/dev/null || { say "dmg did not mount"; return 1; }
    say "dmg contents: $(ls "$mnt" | tr '\n' ' ')"
    for app in "$mnt"/*.app; do
      [ -d "$app" ] || continue
      ditto "$app" "/Applications/$(basename "$app")" && show_app "/Applications/$(basename "$app")"
    done
    for p in "$mnt"/*.pkg; do [ -f "$p" ] && inspect "$p"; done
    hdiutil detach "$mnt" >/dev/null 2>&1
  else
    case "$t" in
      *Zip*)
        local z; z=$(mktemp -d); ditto -x -k "$f" "$z"
        say "zip contents: $(ls "$z" | tr '\n' ' ')"
        for app in "$z"/*.app; do
          [ -d "$app" ] || continue
          ditto "$app" "/Applications/$(basename "$app")" && show_app "/Applications/$(basename "$app")"
        done ;;
      *xar*)
        say "pkg signature: $(pkgutil --check-signature "$f" 2>&1 | grep -E 'Developer ID|Status' | tr '\n' ' ' | cut -c1-250)"
        local x; x=$(mktemp -d)/x; pkgutil --expand "$f" "$x"
        say "pkg components: $(grep -h -o -E '(identifier|install-location)="[^"]*"' "$x"/Distribution "$x"/*/PackageInfo "$x"/PackageInfo 2>/dev/null | sort -u | tr '\n' ' ' | cut -c1-280)"
        local before; before=$(pkgutil --pkgs | sort)
        sudo installer -pkg "$f" -target / >/dev/null 2>&1 && say "pkg installed"
        say "new receipts: $(comm -13 <(echo "$before") <(pkgutil --pkgs | sort) | tr '\n' ' ')"
        for app in /Applications/*[Hh]ark*.app; do [ -d "$app" ] && show_app "$app"; done ;;
      *HTML*|*text*)
        say "page links: $(grep -o -E 'https?://[^"'"'"' <>)]+\.(dmg|zip|pkg|xml)[^"'"'"' <>)]*' "$f" | sort -u | head -8 | tr '\n' ' ' | cut -c1-280)"
        say "page title: $(grep -o -i '<title>[^<]*' "$f" | head -1)" ;;
    esac
  fi
}

F="$WORK/hark-mac"
final=$(curl -sSL -A "$UA" --max-time 900 --retry 2 -o "$F" -w '%{http_code} %{url_effective}' https://hark.com/mac 2>&1)
say "GET hark.com/mac -> $final"
[ -s "$F" ] && inspect "$F"
# A page rather than a file: follow its first dmg/zip/pkg link once.
if file -b "$F" | grep -q -E 'HTML|text'; then
  link=$(grep -o -E 'https?://[^"'"'"' <>)]+\.(dmg|zip|pkg)[^"'"'"' <>)]*' "$F" | head -1)
  if [ -n "$link" ]; then
    G="$WORK/hark-link"
    say "GET page link -> $(curl -sSL -A "$UA" --max-time 900 -o "$G" -w '%{http_code} %{url_effective}' "$link" 2>&1)"
    [ -s "$G" ] && inspect "$G"
  fi
fi

for app in /Applications/*[Hh]ark*.app; do
  [ -d "$app" ] || continue
  say "== launching $app for 25s"
  ls -1 ~/Library/Application\ Support ~/Library/LaunchAgents 2>/dev/null | sort > "$WORK/before"
  open -g "$app" & sleep 25
  ps -axo pid,comm | grep -i hark | grep -v grep | head -5 | sed 's/^/  ps /' | tee -a "$LOG"
  ls -1 ~/Library/Application\ Support ~/Library/LaunchAgents 2>/dev/null | sort > "$WORK/after"
  say "  new in App Support/LaunchAgents: $(comm -13 "$WORK/before" "$WORK/after" | tr '\n' ' ' | cut -c1-250)"
  say "  ~/Library/LaunchAgents: $(ls ~/Library/LaunchAgents 2>/dev/null | tr '\n' ' ' | cut -c1-200)"
  pkill -f "$app" 2>/dev/null
done

if [ -x /usr/local/bin/osqueryi ]; then
  say "osquery apps: $(/usr/local/bin/osqueryi --json "select path, bundle_identifier, bundle_short_version from apps where lower(path) like '%hark%' or lower(bundle_identifier) like '%hark%';" 2>&1 | tr -d '\n ' | cut -c1-280)"
fi
exit 1
