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

# AN UNINSTALLED TOOL, whose directory must not be a row. mise before v2026.11.8
# (jdx/mise#15605) uninstalls a tool's last version and leaves its directory holding only
# dangling `latest` and version links, which the current mise below never removes. So the old
# mise runs first, as an upgrade would have it, from outside the home so its binary is no row.
# cheat is the tool that issue reproduced on, and is not an agent.
old=/tmp/mise-2026.11.7/mise
retry "mise 2026.11.7 on cheat" try_user "mise 2026.11.7 on cheat" \
  "set -o pipefail; curl --retry 3 -fsSL https://mise.run | MISE_VERSION=v2026.11.7 MISE_INSTALL_PATH=$old sh && $old install cheat@5 && $old uninstall --all cheat" \
  || { echo "WARN: mise 2026.11.7 did not install and uninstall cheat, so must_not_contain_row would hold nothing"; exit 1; }
retry "the mise installer" try_user "the mise installer" \
  'set -o pipefail; curl --retry 3 -fsSL https://mise.run | sh && test -x ~/.local/bin/mise' \
  || { echo "WARN: mise did not install, so nothing after it can run"; exit 1; }
# Each attempt judged as the route reads it, by a version directory under the tool's. The
# registry name, then its alias, which mise installs under a directory of the alias's name.
retry "mise use antigravity-cli" try_user "mise use antigravity-cli" \
  'mise use -g antigravity-cli@latest && ls -d ~/.local/share/mise/installs/antigravity-cli/*/ >/dev/null' || true
retry "mise install agy" try_user "mise install agy" \
  'mise install agy@latest && ls -d ~/.local/share/mise/installs/agy/*/ >/dev/null' || true
# A tool that is not an agent, so its directory is a row the branch emits and nothing claims.
retry "mise install jq" try_user "mise install jq" \
  'mise install jq@latest && ls -d ~/.local/share/mise/installs/jq/*/ >/dev/null' || true
# cheat's directory, with links in it and no version under it, after the current mise ran.
as_user 'test -L ~/.local/share/mise/installs/cheat/latest && ! ls -d ~/.local/share/mise/installs/cheat/*/ >/dev/null 2>&1' \
  || { echo "WARN: no leftover cheat directory under ~/.local/share/mise/installs, so must_not_contain_row would hold nothing"; exit 1; }
echo "--- agy: $(as_user 'timeout 30 ~/.local/share/mise/installs/antigravity-cli/latest/agy --version </dev/null' 2>&1 | head -1)"
echo "--- what landed in the user's home:"
as_user 'ls -1d ~/.*/ ~/.local/bin/* ~/.local/share/mise/installs/*/* ~/.local/share/mise/shims/* 2>&1' \
  | sed 's/^/      /'
