#!/bin/bash
# Paradev's desktop app from its release's .deb, package `paradev`, installed and not run.
# x86_64 only, and apt only: the release ships no arm64 Linux build and no .rpm. Its
# AppImage writes no .desktop entry and is docs/blind-spots.yaml's case.
#
# PINNED TO desktop-v2.0.19, the release the catalog entry was read at. The asset's name
# is electron-builder's `paradev-<version>-<arch>.deb`, and both spellings of the arch are
# tried because the release page could not be read where this was written.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl

[ "$(uname -m)" = x86_64 ] || { echo "SKIP: Paradev ships no $(uname -m) .deb"; exit 3; }
[ "$(pm)" = apt ] || { echo "SKIP: Paradev ships a .deb, and this host does not take one"; exit 3; }
# Fresh lists first, for 112's reason: the package's dependencies come from the archive.
retry "apt-get update" try "apt-get update" as_root_within 180 apt-get -qq update || true
pkg=$(mktemp /tmp/paradev.XXXXXX.deb)
base=https://github.com/paradevai/paradev/releases/download/desktop-v2.0.19
got=''
for arch in amd64 x64; do
  if retry "the Paradev .deb ($arch)" curl --retry 3 -fsSLo "$pkg" "$base/paradev-2.0.19-$arch.deb"; then
    got=$arch; break
  fi
done
[ -n "$got" ] || { rm -f "$pkg"; echo "FAIL: the Paradev .deb did not download"; exit 1; }
echo "--- downloaded paradev-2.0.19-$got.deb"
try "installing the Paradev .deb" \
    as_root_within 900 apt-get -qq install -y --no-install-recommends "$pkg" \
  || echo "WARN: Paradev did not install"
rm -f "$pkg"
echo "--- what dpkg recorded:"
dpkg -l 2>/dev/null | grep -i -E 'paradev|superset' || echo "      no paradev package"
ls -1 /usr/share/applications/ 2>/dev/null | grep -i -E 'paradev|superset' | sed 's/^/      /' || true
exit 0
