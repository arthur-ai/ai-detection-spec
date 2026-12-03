#!/bin/bash
# Pinvou Agent from its release's .deb, installed and not run; read off probe run 46485669897
# on 2026-11-30 on Ubuntu 24.04 x86_64 and arm64. The release ships a .deb for x64, arm64
# and loong64 and no .rpm, so a dnf host skips. The version comes from the latest release's
# redirect, for 27's reason.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
[ "$(pm)" = apt ] || { echo "SKIP: Pinvou Agent ships no .rpm, only a .deb"; exit 3; }
need_curl

case "$(dpkg --print-architecture 2>/dev/null)" in
  amd64) arch=x64 ;;
  arm64) arch=arm64 ;;
  *) echo "SKIP: no Pinvou Agent .deb for $(dpkg --print-architecture)"; exit 3 ;;
esac
# BOTH APT STEPS ARE BOUNDED. Main runs 47144584632 and 47164753296 hung on x86 until the job's
# 30 minutes cancelled it, with no output: try holds output until its command ends, and the
# only orphans named were setup.sh, so the hung process ran as root, under sudo. The bound
# turns that into a failure that prints how far apt got.
# Fresh lists first, for 112's reason: the probe's install without them failed on a 404 for
# libspeex1, a dependency, on both architectures.
retry "apt-get update" try "apt-get update" sudo_maybe timeout -k 30 180 apt-get -qq update || true
tag=$(curl --retry 3 -fsS -o /dev/null -w '%{redirect_url}' \
  https://github.com/Pinvou/pinvou-agent/releases/latest \
  | sed -n 's|.*/releases/tag/\([A-Za-z0-9._-]*\)$|\1|p')
[ -n "$tag" ] || { echo "FAIL: the latest Pinvou Agent release did not resolve"; exit 1; }
pkg=$(mktemp /tmp/pinvou.XXXXXX.deb)
retry "the Pinvou Agent .deb" curl --retry 3 -fsSLo "$pkg" \
  "https://github.com/Pinvou/pinvou-agent/releases/download/$tag/pinvou-agent_${tag#v}-linux-$arch.deb" \
  || { rm -f "$pkg"; echo "FAIL: the Pinvou Agent .deb did not download"; exit 1; }
# No Recommends: they are LibreOffice, a JRE, pandoc and tesseract, 582 packages against 237
# in an amd64 ubuntu:24.04 simulation, and nothing reads them. The frontend goes through env
# because sudo drops an exported one, and a debconf question then waits on no terminal.
try "installing the Pinvou Agent .deb" sudo_maybe timeout -k 30 600 \
    env DEBIAN_FRONTEND=noninteractive apt-get -qq install -y --no-install-recommends "$pkg" \
  || echo "WARN: Pinvou Agent did not install"
rm -f "$pkg"
echo "--- what dpkg recorded:"
dpkg -l 2>/dev/null | grep -i pinvou || echo "      no pinvou package"
ls -1 /usr/share/applications/pinvou3.desktop 2>&1 | sed 's/^/      /'
exit 0
