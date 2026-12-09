#!/bin/zsh
# The Qoder IDE from its two casks, `qoder` and `qoder-cn` (the China edition), installed
# and not run. First read by probe run 48375103651 on 2026-12-09, 0.6.6, on macOS 26.6.2 and
# 15.7.7. Not run, because the global IDE's first launch writes ~/.qoder, the CLI's
# directory, which would be a second witness.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# THE ROW NAMES NO TAP: 22 says why each token is asserted this way.
for c in qoder qoder-cn; do
  if brew info "homebrew/core/$c" >/dev/null 2>&1; then
    echo "FAIL: homebrew/core now has a \`$c\`, which the cask's value would claim"; exit 1
  fi
done
retry qoder brew install --cask qoder || true
retry qoder-cn brew install --cask qoder-cn || true
for app in Qoder "Qoder CN"; do
  if [ -d "/Applications/$app.app" ]; then
    echo "  $app: $(plutil -extract CFBundleIdentifier raw "/Applications/$app.app/Contents/Info.plist")" \
         "$(plutil -extract CFBundleShortVersionString raw "/Applications/$app.app/Contents/Info.plist")"
  else
    echo "WARN: no /Applications/$app.app"
  fi
done
exit 0
