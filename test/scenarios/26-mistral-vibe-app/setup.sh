#!/bin/zsh
# Vibe Desktop, Mistral's app for its Vibe agent, from the cask `mistral-vibe-app`, installed
# and not run. First read by CI run 46494521450 on 2026-11-30, as 1.6.0 on macOS 26.
#
# SEPARATE from 21-cli-agents-homebrew, which installs the CLI's formula `mistral-vibe`, so
# here the cask token and the bundle id are the agent's only witnesses, and expected.json
# pins both. The cask declares Apple silicon and macOS >= 13 (homebrew-cask, read
# 2026-11-30), which both labels in the scenarios.yml matrix are.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
[ "$(uname -m)" = arm64 ] || { echo "SKIP: mistral-vibe-app ships for Apple silicon only"; exit 3; }
need_brew
# THE ROW NAMES NO TAP, so the cask token is a value only while homebrew-core has no formula
# of the same name: 22 says why it is asserted this way.
if brew info homebrew/core/mistral-vibe-app >/dev/null 2>&1; then
  echo "FAIL: homebrew/core now has a \`mistral-vibe-app\`, which the cask's value would claim"; exit 1
fi
# Through retry, for 13's reason: a CDN can reset a transfer mid-download. Running out WARNs,
# so the assertion names the missing agent.
retry "mistral-vibe-app" brew install --cask mistral-vibe-app || true
if [ -d /Applications/Vibe.app ]; then
  echo "  Vibe: $(plutil -extract CFBundleIdentifier raw /Applications/Vibe.app/Contents/Info.plist)" \
       "$(plutil -extract CFBundleShortVersionString raw /Applications/Vibe.app/Contents/Info.plist)"
else
  echo "WARN: no /Applications/Vibe.app"
fi
exit 0
