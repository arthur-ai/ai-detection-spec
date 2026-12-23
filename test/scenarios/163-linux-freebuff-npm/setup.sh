#!/bin/bash
# Freebuff (CodebuffAI) through npm `freebuff`, which installs `freebuff`. Read off probe run
# 50871526365 on 2026-12-21: 0.2.39 on Ubuntu 24.04 x86_64 and arm64.
#
# Not run: `freebuff --version` downloads the binary into ~/.config/manicode and writes
# nothing a query reads, so running it would add a download and no witness. The package is
# the only witness here, and expected.json holds Codebuff's package absent, so a match on it
# cannot stand in.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# No major: the package's engines.node is >=16, which every image's Node satisfies.
need_node || echo "WARN: Node did not install"
retry "npm install -g freebuff" try "npm install -g freebuff" \
  sudo_maybe npm install -g --no-fund --no-audit freebuff || true
echo "--- npm: $(npm ls -g --depth=0 freebuff 2>&1 | tail -1)"
exit 0
