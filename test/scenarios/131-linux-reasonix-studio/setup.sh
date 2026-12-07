#!/bin/bash
# PROBE: Reasonix Studio's .deb or .rpm.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
out=""
note() { out="$out%0A$*"; echo "PROBE $*"; }
case "$(uname -m)" in x86_64) a=amd64 ;; aarch64) a=arm64 ;; *) exit 3 ;; esac
if [ "$(pm)" = apt ]; then ext=deb; else ext=rpm; fi
[ "$(pm)" = apt ] && { retry "apt-get update" try "apt-get update" as_root_within 180 apt-get -qq update || true; }
pkg=$(mktemp /tmp/rsx.XXXXXX.$ext)
retry "download" curl --retry 3 -fsSLo "$pkg" \
  "https://github.com/esengine/DeepSeek-Reasonix/releases/download/studio-v2.61.0/ReasonixStudio-linux-$a.$ext" || exit 1
if [ $ext = deb ]; then
  note "deb fields: $(dpkg-deb -f "$pkg" Package Version Architecture Depends 2>&1 | tr '\n' ' ')"
  note "deb files: $(dpkg-deb -c "$pkg" | awk '{print $6}' | grep -v -E '/(icons|locale)/' | head -40 | tr '\n' ' ')"
  try "install" as_root_within 600 apt-get -qq install -y --no-install-recommends "$pkg" || true
  note "dpkg -l: $(dpkg -l | grep -i reason | tr -s ' ' | tr '\n' ' ')"
else
  note "rpm name: $(rpm -qp --qf '%{NAME} %{VERSION} %{ARCH}' "$pkg" 2>&1)"
  note "rpm files: $(rpm -qlp "$pkg" 2>/dev/null | grep -v -E '/(icons|locale)/' | head -40 | tr '\n' ' ')"
  try "install" sudo_maybe dnf -y -q install "$pkg" || true
  note "rpm -qa: $(rpm -qa | grep -i reason | tr '\n' ' ')"
fi
note "desktop: $(ls -1 /usr/share/applications | grep -i reason | tr '\n' ' ')"
note "bins: $(ls -1 /usr/bin | grep -i reason | tr '\n' ' ')"
echo "::warning title=probe 131 $(uname -m) $(. /etc/os-release; echo $ID$VERSION_ID)::$out"
exit 0
