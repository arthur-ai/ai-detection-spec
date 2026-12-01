#!/bin/zsh
# THE ANTIGRAVITY CLI THROUGH MISE, on macOS. The layout is Linux's, under the same
# ~/.local/share/mise rather than ~/Library: 127-linux-antigravity-mise's header lists it,
# and probe run 46565027942 read it on macos-26 on 2026-12-01 (mise 2026.11.15,
# antigravity-cli 1.5.20, unpacked from agy_cli_mac_arm64.tar.gz).
#
# SEPARATE from 21-cli-agents-homebrew, whose antigravity-cli cask is this agent's other
# macOS witness: must_find would pass there with this value wrong.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
retry "the mise installer" sh -c 'curl --retry 3 -fsSL https://mise.run | sh && test -x "$HOME/.local/bin/mise"' \
  || { echo "WARN: mise did not install, so nothing after it can run"; exit 1; }
mise="$HOME/.local/bin/mise"
# Each attempt judged as the route reads it, by a version directory under the tool's.
retry "mise use antigravity-cli" sh -c "'$mise' use -g antigravity-cli@latest && ls -d \"\$HOME/.local/share/mise/installs/antigravity-cli\"/*/ >/dev/null" \
  || echo "WARN: mise use antigravity-cli failed"
retry "mise install agy" sh -c "'$mise' install agy@latest && ls -d \"\$HOME/.local/share/mise/installs/agy\"/*/ >/dev/null" \
  || echo "WARN: mise install agy failed"
# A tool that is not an agent, so its directory is a row the branch emits and nothing claims.
retry "mise install jq" sh -c "'$mise' install jq@latest && ls -d \"\$HOME/.local/share/mise/installs/jq\"/*/ >/dev/null" \
  || echo "WARN: mise install jq failed"
echo "--- agy: $("$HOME/.local/share/mise/installs/antigravity-cli/latest/agy" --version 2>&1 | head -1)"
echo "--- what landed:"
ls -1d "$HOME"/.local/bin/* "$HOME"/.local/share/mise/installs/*/* "$HOME"/.local/share/mise/shims/* 2>&1 \
  | sed 's/^/      /'
