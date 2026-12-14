#!/bin/bash
# Vibe Desktop, Mistral's app for its Vibe agent, from the .deb and the AppImage its own update
# feed names (storage.googleapis.com/mistralai-ci-desktop-app/latest-linux.yml). The .deb is
# installed and not run. The AppImage is started once as the scenario user, because that is
# when it writes its .desktop entry: probe run 49363191633 (2026-12-14, 1.9.0, Ubuntu 24.04
# and Debian 12) found ~/.local/share/applications/ai.mistral.lechat.desktop.desktop after a
# 75-second start, and nothing there after the .deb's app was started the same way. The
# runner has no FUSE, so the AppImage runs with APPIMAGE_EXTRACT_AND_RUN=1.
#
# The feed carries x86_64 builds only, and no .rpm, so arm64 and dnf hosts skip. The files are
# read off the feed rather than pinned, for 27's reason.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
[ "$(pm)" = apt ] || { echo "SKIP: Vibe Desktop ships no .rpm, and the AppImage needs the .deb's dependencies"; exit 3; }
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
[ -n "$deb" ] || { rm -f "$yml"; echo "FAIL: the Vibe Desktop feed names no amd64 .deb"; exit 1; }
pkg=$(mktemp /tmp/vibe-desktop.XXXXXX.deb)
retry "$deb" curl --retry 3 -fsSLo "$pkg" "$feed/$deb" \
  || { rm -f "$pkg" "$yml"; echo "FAIL: $deb did not download"; exit 1; }
try "installing $deb" as_root_within 600 apt-get -qq install -y --no-install-recommends "$pkg" \
  || echo "WARN: Vibe Desktop did not install"
rm -f "$pkg"
echo "--- what dpkg recorded:"
dpkg -l 2>/dev/null | grep -i -E 'le-chat|vibe' || echo "      no Vibe Desktop package"
ls -1 /usr/share/applications/ai.mistral.lechat.desktop.desktop 2>&1 | sed 's/^/      /'

# The AppImage, after the .deb because the .deb's Depends are the libraries it needs too.
appimage=$(sed -n 's|^ *- url: *\(vibe-[A-Za-z0-9._-]*-x86_64-linux\.AppImage\) *$|\1|p' "$yml" | head -1)
rm -f "$yml"
[ -n "$appimage" ] || { echo "FAIL: the Vibe Desktop feed names no x86_64 AppImage"; exit 1; }
need_pkgs xvfb xauth || echo "WARN: xvfb did not install, so the AppImage cannot start"
need_user
ai=$(mktemp /tmp/vibe-desktop.XXXXXX.AppImage)
retry "$appimage" curl --retry 3 -fsSLo "$ai" "$feed/$appimage" \
  || { rm -f "$ai"; echo "FAIL: $appimage did not download"; exit 1; }
chmod 755 "$ai"
# timeout's 124 is the expected end: the app runs until it is stopped.
as_user "APPIMAGE_EXTRACT_AND_RUN=1 timeout -k 5 75 xvfb-run -a $ai --no-sandbox \
  </dev/null >/dev/null 2>&1; echo \"      the AppImage ran 75s, exit \$?\""
rm -f "$ai"
echo "--- the AppImage's own .desktop entry:"
as_user 'grep -H -E "^(Name|Exec)=" ~/.local/share/applications/ai.mistral.lechat.desktop.desktop' 2>&1 \
  | sed 's/^/      /'
exit 0
