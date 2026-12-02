#!/bin/zsh
# Pinvou Agent from its release's universal dmg, on macOS, installed and not run; first read
# by CI run 46494521450 on 2026-11-30, as 1.0.2 on macOS 26. No cask ships it (homebrew-cask,
# read that day), so the bundle id is its only witness.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
# THE VERSION COMES FROM THE LATEST RELEASE'S REDIRECT, as 95's does, so the scenario keeps
# proving the current build. The assets carry the version in their names and have no
# `latest` alias. A pin to 1.0.2, written 2026-11-30, was stale the next day, at 1.0.4.
tag=$(curl --retry 3 -fsS -o /dev/null -w '%{redirect_url}' \
  https://github.com/Pinvou/pinvou-agent/releases/latest \
  | sed -n 's|.*/releases/tag/\([A-Za-z0-9._-]*\)$|\1|p')
[ -n "$tag" ] || { echo "FAIL: the latest Pinvou Agent release did not resolve"; exit 1; }
dmg=$(mktemp /tmp/pinvou.XXXXXX)
# Through retry, for 13's reason: a CDN can reset a transfer mid-download. Running out WARNs,
# so the assertion names the missing agent.
if retry "the Pinvou Agent dmg" curl --retry 3 -fsSLo "$dmg" \
     "https://github.com/Pinvou/pinvou-agent/releases/download/$tag/pinvou-agent_${tag#v}-macos-universal.dmg"; then
  install_dmg "$dmg" pinvou3.app || echo "WARN: pinvou3.app did not install"
else
  echo "WARN: the Pinvou Agent dmg did not download"
fi
rm -f "$dmg"
exit 0
