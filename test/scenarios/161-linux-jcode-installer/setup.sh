#!/bin/bash
# jcode (1jehuang/jcode) through its curl installer, jcode.sh/install, run as the scenario
# user, then `jcode --version`. Read off probe run 50871615909 on 2026-12-21: v1.11.7 on
# Ubuntu 24.04 x86_64 and arm64, Debian 12, Rocky 9, Fedora 41 and Amazon Linux 2023. It keeps
# each release under ~/.jcode/builds/ and links ~/.local/bin/jcode to the stable one; that
# link is the only witness, because ~/.jcode, which the install and `--version` both write,
# is not a value (the catalog entry says why).
#
# DO_NOT_TRACK and JCODE_NO_TELEMETRY keep the installer's funnel events, which it posts to
# telemetry.jcode.sh, out of a test run.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip || true
script=$(mktemp /tmp/jcode-install.XXXXXX)
retry "jcode's install script" curl --retry 3 -fsSLo "$script" https://jcode.sh/install \
  || { rm -f "$script"; echo "FAIL: jcode's install script did not download"; exit 1; }
chmod 644 "$script"
# Judged by what it should leave, and stopped after 300s, as 134's is. Running out exits 1:
# nothing after it can run.
retry "the jcode installer" try_user "the jcode installer" \
  "DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 timeout 300 bash $script </dev/null && test -e ~/.local/bin/jcode" \
  || { rm -f "$script"; echo "FAIL: jcode did not install"; exit 1; }
rm -f "$script"
echo "--- version: $(as_user 'DO_NOT_TRACK=1 JCODE_NO_TELEMETRY=1 timeout 30 ~/.local/bin/jcode --version </dev/null' 2>&1 | head -1)"
echo "--- what landed in the user's home:"
as_user 'ls -l ~/.local/bin/jcode; ls -1d ~/.jcode/ ~/.jcode/builds/versions/* 2>&1' | sed 's/^/      /'
exit 0
