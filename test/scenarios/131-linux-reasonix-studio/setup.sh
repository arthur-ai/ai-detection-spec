#!/bin/bash
# Reasonix Studio, Reasonix's Electron desktop app, from the release's .deb on apt hosts and
# its .rpm on dnf hosts, installed and not run. Read off probe run 47890099262 on 2026-12-07:
# 2.61.0 on Ubuntu 24.04 x86_64 and arm64, Debian 12, Rocky 9, Fedora 41 and Amazon Linux
# 2023. Both packages are `reasonix-studio` and write reasonix-studio-electron.desktop, the
# app under /opt/Reasonix Studio.
#
# PINNED TO studio-v2.61.0, not read off the latest redirect as 27's is: Reasonix is archived
# (its catalog entry has the date and final release), and its latest release is the CLI's
# tag, v2.61.0, whose assets carry no Studio package.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl

case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  aarch64) arch=arm64 ;;
  *) echo "SKIP: no Reasonix Studio package for $(uname -m)"; exit 3 ;;
esac
case "$(pm)" in
  apt) ext=deb ;;
  dnf) ext=rpm ;;
  *) echo "SKIP: Reasonix Studio ships a .deb and an .rpm, and this host takes neither"; exit 3 ;;
esac
# Fresh lists first, for 112's reason.
if [ "$ext" = deb ]; then
  retry "apt-get update" try "apt-get update" as_root_within 180 apt-get -qq update || true
fi
pkg=$(mktemp "/tmp/reasonix-studio.XXXXXX.$ext")
retry "the Reasonix Studio .$ext" curl --retry 3 -fsSLo "$pkg" \
  "https://github.com/esengine/DeepSeek-Reasonix/releases/download/studio-v2.61.0/ReasonixStudio-linux-$arch.$ext" \
  || { rm -f "$pkg"; echo "FAIL: the Reasonix Studio .$ext did not download"; exit 1; }
if [ "$ext" = deb ]; then
  try "installing the Reasonix Studio .deb" \
      as_root_within 600 apt-get -qq install -y --no-install-recommends "$pkg" \
    || echo "WARN: Reasonix Studio did not install"
  echo "--- what dpkg recorded:"
  dpkg -l 2>/dev/null | grep -i reasonix || echo "      no reasonix package"
else
  try "installing the Reasonix Studio .rpm" sudo_maybe dnf -y -q install "$pkg" \
    || echo "WARN: Reasonix Studio did not install"
  echo "--- what rpm recorded:"
  rpm -qa 2>/dev/null | grep -i reasonix || echo "      no reasonix package"
fi
rm -f "$pkg"
ls -1 /usr/share/applications/reasonix-studio-electron.desktop 2>&1 | sed 's/^/      /'
exit 0
