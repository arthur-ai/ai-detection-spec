#!/bin/bash
# Vibe Desktop, Mistral's app for its Vibe agent, from the .deb its own update feed names
# (storage.googleapis.com/mistralai-ci-desktop-app/latest-linux.yml), installed and not run.
# The feed carries an x86_64 .deb and AppImage and nothing for arm64 or dnf, so those hosts
# skip. The file is read off the feed rather than pinned, for 27's reason.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
[ "$(pm)" = apt ] || { echo "SKIP: Vibe Desktop ships no .rpm, only a .deb and an AppImage"; exit 3; }
[ "$(dpkg --print-architecture 2>/dev/null)" = amd64 ] \
  || { echo "SKIP: Vibe Desktop ships no Linux build for $(dpkg --print-architecture)"; exit 3; }
need_curl

feed=https://storage.googleapis.com/mistralai-ci-desktop-app
# Fresh lists first, for 112's reason.
retry "apt-get update" try "apt-get update" as_root_within 180 apt-get -qq update || true
yml=$(mktemp)
retry "the Vibe Desktop feed" curl --retry 3 -fsSLo "$yml" "$feed/latest-linux.yml" \
  || { rm -f "$yml"; echo "FAIL: the Vibe Desktop feed did not download"; exit 1; }
deb=$(sed -n 's|^ *- url: *\(vibe-[A-Za-z0-9._-]*-amd64-linux\.deb\) *$|\1|p' "$yml" | head -1)
rm -f "$yml"
[ -n "$deb" ] || { echo "FAIL: the Vibe Desktop feed names no amd64 .deb"; exit 1; }
pkg=$(mktemp /tmp/vibe-desktop.XXXXXX.deb)
retry "$deb" curl --retry 3 -fsSLo "$pkg" "$feed/$deb" \
  || { rm -f "$pkg"; echo "FAIL: $deb did not download"; exit 1; }
try "installing $deb" as_root_within 600 apt-get -qq install -y --no-install-recommends "$pkg" \
  || echo "WARN: Vibe Desktop did not install"
rm -f "$pkg"
echo "--- what dpkg recorded:"
dpkg -l 2>/dev/null | grep -i -E 'le-chat|vibe' || echo "      no Vibe Desktop package"
ls -1 /usr/share/applications/ai.mistral.lechat.desktop.desktop 2>&1 | sed 's/^/      /'
exit 0
