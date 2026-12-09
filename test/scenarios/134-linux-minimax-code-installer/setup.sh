#!/bin/bash
# MiniMax Code through its curl installer, filecdn.minimax.chat/public/install.sh, run as
# the scenario user and then `mcode --version`. Read off probe run 47890840351 on
# 2026-12-07: 0.8.5 on Ubuntu 24.04 x86_64 and arm64 and the four container images. It
# installs to ~/.minimax-code (bin/, releases/<version>/, and its own Node runtime where
# the host's is too old) and writes no launcher outside it, so that directory is the only
# witness: ~/.minimax-code/bin/mcode is one level below what the enumeration reads.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip || true
script=$(mktemp /tmp/minimax-install.XXXXXX)
retry "MiniMax Code's install.sh" curl --retry 3 -fsSLo "$script" \
  https://filecdn.minimax.chat/public/install.sh \
  || { rm -f "$script"; echo "FAIL: MiniMax Code's install.sh did not download"; exit 1; }
chmod 644 "$script"
# Retried as a whole, judged by what it should leave: a CDN can reset a transfer mid-run.
# RUNNING OUT EXITS 1, not WARN: install.sh's main() creates ~/.minimax-code and its lock
# directory at stage 1, before it downloads Node or the package, so a failed run leaves this
# scenario's only witness and the assertion would pass on it.
retry "MiniMax Code's installer" try_user "MiniMax Code's installer" \
  "timeout 300 bash $script </dev/null && test -x ~/.minimax-code/bin/mcode" \
  || { rm -f "$script"; echo "FAIL: MiniMax Code did not install"; exit 1; }
rm -f "$script"
echo "--- version: $(as_user 'timeout 30 ~/.minimax-code/bin/mcode --version </dev/null' 2>&1 | head -1)"
exit 0
