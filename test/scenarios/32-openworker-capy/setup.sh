#!/bin/zsh
# OpenWorker and Capy from their casks, `openworker` and `capy`, installed and not run. First
# read by probe run 48375103651 on 2026-12-09, 0.3.1 and 0.11.1, on macOS 26.6.2 and 15.7.7.
# Each cask tracks its vendor's feed, so each run installs the current release.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# THE ROW NAMES NO TAP, so each cask token is a value only while homebrew-core has no formula
# of the same name: 22 says why it is asserted this way.
for c in openworker capy; do
  if brew info "homebrew/core/$c" >/dev/null 2>&1; then
    echo "FAIL: homebrew/core now has a \`$c\`, which the cask's value would claim"; exit 1
  fi
done
# Through retry, for 13's reason: a CDN can reset a transfer mid-download. Running out WARNs,
# so the assertion names the missing agent.
retry openworker brew install --cask openworker || true
retry capy brew install --cask capy || true
for app in OpenWorker Capy; do
  if [ -d "/Applications/$app.app" ]; then
    echo "  $app: $(plutil -extract CFBundleIdentifier raw "/Applications/$app.app/Contents/Info.plist")" \
         "$(plutil -extract CFBundleShortVersionString raw "/Applications/$app.app/Contents/Info.plist")"
  else
    echo "WARN: no /Applications/$app.app"
  fi
done
exit 0
