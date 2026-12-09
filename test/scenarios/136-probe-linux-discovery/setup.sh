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

# --- third pass: every link and the visible text of Dictator's download page ------------------
UA2='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
curl -sSL -A "$UA2" --max-time 60 -o "$WORK/d.html" https://macos-beta.telegram.org/dictator/
say "hrefs: $(grep -o -E '(href|src|data-[a-z-]*)="[^"]*"' "$WORK/d.html" | sort -u | tr '\n' ' ' | cut -c1-1200)"
say "text: $(sed -e 's/<script.*<\/script>//g; s/<[^>]*>/ /g' "$WORK/d.html" | tr -s ' \n' ' ' | cut -c1-1500)"
for u in $(grep -o -E 'href="[^"]*"' "$WORK/d.html" | sed 's/href="//; s/"$//' | grep -i -E 'dl|download|dmg|zip|release|beta|app' | sort -u | head -6); do
  case "$u" in http*) ;; /*) u="https://macos-beta.telegram.org$u" ;; *) u="https://macos-beta.telegram.org/dictator/$u" ;; esac
  say "HEAD $u: $(curl -sSIL -A "$UA2" --max-time 60 "$u" 2>&1 | tr -d '\r' | grep -i -E '^(HTTP|location|content-type|content-disposition|content-length)' | head -8 | tr '\n' ' ')"
done
# --- what landed --------------------------------------------------------------------------------
ls -1 /usr/share/applications ~/.local/share/applications 2>/dev/null | sort > "$WORK/desk1"
say "new .desktop: $(comm -13 "$WORK/desk0" "$WORK/desk1" | tr '\n' ' ')"
say "osquery deb: $(sudo osqueryi --json "select name, version from deb_packages where name like '%capy%' or name like '%openworker%' or name like '%qoder%';" 2>&1 | tr -d '\n ' | cut -c1-300)"
exit 1
