#!/bin/bash
# jcode (1jehuang/jcode) through its curl installer, jcode.sh/install, run as the scenario
# user and then `jcode --version`. PROBE: prints what the installer left.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip || true
script=$(mktemp /tmp/jcode-install.XXXXXX)
retry "jcode's install script" curl --retry 3 -fsSLo "$script" https://jcode.sh/install \
  || { rm -f "$script"; echo "FAIL: jcode's install script did not download"; exit 1; }
chmod 644 "$script"
retry "the jcode installer" try_user "the jcode installer" \
  "DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 timeout 300 bash $script </dev/null && test -e ~/.local/bin/jcode" \
  || { rm -f "$script"; echo "FAIL: jcode did not install"; exit 1; }
rm -f "$script"
echo "--- version: $(as_user 'DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 timeout 30 ~/.local/bin/jcode --version </dev/null' 2>&1 | head -3)"
echo "--- PROBE what landed in the user's home:"
as_user 'ls -la ~/.local/bin/; ls -1d ~/.*/; find ~/.jcode -maxdepth 3 2>&1 | head -40; ls -la ~/.local/share/applications ~/.config/autostart ~/.config/systemd/user 2>&1' | sed 's/^/      /'
echo "--- PROBE jcode processes:"
ps -eo user,pid,args | grep -i jcode | grep -v grep | sed 's/^/      /' || true
exit 0
