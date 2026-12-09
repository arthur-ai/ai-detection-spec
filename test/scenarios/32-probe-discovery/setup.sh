#!/bin/bash
# PROBE ONLY, never merged: what OpenWorker, Capy, Qoder (IDE, both casks), Dew and Telegram's
# Dictator serve on macOS. Installs each, prints its Info.plist keys and what osquery reads,
# launches each for a short while and prints what it wrote under the home. Every line is also
# joined into ::warning annotations, because the run's log is not reachable from where the
# probe is read. Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 9 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-320 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=probe macOS part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
say "runner: macOS $(sw_vers -productVersion) $(uname -m)"
WORK=$(mktemp -d)

show_app() {
  local app="$1" k v
  say "== app $app"
  for k in CFBundleIdentifier CFBundleExecutable CFBundleShortVersionString CFBundleVersion LSMinimumSystemVersion SUFeedURL; do
    v=$(/usr/libexec/PlistBuddy -c "Print :$k" "$app/Contents/Info.plist" 2>/dev/null)
    say "  $k=$v"
  done
  say "  codesign: $(codesign -dv --verbose=2 "$app" 2>&1 | grep -E '^(Identifier|TeamIdentifier|Authority=Developer)' | tr '\n' ' ' | cut -c1-200)"
  say "  Helpers/MacOS: $(ls "$app/Contents/Helpers" "$app/Contents/MacOS" 2>/dev/null | tr '\n' ' ' | cut -c1-200)"
  [ -f "$app/Contents/Resources/app-update.yml" ] && say "  app-update.yml: $(tr '\n' ' ' < "$app/Contents/Resources/app-update.yml" | cut -c1-200)"
  [ -f "$app/Contents/Resources/app/product.json" ] && say "  product.json: $(grep -o -E '"(dataFolderName|applicationName|darwinBundleIdentifier|nameShort|win32AppId|win32x64UserAppId|linuxIconName|urlProtocol|updateUrl)": *"[^"]*"' "$app/Contents/Resources/app/product.json" | tr '\n' ' ' | cut -c1-300)"
}

inspect() {
  local f="$1" t mnt app z
  t=$(file -b "$f")
  say "file: $t; size $(stat -f %z "$f")"
  if hdiutil imageinfo "$f" >/dev/null 2>&1; then
    mnt=$(mktemp -d /tmp/dmg.XXXXXX)
    hdiutil attach -nobrowse -readonly -mountpoint "$mnt" "$f" >/dev/null || { say "dmg did not mount"; return 1; }
    say "dmg contents: $(ls "$mnt" | tr '\n' ' ')"
    for app in "$mnt"/*.app; do [ -d "$app" ] && ditto "$app" "/Applications/$(basename "$app")"; done
    hdiutil detach "$mnt" >/dev/null 2>&1
  else
    case "$t" in
      *Zip*) z=$(mktemp -d); ditto -x -k "$f" "$z"; say "zip contents: $(ls "$z" | tr '\n' ' ')"
             for app in "$z"/*.app; do [ -d "$app" ] && ditto "$app" "/Applications/$(basename "$app")"; done ;;
      *HTML*|*text*|*XML*)
        say "page links: $(grep -o -E 'https?://[^"'"'"' <>)]+\.(dmg|zip|pkg)[^"'"'"' <>)]*' "$f" | sort -u | head -8 | tr '\n' ' ' | cut -c1-300)"
        say "relative links: $(grep -o -E 'href="[^"]*\.(dmg|zip|pkg)[^"]*"' "$f" | sort -u | head -6 | tr '\n' ' ' | cut -c1-300)"
        say "page title: $(grep -o -i '<title>[^<]*' "$f" | head -1)" ;;
    esac
  fi
}

ls -1 /Applications | sort > "$WORK/apps0"

# --- Homebrew casks -------------------------------------------------------------------------
eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv)"
export HOMEBREW_NO_AUTO_UPDATE=1 HOMEBREW_NO_INSTALL_CLEANUP=1
brew update >/dev/null 2>&1
for c in openworker capy qoder qoder-cn; do
  say "== cask $c: $(brew info --cask "$c" 2>&1 | head -3 | tr '\n' ' ' | cut -c1-220)"
  s=$(date +%s)
  if brew install --cask "$c" >"$WORK/brew-$c.log" 2>&1; then say "  installed in $(( $(date +%s) - s ))s"
  else say "  FAILED: $(tail -4 "$WORK/brew-$c.log" | tr '\n' ' ' | cut -c1-250)"; fi
done
say "brew search dictator/dew: $(brew search dictator 2>&1 | tr '\n' ' ' | cut -c1-120) / $(brew search --cask dew 2>&1 | tr '\n' ' ' | cut -c1-120)"
say "homebrew-core formula capy/qoder/openworker/dew: $(for n in capy qoder openworker dew; do brew info --formula "$n" >/dev/null 2>&1 && echo "$n=yes" || echo "$n=no"; done | tr '\n' ' ')"

# --- Dew, from its Sparkle appcast ---------------------------------------------------------------
say "== Dew appcast"
curl -sSL --max-time 60 -o "$WORK/appcast.xml" https://updates.dewbrowser.com/stable/appcast.xml
say "  http: $(curl -sS -o /dev/null -w '%{http_code}' --max-time 60 https://updates.dewbrowser.com/stable/appcast.xml)"
say "  enclosures: $(tr -d '\n' < "$WORK/appcast.xml" | grep -o -E '(<sparkle:version>[^<]*|<sparkle:shortVersionString>[^<]*|url="[^"]*"|sparkle:version="[^"]*"|sparkle:shortVersionString="[^"]*"|<sparkle:minimumSystemVersion>[^<]*)' | head -12 | tr '\n' ' ' | cut -c1-320)"
say "  item count: $(grep -c '<item>' "$WORK/appcast.xml")"
dew=$(tr -d '\n' < "$WORK/appcast.xml" | grep -o -E 'url="[^"]*\.zip"' | head -1 | sed 's/url="//; s/"$//')
say "  first zip: $dew"
if [ -n "$dew" ]; then
  curl -sSL --retry 2 --max-time 900 -o "$WORK/dew.zip" "$dew" && inspect "$WORK/dew.zip"
fi
brew tap computer-agent-labs/tap >/dev/null 2>&1 && say "  tap cask dew: $(brew info --cask computer-agent-labs/tap/dew 2>&1 | head -3 | tr '\n' ' ' | cut -c1-200)"

# --- Dictator -----------------------------------------------------------------------------------
for u in https://macos-beta.telegram.org/dictator https://macos-beta.telegram.org/dictator/ https://macos.telegram.org/dictator/; do
  say "== HEAD chain $u"
  curl -sSIL -A "$UA" --max-time 60 "$u" 2>&1 | tr -d '\r' \
    | grep -i -E '^(HTTP|location|content-type|content-disposition|content-length|curl)' \
    | head -10 | sed 's/^/  /' | tee -a "$LOG"
done
F="$WORK/dictator"
say "GET dictator -> $(curl -sSL -A "$UA" --max-time 900 -o "$F" -w '%{http_code} %{url_effective}' https://macos-beta.telegram.org/dictator/ 2>&1)"
[ -s "$F" ] && inspect "$F"
if [ -s "$F" ] && file -b "$F" | grep -q -E 'HTML|text|XML'; then
  link=$(grep -o -E 'https?://[^"'"'"' <>)]+\.(dmg|zip|pkg)[^"'"'"' <>)]*' "$F" | head -1)
  [ -z "$link" ] && rel=$(grep -o -E 'href="[^"]*\.(dmg|zip|pkg)[^"]*"' "$F" | head -1 | sed 's/href="//; s/"$//') \
    && [ -n "$rel" ] && link="https://macos-beta.telegram.org${rel#.}" && case "$rel" in /*) ;; *) link="https://macos-beta.telegram.org/dictator/$rel" ;; esac
  if [ -n "${link:-}" ]; then
    G="$WORK/dictator-link"
    say "GET dictator link $link -> $(curl -sSL -A "$UA" --max-time 900 -o "$G" -w '%{http_code} %{url_effective}' "$link" 2>&1)"
    [ -s "$G" ] && inspect "$G"
  fi
fi

# --- what landed --------------------------------------------------------------------------------
ls -1 /Applications | sort > "$WORK/apps1"
new=$(comm -13 "$WORK/apps0" "$WORK/apps1")
say "new apps: $(echo "$new" | tr '\n' ' ')"
echo "$new" | while read -r a; do [ -n "$a" ] && [ -d "/Applications/$a" ] && show_app "/Applications/$a"; done
say "osquery apps: $(/usr/local/bin/osqueryi --json "select path, bundle_identifier, bundle_short_version from apps where lower(path) like '%openworker%' or lower(path) like '%capy%' or lower(path) like '%qoder%' or lower(path) like '%dew%' or lower(path) like '%dictator%';" 2>&1 | tr -d '\n ' | cut -c1-600)"
say "osquery brew: $(/usr/local/bin/osqueryi --json "select name, type, version from homebrew_packages where name in ('openworker','capy','qoder','qoder-cn','dew');" 2>&1 | tr -d '\n ' | cut -c1-400)"

# --- launched, one at a time --------------------------------------------------------------------
snap() { { ls -1a ~; ls -1 ~/Library/Application\ Support ~/Library/LaunchAgents ~/Library/Containers 2>/dev/null; ls -1a ~/.local/bin 2>/dev/null; } | sort -u; }
echo "$new" | while read -r a; do
  [ -n "$a" ] && [ -d "/Applications/$a" ] || continue
  snap > "$WORK/before"
  open -g "/Applications/$a" 2>/dev/null & sleep 40
  say "== launched $a: procs $(ps -axo comm | grep -F "/Applications/$a" | sed 's|.*/Contents/||' | sort -u | head -6 | tr '\n' ' ' | cut -c1-200)"
  snap > "$WORK/after"
  say "  new under ~, App Support, LaunchAgents, Containers, ~/.local/bin: $(comm -13 "$WORK/before" "$WORK/after" | tr '\n' ' ' | cut -c1-300)"
  pkill -f "/Applications/$a" 2>/dev/null; sleep 3
done
say "home dotdirs at end: $(ls -1a ~ | grep '^\.' | tr '\n' ' ' | cut -c1-300)"
exit 1
