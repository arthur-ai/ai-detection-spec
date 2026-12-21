#!/bin/zsh
# Moonshot's Kimi desktop app, which carries Kimi Work, through Homebrew's `kimi` cask. The
# cask unwraps Kimi.app from the dmg's Kimi Installer.app and moves it to /Applications.
# Probe run 50871740595 installed 3.2.33 this way and read com.moonshot.kimichat.
#
# Not launched: on macos-26 a 60-second launch wrote nothing a query reads.
# The cask declares arm64 and macOS >= 12, which both runner labels are.
#
# WARN rather than exit: the assertion names what is missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
need_brew
retry "brew install --cask kimi" brew install --cask kimi || echo "WARN: the kimi cask did not install"
for key in CFBundleIdentifier CFBundleShortVersionString; do
  plutil -extract "$key" raw /Applications/Kimi.app/Contents/Info.plist 2>&1 | sed "s/^/  $key /"
done
exit 0
