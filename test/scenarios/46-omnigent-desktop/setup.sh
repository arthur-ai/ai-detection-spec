#!/bin/zsh
# OMNIGENT's desktop app, from omnigent.ai/download/mac, the evergreen link its release notes
# give and the one the pending `omnigent` cask points at. Never launched: the bundle id is
# what is asserted, and install_dmg prints the value the plist carries.
#
# Neither the CLI nor ~/.omnigent is installed here, so the app is the only witness.
# WARN rather than exit: the assertion names what is missing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"

DMG=$(mktemp /tmp/omnigent.XXXXXX)
if ! retry "the Omnigent DMG" curl -fsSL -o "$DMG" -w 'fetched %{url_effective}\n' \
    https://omnigent.ai/download/mac; then
  echo "WARN: the Omnigent DMG download failed"
else
  install_dmg "$DMG" Omnigent.app || echo "WARN: the Omnigent DMG did not mount or carried no Omnigent.app"
fi
rm -f "$DMG"
