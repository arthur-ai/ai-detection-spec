#!/bin/bash
# PROBE ONLY, never merged: what OpenWorker, Capy and Qoder serve on Linux. Lists release
# assets and update feeds, installs a .deb or .rpm where one exists, unpacks a tarball to read
# its layout, and prints what osquery reads. Every line is also joined into ::warning
# annotations. Exits 1 on purpose: there is nothing to assert yet.
set -u
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 9 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-320 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=probe Linux $(uname -m) part $((i+1))::$chunk"
    i=$((i+1))
  done
}
trap emit EXIT
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
arch=$(dpkg --print-architecture)
say "runner: $(. /etc/os-release; echo "$PRETTY_NAME") $(uname -m)"
WORK=$(mktemp -d)
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk0"

# --- fifth pass: the download link in Dictator's page script -------------------------------
UA2='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
curl -sSL -A "$UA2" --max-time 60 -o "$WORK/d.html" https://macos-beta.telegram.org/dictator/
js=$(grep -o -E 'src="[^"]*\.js"' "$WORK/d.html" | head -1 | sed 's/src="\.\.//; s/"$//')
curl -sSL -A "$UA2" --max-time 60 -o "$WORK/d.js" "https://macos-beta.telegram.org$js"
say "js $js: $(stat -c %s "$WORK/d.js") bytes"
say "urls: $(grep -o -E 'https?://[A-Za-z0-9./_?=&%-]+' "$WORK/d.js" | sort -u | grep -v -E 'w3.org|reactjs|github.com/facebook' | head -40 | tr '\n' ' ' | cut -c1-1500)"
say "dmg/zip/pkg strings: $(grep -o -E '[A-Za-z0-9./_:-]*\.(dmg|zip|pkg)\b' "$WORK/d.js" | sort -u | head -20 | tr '\n' ' ')"
say "dictator context: $(grep -o -E '.{0,80}[Dd]ictator.{0,120}' "$WORK/d.js" | grep -i -E 'dl|download|http|\.dmg|href|url' | head -8 | tr '\n' ' ' | cut -c1-1500)"
for u in $(grep -o -E 'https?://[A-Za-z0-9./_?=&%-]+' "$WORK/d.js" | sort -u | grep -i -E 'dictator|\.dmg|/dl/|download|osx|macos' | head -6); do
  say "HEAD $u: $(curl -sSIL -A "$UA2" --max-time 60 "$u" 2>&1 | tr -d '\r' | grep -i -E '^(HTTP|location|content-type|content-disposition|content-length)' | head -8 | tr '\n' ' ')"
done
for u in https://telegram.org/dl/macos/dictator https://macos-beta.telegram.org/dictator/download https://osx.telegram.org/updates/dictator.xml; do
  say "HEAD $u: $(curl -sSIL -A "$UA2" --max-time 60 "$u" 2>&1 | tr -d '\r' | grep -i -E '^(HTTP|location|content-type|content-disposition|content-length)' | head -8 | tr '\n' ' ')"
done
# --- what landed --------------------------------------------------------------------------------
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk1"
say "new .desktop: $(comm -13 "$WORK/desk0" "$WORK/desk1" | tr '\n' ' ')"
say "osquery deb: $(sudo osqueryi --json "select name, version from deb_packages where name like '%capy%' or name like '%openworker%' or name like '%qoder%';" 2>&1 | tr -d '\n ' | cut -c1-300)"
exit 1
