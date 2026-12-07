#!/bin/bash
# PROBE: Reasonix through npm `reasonix`, run as the scenario user.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_node 18 || echo "WARN: Node did not install"
out=""
note() { out="$out%0A$*"; echo "PROBE $*"; }
note "node: $(node -v 2>&1)"
retry "npm install -g reasonix" try "npm install -g reasonix" \
  sudo_maybe npm install -g --no-fund --no-audit reasonix || true
note "npm ls -g: $(sudo_maybe npm ls -g --depth=0 2>&1 | tr '\n' ' ')"
note "root: $(sudo_maybe npm root -g 2>&1); $(ls -1 "$(npm root -g)" 2>&1 | tr '\n' ' ')"
note "which: $(command -v reasonix) $(command -v dsnix)"
note "version: $(as_user 'timeout 30 reasonix --version </dev/null' 2>&1 | head -2 | tr '\n' ' ')"
note "dirs after --version: $(as_user 'ls -1d ~/.*/' 2>&1 | tr '\n' ' ')"
note "help: $(as_user 'timeout 30 reasonix --help </dev/null' 2>&1 | head -30 | tr '\n' ' ' | cut -c1-900)"
note "doctor: $(as_user 'timeout 30 reasonix doctor </dev/null' 2>&1 | head -5 | tr '\n' ' ' | cut -c1-400)"
note "dirs after doctor: $(as_user 'ls -1d ~/.*/' 2>&1 | tr '\n' ' ')"
note "run: $(as_user 'timeout 45 reasonix run "say hi" </dev/null' 2>&1 | tail -5 | tr '\n' ' ' | cut -c1-500)"
note "dirs after run: $(as_user 'ls -1d ~/.*/ ~/.config/*/ ~/.local/share/*/' 2>&1 | tr '\n' ' ')"
note "dot reasonix: $(as_user 'ls -la ~/.reasonix' 2>&1 | head -12 | tr '\n' ' ')"
echo "::warning title=probe 130 $(uname -m) $(. /etc/os-release; echo $ID$VERSION_ID)::$out"
exit 0
