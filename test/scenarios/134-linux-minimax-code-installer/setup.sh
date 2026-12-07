#!/bin/bash
# PROBE: MiniMax Code's curl installer, run as the scenario user.
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip unzip >/dev/null 2>&1 || true
out=""
note() { out="$out%0A$*"; echo "PROBE $*"; }
before=$(as_user 'ls -1d ~/.*/' 2>&1 | tr '\n' ' ')
curl --retry 3 -fsSL https://filecdn.minimax.chat/public/install.sh -o /tmp/mm-install.sh; chmod 644 /tmp/mm-install.sh
note "install.sh $(wc -c </tmp/mm-install.sh) bytes; refs: $(grep -o -E '(HOME|~)/[A-Za-z0-9._/${}-]+|https://[A-Za-z0-9./_-]+' /tmp/mm-install.sh | sort -u | head -20 | tr '\n' ' ')"
note "install: $(as_user 'timeout 300 bash /tmp/mm-install.sh </dev/null' 2>&1 | tail -6 | tr '\n' ' ' | cut -c1-600)"
note "before: $before"
note "after: $(as_user 'ls -1d ~/.*/' 2>&1 | tr '\n' ' ')"
note "tree: $(as_user 'find ~/.minimax-code -maxdepth 3' 2>&1 | head -25 | tr '\n' ' ')"
note "local bin: $(as_user 'ls -la ~/.local/bin' 2>&1 | tr '\n' ' ' | cut -c1-400)"
note "version: $(as_user 'PATH=$HOME/.minimax-code/bin:$HOME/.local/bin:$PATH timeout 30 mcode --version </dev/null' 2>&1 | head -2 | tr '\n' ' ')"
note "print: $(as_user 'PATH=$HOME/.minimax-code/bin:$HOME/.local/bin:$PATH timeout 60 mcode -p hi </dev/null' 2>&1 | tail -3 | tr '\n' ' ' | cut -c1-300)"
note "after run: $(as_user 'ls -1d ~/.*/' 2>&1 | tr '\n' ' ')"
echo "::warning title=probe 134 $(uname -m) $(. /etc/os-release; echo $ID$VERSION_ID)::$out"
exit 0
