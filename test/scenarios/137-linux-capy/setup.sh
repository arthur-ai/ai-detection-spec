#!/bin/bash
# Capy from the .deb its electron-builder feed names, installed and not run; read off probe
# run 48376146950 on 2026-12-09 on Ubuntu 24.04 x86_64 and arm64, 0.11.1. The feed lists an
# AppImage and a .deb and no .rpm, so a dnf host skips. The feed, latest-linux.yml or
# latest-linux-arm64.yml, names the current build, so nothing is pinned.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
[ "$(pm)" = apt ] || { echo "SKIP: Capy ships no .rpm, only a .deb"; exit 3; }
need_curl

case "$(dpkg --print-architecture 2>/dev/null)" in
  amd64) feed=latest-linux.yml ;;
  arm64) feed=latest-linux-arm64.yml ;;
  *) echo "SKIP: no Capy .deb for $(dpkg --print-architecture)"; exit 3 ;;
esac
# Fresh lists first, for 112's reason: the probe's first install without them failed.
retry "apt-get update" try "apt-get update" as_root_within 180 apt-get -qq update || true
# Ubuntu's and Debian's archives have no `capy`; if one appears, the value would claim it.
if apt-cache show capy >/dev/null 2>&1; then
  echo "FAIL: the distribution now has a package \`capy\`, which the value would claim"; exit 1
fi
name=$(curl --retry 3 -fsS "https://downloads.capy.ai/stable/$feed" \
  | sed -n 's|^ *- url: *\(capy-[A-Za-z0-9._-]*\.deb\) *$|\1|p' | head -1)
[ -n "$name" ] || { echo "FAIL: Capy's $feed named no .deb"; exit 1; }
pkg=$(mktemp /tmp/capy.XXXXXX.deb)
retry "the Capy .deb" curl --retry 3 -fsSLo "$pkg" "https://downloads.capy.ai/stable/$name" \
  || { rm -f "$pkg"; echo "FAIL: the Capy .deb did not download"; exit 1; }
try "installing the Capy .deb" \
    as_root_within 600 apt-get -qq install -y --no-install-recommends "$pkg" \
  || echo "WARN: Capy did not install"
rm -f "$pkg"
echo "--- what dpkg recorded:"
dpkg -l capy 2>/dev/null | tail -1 || echo "      no capy package"
ls -1 /usr/share/applications/capy.desktop 2>&1 | sed 's/^/      /'
exit 0
