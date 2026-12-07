#!/bin/bash
# PROBE: MiniMax Code through npm @minimax-ai/code, and mmx-cli as a lookalike.
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_node 24 || echo "WARN: Node did not install"
out=""
note() { out="$out%0A$*"; echo "PROBE $*"; }
note "node: $(node -v 2>&1) npm $(npm -v 2>&1)"
retry "npm" try "npm install -g @minimax-ai/code" sudo_maybe npm install -g --no-fund --no-audit \
  --ignore-scripts=false --include=optional @minimax-ai/code || true
note "npm ls -g: $(sudo_maybe npm ls -g --depth=0 2>&1 | grep -i -E 'minimax|mmx' | tr '\n' ' ')"
note "which: $(command -v mcode) $(command -v mcode-tools)"
note "version: $(as_user 'timeout 30 mcode --version </dev/null' 2>&1 | head -2 | tr '\n' ' ')"
note "dirs after --version: $(as_user 'ls -1d ~/.*/' 2>&1 | tr '\n' ' ')"
note "help: $(as_user 'timeout 30 mcode --help </dev/null' 2>&1 | head -25 | tr '\n' ' ' | cut -c1-700)"
note "print: $(as_user 'timeout 60 mcode -p "say hi" </dev/null' 2>&1 | tail -4 | tr '\n' ' ' | cut -c1-400)"
note "dirs after -p: $(as_user 'ls -1d ~/.*/ ~/.config/*/' 2>&1 | tr '\n' ' ')"
note "dot minimax: $(as_user 'ls -la ~/.minimax' 2>&1 | head -12 | tr '\n' ' ')"
retry "npm mmx" try "npm install -g mmx-cli" sudo_maybe npm install -g --no-fund --no-audit mmx-cli || true
note "mmx version: $(as_user 'timeout 30 mmx --version </dev/null' 2>&1 | head -2 | tr '\n' ' ')"
note "mmx run: $(as_user 'timeout 30 mmx text chat --message hi </dev/null' 2>&1 | tail -2 | tr '\n' ' ' | cut -c1-200)"
note "dirs after mmx: $(as_user 'ls -1d ~/.*/ ~/.config/*/' 2>&1 | tr '\n' ' ')"
echo "::warning title=probe 133 $(uname -m) $(. /etc/os-release; echo $ID$VERSION_ID)::$out"
exit 0
