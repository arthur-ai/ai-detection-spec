#!/bin/bash
# THE ANTIGRAVITY CLI THROUGH MISE. mise's registry resolves `antigravity-cli` to
# aqua:google-antigravity/antigravity-cli and unpacks it under the tool's own directory; read
# off probe run 46565027942 on 2026-12-01 (mise 2026.11.15, antigravity-cli 1.5.20):
#
#   ~/.local/share/mise/installs/antigravity-cli/1.5.20/antigravity   the binary
#   ~/.local/share/mise/installs/antigravity-cli/1.5.20/agy           a link to it
#   ~/.local/share/mise/installs/antigravity-cli/{latest,1,1.5,global} links to 1.5.20/
#   ~/.local/share/mise/installs/agy/...                              the same, by the alias
#   ~/.local/share/mise/shims/{agy,antigravity}                       links to mise itself
#
# mise's own installer writes ~/.local/bin/mise and nothing else there.
#
# SEPARATE from 84-linux-installers, whose curl installer writes ~/.local/bin/agy: two routes
# for one tool cannot share a host, or must_find passes with either value wrong.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip || true

retry "the mise installer" try_user "the mise installer" \
  'set -o pipefail; curl --retry 3 -fsSL https://mise.run | sh && test -x ~/.local/bin/mise' \
  || { echo "WARN: mise did not install, so nothing after it can run"; exit 1; }
# Each attempt judged by the directory the route reads. The registry name, then its alias,
# which mise installs under a directory of the alias's name.
retry "mise use antigravity-cli" try_user "mise use antigravity-cli" \
  'mise use -g antigravity-cli@latest && test -d ~/.local/share/mise/installs/antigravity-cli' || true
retry "mise install agy" try_user "mise install agy" \
  'mise install agy@latest && test -d ~/.local/share/mise/installs/agy' || true
# A tool that is not an agent, so its directory is a row the branch emits and nothing claims.
retry "mise install jq" try_user "mise install jq" \
  'mise install jq@latest && test -d ~/.local/share/mise/installs/jq' || true
echo "--- agy: $(as_user 'timeout 30 ~/.local/share/mise/installs/antigravity-cli/latest/agy --version </dev/null' 2>&1 | head -1)"
echo "--- what landed in the user's home:"
as_user 'ls -1d ~/.*/ ~/.local/bin/* ~/.local/share/mise/installs/*/* ~/.local/share/mise/shims/* 2>&1' \
  | sed 's/^/      /'
