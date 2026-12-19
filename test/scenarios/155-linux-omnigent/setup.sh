#!/bin/bash
# OMNIGENT through `uv tool install omnigent` as the scenario user, which is also what its
# curl installer, scripts/install_oss.sh, runs. Never run: every command writes ~/.omnigent,
# --version included, so the tool directory is the only witness here.
#
# Its dependencies, openai-agents (a framework in this catalog) and claude-agent-sdk, sit
# inside the tool directory, where no route reads them.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs tar gzip || true
try_user "the uv installer" 'curl --retry 3 -fsSL https://astral.sh/uv/install.sh | sh' || true
# Omnigent declares Python >=3.12.
retry "uv tool install omnigent" try_user "uv tool install omnigent" \
  '$HOME/.local/bin/uv tool install --python 3.12 omnigent' || true
echo "--- uv tool directories that landed:"
as_user_ls "$(getent passwd "$SCENARIO_USER" | cut -d: -f6)/.local/share/uv/tools" | head
echo "--- uv tool list: $(as_user '$HOME/.local/bin/uv tool list' 2>&1 | grep -i omnigent | head -1)"
