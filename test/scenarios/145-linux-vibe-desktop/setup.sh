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
# ---- PROBE ONLY, never merged: what the app and the AppImage write when started -------------
set +e
LOG=$(mktemp)
say() { echo "$*" | tee -a "$LOG"; }
emit() {
  local i=0 chunk
  while [ $i -lt 9 ]; do
    chunk=$(sed -n "$((i*40+1)),$((i*40+40))p" "$LOG" | cut -c1-320 | sed 's/%/%25/g' | awk 'BEGIN{ORS="%0A"} {print}')
    [ -n "$chunk" ] && echo "::warning title=probe vibe $(. /etc/os-release; echo $ID-$VERSION_ID) part $((i+1))::$chunk"
    i=$((i+1))
  done
}
say "runner: $(. /etc/os-release; echo "$PRETTY_NAME") $(uname -m)"
say "dpkg: $(dpkg-query -W -f='${Package} ${Version} ${Status}\n' le-chat-desktop 2>&1)"
say "deb files: $(dpkg -L le-chat-desktop 2>/dev/null | grep -E '\.desktop$|^/usr/bin|^/opt/[^/]*$|apparmor' | tr '\n' ' ')"
say "usr/bin: $(ls -l /usr/bin/le-chat-desktop 2>&1)"
say "desktop Exec/Name: $(grep -E '^(Name|Exec|StartupWMClass)=' /usr/share/applications/ai.mistral.lechat.desktop.desktop 2>&1 | tr '\n' ' ')"
say "osquery deb: $(sudo_maybe osqueryi --json "select name, version, status from deb_packages where name like '%chat%' or name like '%vibe%';" 2>&1 | tr -d '\n ' | cut -c1-300)"
need_pkgs xvfb xauth dbus-x11 || need_pkgs xvfb xauth
need_user
home=$(getent passwd "$SCENARIO_USER" | cut -d: -f6)
snap() { sudo_maybe find "$1" -mindepth 1 -maxdepth 3 -not -path '*/.cache/*' 2>/dev/null | sort; }
snap "$home" > /tmp/h0
as_user 'timeout -k 5 75 xvfb-run -a /opt/Vibe/le-chat-desktop --no-sandbox </dev/null >/tmp/vibe-run.log 2>&1; echo "exit $?"' 2>&1 | tee -a "$LOG"
snap "$home" > /tmp/h1
say "deb app wrote: $(comm -13 /tmp/h0 /tmp/h1 | sed "s|$home|~|" | head -40 | tr '\n' ' ')"
say "app log: $(tail -c 600 /tmp/vibe-run.log 2>/dev/null | tr '\n' ' ')"
# The AppImage, for a second user so the two runs do not mix.
SCENARIO_USER=erin need_user
ehome=$(getent passwd erin | cut -d: -f6)
ai=$(mktemp /tmp/vibe.XXXXXX.AppImage)
v=$(curl -fsS https://storage.googleapis.com/mistralai-ci-desktop-app/latest-linux.yml | sed -n 's/^version: *//p')
curl --retry 3 -fsSLo "$ai" "https://storage.googleapis.com/mistralai-ci-desktop-app/vibe-$v-x86_64-linux.AppImage" && chmod 755 "$ai"
say "AppImage $v: $(stat -c %s "$ai" 2>&1) bytes"
ls -1 /usr/share/applications | sort > /tmp/d0
snap "$ehome" > /tmp/e0
SCENARIO_USER=erin as_user "APPIMAGE_EXTRACT_AND_RUN=1 timeout -k 5 75 xvfb-run -a $ai --no-sandbox </dev/null >/tmp/vibe-ai.log 2>&1; echo \"exit \$?\"" 2>&1 | tee -a "$LOG"
snap "$ehome" > /tmp/e1
ls -1 /usr/share/applications | sort > /tmp/d1
say "AppImage wrote: $(comm -13 /tmp/e0 /tmp/e1 | sed "s|$ehome|~|" | head -40 | tr '\n' ' ')"
say "new system .desktop: $(comm -13 /tmp/d0 /tmp/d1 | tr '\n' ' ')"
say "any .desktop under erin: $(sudo_maybe find "$ehome" -name '*.desktop' 2>/dev/null | tr '\n' ' ')"
say "AppImage log: $(tail -c 600 /tmp/vibe-ai.log 2>/dev/null | tr '\n' ' ')"
rm -f "$ai"
emit
exit 0
