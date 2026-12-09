#!/bin/zsh
# HARK's desktop app, from the download hark.com/mac links. There is no cask. The page is
# read at run time for its .dmg link, so a moved file shows up as a WARN naming the page
# rather than a 404 on a URL typed here. Never launched: the bundle id is what is asserted.
#
# WARN rather than exit: the assertion names what is missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"

# A BROWSER'S USER AGENT. Run 48351213246 fetched the page with curl's own and found no
# .dmg link in it; probe run 48349117558 sent this one and found Hark.dmg.
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
PAGE=/tmp/hark-page.html
DMG=/tmp/hark.dmg
URL=""
if retry "the hark.com/mac page" curl -fsSL -A "$UA" -o "$PAGE" https://hark.com/mac; then
  URL=$(grep -o -E 'https://[^"'"'"' <>)\\]+\.dmg' "$PAGE" | head -1)
fi
if [ -z "$URL" ]; then
  # What the page was, so the next miss names its cause.
  echo "WARN: hark.com/mac linked no .dmg, so Hark was not installed:" \
    "$(wc -c < "$PAGE" 2>/dev/null) bytes, $(grep -o -i '<title>[^<]*' "$PAGE" 2>/dev/null | head -1)," \
    "$(grep -o -i 'dmg' "$PAGE" 2>/dev/null | wc -l | tr -d ' ') mentions of dmg"
elif ! retry "the Hark DMG" curl -fsSL -A "$UA" -o "$DMG" "$URL"; then
  echo "WARN: the Hark DMG download failed ($URL)"
else
  install_dmg "$DMG" Hark.app || echo "WARN: the Hark DMG did not mount or carried no Hark.app"
fi
