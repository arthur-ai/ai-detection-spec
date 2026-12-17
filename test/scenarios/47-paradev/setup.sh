#!/bin/zsh
# Paradev on macOS: the cask `paradev` in homebrew-cask, whose Paradev.app is installed and
# not run, so ~/.paradev is not written (48 starts the app and reads it). The bundle id is
# electron-builder's appId, com.superset.desktop, kept from before the product's rename.
setopt nullglob
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
# THE ROW NAMES NO TAP, so the cask token is a value only while homebrew-core has no formula
# of that name: 22 says why it is asserted this way.
if brew info homebrew/core/paradev >/dev/null 2>&1; then
  echo "FAIL: homebrew/core/paradev now exists, which the cask's value would claim"; exit 1
fi
# Through retry, for 13's reason. Running out WARNs, so the assertion names the missing agent.
retry "the paradev cask" brew install --cask paradev || true
# What the install wrote, read off the bundle rather than assumed.
for key in CFBundleIdentifier CFBundleShortVersionString CFBundleExecutable; do
  plutil -extract "$key" raw /Applications/Paradev.app/Contents/Info.plist 2>&1 | sed "s/^/  $key /"
done
exit 0
