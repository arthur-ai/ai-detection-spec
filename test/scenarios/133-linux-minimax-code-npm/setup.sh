#!/bin/bash
# MiniMax Code (MiniMax-AI/minimax-code) through npm `@minimax-ai/code`, which installs
# `mcode`. Read off probe run 47890840351 on 2026-12-07: 0.8.5 on Ubuntu 24.04 x86_64 and
# arm64 and the four container images.
#
# Run only as `--version`, which writes nothing in the home directory; expected.json holds
# ~/.minimax-code absent, so the package is the only witness here. That directory is the
# curl installer's, 134's, on a host of its own because both routes put `mcode` on PATH.
# ALSO INSTALLED: mmx-cli, MiniMax's other npm CLI, a multimodal tool an agent calls, which
# must claim nothing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# 22, the lowest major the package's engines.node admits (>=22.19 <23 || >=24 <27); this
# installs the newest 22.
need_node 22 || echo "WARN: Node 22 did not install"
for pkg in @minimax-ai/code mmx-cli; do
  retry "npm install -g $pkg" try "npm install -g $pkg" \
    sudo_maybe npm install -g --no-fund --no-audit "$pkg" || true
done
echo "--- versions:"
for c in mcode mmx; do
  echo "      $c: $(as_user "timeout 30 $c --version </dev/null" 2>&1 | head -1)"
done
exit 0
