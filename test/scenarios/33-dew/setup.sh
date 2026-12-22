#!/bin/zsh
# Dew from the newest zip its Sparkle appcast serves, installed and not run. First read by
# probe run 48375103651 on 2026-12-09, 0.0.243 build 283, on macOS 26.6.2 and 15.7.7.
#
# THE APPCAST, NOT A PINNED ZIP, so the scenario keeps proving the current build: each zip's
# name carries its version and build, and nothing aliases `latest`. The newest item is the
# one with the highest sparkle:version. Its only cask is in a third-party tap, which
# Homebrew refused to load untrusted in the probe, so the bundle id is the only witness.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
[ "$(uname -m)" = arm64 ] || { echo "SKIP: Dew ships for Apple silicon only"; exit 3; }
feed=$(mktemp /tmp/dew-appcast.XXXXXX)
retry "Dew's appcast" curl --retry 3 -fsSLo "$feed" https://updates.dewbrowser.com/stable/appcast.xml \
  || { echo "FAIL: Dew's appcast did not download"; exit 1; }
# One line per item, `<build> <url>`, highest build first. -I: the feed is untrusted input.
url=$(python3 -I -c '
import sys, xml.etree.ElementTree as ET
S = "{http://www.andymatuschak.org/xml-namespaces/sparkle}"
items = []
for it in ET.parse(sys.argv[1]).getroot().iter("item"):
    enc = it.find("enclosure")
    if enc is None or not enc.get("url", "").endswith(".zip"):
        continue
    build = it.findtext(S + "version") or enc.get(S + "version") or "0"
    items.append((int(build) if build.isdigit() else 0, enc.get("url")))
print(max(items)[1] if items else "")
' "$feed")
rm -f "$feed"
case "$url" in
  https://updates.dewbrowser.com/*.zip) echo "  newest: $url" ;;
  *) echo "FAIL: Dew's appcast named no zip on its own host ('$url')"; exit 1 ;;
esac
zip=$(mktemp /tmp/dew.XXXXXX)
dir=$(mktemp -d /tmp/dew.XXXXXX)
if retry "the Dew zip" curl --retry 3 -fsSLo "$zip" "$url" && ditto -x -k "$zip" "$dir" \
   && [ -d "$dir/Dew.app" ]; then
  rm -rf /Applications/Dew.app
  ditto "$dir/Dew.app" /Applications/Dew.app
  echo "  Dew: $(plutil -extract CFBundleIdentifier raw /Applications/Dew.app/Contents/Info.plist)" \
       "$(plutil -extract CFBundleShortVersionString raw /Applications/Dew.app/Contents/Info.plist)"
else
  echo "WARN: Dew.app did not install"
fi
rm -rf "$zip" "$dir"
exit 0
