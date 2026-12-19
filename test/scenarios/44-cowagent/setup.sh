#!/bin/zsh
# COWAGENT's desktop app, the 2.3.1 dmg for this Mac's architecture from the GitHub release.
# There is no cask. Pinned, so a new release cannot move the value under the run. Never
# launched: the bundle id is what is asserted, and install_dmg prints it for the log.
#
# WARN rather than exit: the assertion names what is missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"

case "$(uname -m)" in arm64) ARCH=arm64 ;; *) ARCH=x64 ;; esac
DMG="$(mktemp /tmp/cowagent.XXXXXX).dmg"
URL="https://github.com/zhayujie/CowAgent/releases/download/2.3.1/CowAgent-2.3.1-$ARCH.dmg"
if ! retry "the CowAgent DMG" curl -fsSL -o "$DMG" "$URL"; then
  echo "WARN: the CowAgent DMG download failed ($URL)"
else
  install_dmg "$DMG" CowAgent.app || echo "WARN: the CowAgent DMG did not mount or carried no CowAgent.app"
fi
