#!/bin/zsh
# Shannon's npm CLI, `@keygraph/shannon`, by npm -g, then run once: `shannon start` makes
# ~/.shannon/workspaces before it checks for credentials, and with none it exits there,
# before Docker or any network call. 148-linux-shannon is the Linux twin.
#
# Two witnesses, the npm package and ~/.shannon; must_contain_text names each.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
# 22, the vendor README's floor, not the package's declared node >=18, which is wrong: its
# dependency @clack/core imports styleText from node:util, which Node 20.12 added, and on
# Node 18.20.8 every command died with a SyntaxError saying so (fedora-41, run 49363233950,
# and reproduced locally).
need_node 22 || echo "WARN: Node 22 did not install"

retry "npm install -g @keygraph/shannon" \
  npm install -g --no-fund --no-audit @keygraph/shannon@3.7.0 || echo "WARN: @keygraph/shannon did not install"
echo "--- version: $(shannon --version </dev/null 2>&1 | tail -1)"
# A target repository for `-r`, and an address nothing listens on for `-u`: the run stops at
# the credential check, which the log line below shows. The runner's environment carries no
# provider key; unset anyway, so one added to it later cannot start a scan here.
echo "--- first run, without credentials:"
mkdir -p "$HOME/target"
(unset ANTHROPIC_API_KEY OPENAI_API_KEY XAI_API_KEY SHANNON_AI_API_KEY
 cd "$HOME" && shannon start -u http://127.0.0.1:9 -r "$HOME/target" </dev/null 2>&1 | tail -3 | sed 's/^/      /') || true
echo "--- what landed in the home:"
ls -1d "$HOME"/.shannon/*/ 2>&1 | sed 's/^/      /'
