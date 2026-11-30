#!/bin/zsh
# Pinvou Agent from its release's universal dmg, on macOS, installed and not run; read off
# probe run 46485669897 on 2026-11-30. No cask ships it (homebrew-cask, read that day), so
# the bundle id is its only witness. Pinned to the release the probe read, because the
# release names its assets with their version and has no `latest` alias for them.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
dmg=$(mktemp /tmp/pinvou.XXXXXX)
# Through retry, for 13's reason: a CDN can reset a transfer mid-download. Running out WARNs,
# so the assertion names the missing agent.
if retry "the Pinvou Agent dmg" curl --retry 3 -fsSLo "$dmg" \
     https://github.com/Pinvou/pinvou-agent/releases/download/v1.0.2/pinvou-agent_1.0.2-macos-universal.dmg; then
  install_dmg "$dmg" pinvou3.app || echo "WARN: pinvou3.app did not install"
else
  echo "WARN: the Pinvou Agent dmg did not download"
fi
rm -f "$dmg"
exit 0
