#!/bin/bash
# Shannon's npm CLI, `@keygraph/shannon`, by npm -g as root, then run once as the user:
# `shannon start` makes ~/.shannon/workspaces before it checks for credentials, and with
# none it exits there, before Docker or any network call. It refuses to run as root or under
# sudo, so as_user. 79-linux-image pulls its worker image.
#
# Two witnesses, the npm package and ~/.shannon; must_contain_text names each, and
# test/test_matcher.py holds each value alone.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
# 22, the vendor README's floor, not the package's declared node >=18, which is wrong: its
# dependency @clack/core imports styleText from node:util, which Node 20.12 added, and on
# Node 18.20.8 every command died with a SyntaxError saying so (fedora-41, run 49363233950,
# and reproduced locally).
need_node 22 || echo "WARN: Node 22 did not install"

retry "npm install -g @keygraph/shannon" try "npm install -g @keygraph/shannon" \
  sudo_maybe npm install -g --no-fund --no-audit @keygraph/shannon@3.7.0 || true
echo "--- version: $(as_user 'timeout 60 shannon --version </dev/null' 2>&1 | tail -1)"
# A target repository for `-r`, and an address nothing listens on for `-u`: the run stops at
# the credential check, which the log line below shows.
echo "--- first run, without credentials:"
as_user 'mkdir -p ~/target && timeout 120 shannon start -u http://127.0.0.1:9 -r ~/target </dev/null' 2>&1 \
  | tail -3 | sed 's/^/      /' || true
echo "--- what landed in the user's home:"
as_user 'ls -1d ~/.*/ ~/.shannon/*/ 2>&1' | sed 's/^/      /'
