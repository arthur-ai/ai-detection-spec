#!/bin/bash
# Reasonix (esengine/DeepSeek-Reasonix) through npm `reasonix`, installed and not run. Read
# off probe run 47890099262 on 2026-12-07: 2.61.0, the final release, on Ubuntu 24.04 x86_64
# and arm64 and the four container images. The package is a launcher whose optional
# dependencies are the @reasonix/cli-<platform> binaries, nested under it, so the one
# top-level name is the only npm row.
#
# NOT RUN, because `reasonix --version` already writes ~/.reasonix (the probe read it on
# every image), and that directory would be a second witness here: expected.json holds it
# absent. 132-windows-reasonix and 29-reasonix read the directory.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# 18, the package's declared engines.node; the probe ran it on 18 and 22.
need_node 18 || echo "WARN: Node did not install"
retry "npm install -g reasonix" try "npm install -g reasonix" \
  sudo_maybe npm install -g --no-fund --no-audit reasonix || true
echo "--- what npm recorded:"
sudo_maybe npm ls -g --depth=0 2>&1 | grep -i reasonix | sed 's/^/      /' || echo "      no reasonix"
exit 0
