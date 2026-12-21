#!/bin/bash
# The Linux twin of 25-python-agents, including the part that matters most: IT INSTALLS
# LiteLLM ON PURPOSE AND ASSERTS IT IS NOT FOUND.
#
# LiteLLM was removed from the catalog because it is a gateway an agent calls THROUGH,
# not an agent -- but its fixture rows were kept and the assertion inverted, because
# deleting the evidence with the identifier leaves nothing to tell "correctly not an agent"
# from "route quietly broken". That is the ambiguity the dropped `ext` kind hid behind for
# months, and it is worth a real install on Linux as much as on macOS.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_user
need_pkgs python3 || true

# uv as the user, so the tool directories land under /home/dana/.local/share/uv/tools/
# and exercise bin/classify's TOOL_DIR bridge under a Linux home root. aider installs as
# `aider-chat` while its state dir is ~/.aider, and the bridge is the only thing that
# makes those two the same agent.
#
# The installer also writes ~/.local/bin, which osquery/queries/filesystem-linux.sql globs, so uv
# itself comes back as an unmatched `file` row -- correctly, being no kind of agent.
try_user "the uv installer" 'curl --retry 3 -fsSL https://astral.sh/uv/install.sh | sh' || true
# Letta is installed and never run, so its tool directory is the only witness here: its first
# run writes ~/.letta, a second value, which 96 proves.
# crewai is a FRAMEWORK, listed apart from the agents (SPEC.md 3.1). `uv tool install crewai`
# is the install CrewAI documents, so it lands in the same tool directory the pypi route
# reads aider from, and it must arrive under `agent_frameworks`, never among the findings.
for pkg in aider-chat hermes-agent litellm letta crewai; do
  retry "uv tool install $pkg" try_user "uv tool install $pkg" \
    "\$HOME/.local/bin/uv tool install --python 3.12 $pkg" || true
done

# Decepticon's PyPI package declares Python >=3.13, so it gets its own interpreter. Installed
# and not run, so its tool directory is its only witness here; its curl installer is 140's.
retry "uv tool install decepticon" try_user "uv tool install decepticon" \
  "\$HOME/.local/bin/uv tool install --python 3.13 decepticon" || true

# aider writes ~/.aider on a VERSION CHECK, not on a model call: is_first_run_of_new_version()
# writes installs.json, so --just-check-update needs no API key, no network credential and
# no repository. A first attempt used --version, which exits before anything is written and
# looked like an auth wall.
try_user "aider --just-check-update, which is what writes ~/.aider" \
  '$HOME/.local/bin/aider --just-check-update' || true
try_user "hermes --version" '$HOME/.local/bin/hermes --version' || true
echo "--- uv tool directories that landed:"
as_user_ls "$(getent passwd "$SCENARIO_USER" | cut -d: -f6)/.local/share/uv/tools" | head
