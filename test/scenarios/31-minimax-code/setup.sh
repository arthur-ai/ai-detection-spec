#!/bin/zsh
# MiniMax Code through its curl installer, filecdn.minimax.chat/public/install.sh, on macOS,
# then `mcode --version`. 134-linux-minimax-code-installer read the layout on Linux in probe
# run 47890840351 on 2026-12-07: everything under ~/.minimax-code, nothing outside it, so
# that directory is the only witness here. This scenario's first CI run is the first read on
# macOS.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
script=$(mktemp /tmp/minimax-install.XXXXXX)
retry "MiniMax Code's install.sh" curl --retry 3 -fsSLo "$script" \
  https://filecdn.minimax.chat/public/install.sh \
  || { rm -f "$script"; echo "FAIL: MiniMax Code's install.sh did not download"; exit 1; }
# Judged by what it should leave, as 28's installs are.
retry "MiniMax Code's installer" bash -c "bash '$script' </dev/null && test -x \"\$HOME/.minimax-code/bin/mcode\"" \
  || echo "WARN: MiniMax Code did not install"
rm -f "$script"
echo "--- mcode: $(perl -e 'alarm 30; exec @ARGV' "$HOME/.minimax-code/bin/mcode" --version </dev/null 2>&1 | head -1)"
exit 0
