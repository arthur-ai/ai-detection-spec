#!/bin/zsh
# Raycast Agents on macOS: the cask `raycast-agents` in homebrew-cask, whose Raycast Agents.app
# is installed and not run. Apple silicon and macOS 26 only, which requires.json holds.
#
# THE RAYCAST LAUNCHER BESIDE IT, as the negative control: the cask `raycast`, whose app is
# com.raycast.macos, the namespace this entry's bundle id shares. expected.json asserts it
# installed, and must_find, which a scenario finds exactly, asserts it claims nothing.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# THE ROW NAMES NO TAP, so the cask token is a value only while homebrew-core has no formula
# of that name: 22 says why it is asserted this way.
if brew info homebrew/core/raycast-agents >/dev/null 2>&1; then
  echo "FAIL: homebrew/core/raycast-agents now exists, which the cask's value would claim"; exit 1
fi
# Through retry, for 13's reason. Running out WARNs, so the assertion names what is missing.
retry "the raycast-agents cask" brew install --cask raycast-agents || true
retry "the raycast cask" brew install --cask raycast || true
# What the installs wrote, read off each bundle rather than assumed.
for app in "/Applications/Raycast Agents.app" /Applications/Raycast.app; do
  echo "--- $app"
  for key in CFBundleIdentifier CFBundleShortVersionString CFBundleExecutable; do
    plutil -extract "$key" raw "$app/Contents/Info.plist" 2>&1 | sed "s/^/  $key /"
  done
done
exit 0
