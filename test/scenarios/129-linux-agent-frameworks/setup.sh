#!/bin/bash
# Agent FRAMEWORKS -- libraries an agent is built with (SPEC.md 3.1) -- installed where a
# developer puts them: a project's venv and a project's node_modules, which no global or tool
# directory holds. Only the projects walk (osquery/queries/projects.sql) reaches them, so this
# scenario is `scheduled: true` and asserts on what bin/discover --write writes.
#
# EVERY FRAMEWORK IN ONE VENV AND ONE PROJECT, deliberately: a scenario per framework would be
# a Linux job each, installing the same resolver and the same node, and the identifiers are
# read off the same two tables either way. If the resolver ever refuses the set, split the
# venv and say which pair conflicts rather than dropping one.
#
# THE NEGATIVE CONTROLS ARRIVE WITH THE INSTALLS, and two are added by hand. A model client
# (openai) and a protocol SDK (mcp) are not frameworks; langchain-core, @langchain/core and
# litellm arrive as dependencies of what is. Each must be installed and produce no finding,
# and expected.json names them as exact rows, because `openai` is a substring of
# openai-agents. The composite ships only matched rows, so a control that never installed
# would read exactly as one declined: the check below the installs fails the setup instead.
# The OpenWorker harness SDK brings its native harness as a per-architecture package, held
# unclaimed and checked installed the same way.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
# THE RUNNER'S OWN IMAGES GO FIRST. GitHub's ubuntu-24.04 image pulls six at build time
# (actions/runner-images, images/ubuntu/scripts/build/install-docker.sh), and one of them,
# ghcr.io/github/github-mcp-server, is a catalogued MCP server. Being scheduled, this
# scenario runs the container branch too, so that server would be found beside the
# frameworks and fail `nothing else`. Images are asserted in 79-linux-image.
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "--- images the runner brought, removed:"
  docker image ls --format '  {{.Repository}}:{{.Tag}}'
  docker image prune -af >/dev/null
fi
need_curl
need_user
need_pkgs python3 || true
# pipefail, or a failed download hands `sh` nothing, which exits 0, and retry never retries.
retry "the uv installer" try_user "the uv installer" \
  'set -o pipefail; curl --retry 3 -fsSL https://astral.sh/uv/install.sh | sh' || true
# --python 3.12, as 72-linux-python-agents pins: a resolver handed the newest interpreter
# finds wheels missing for it, and the install fails on a machine where it is installable.
# Created only when absent: uv refuses to overwrite a venv, so a retry would fail on the
# venv its own first attempt made.
retry "a project venv" try_user "a project venv" \
  "mkdir -p \$HOME/proj/agents && { test -x \$HOME/proj/agents/.venv/bin/python || \$HOME/.local/bin/uv venv --python 3.12 \$HOME/proj/agents/.venv; }" || true
retry "uv pip install of every Python framework" \
  try_user "uv pip install of every Python framework, plus openai and mcp as controls" \
  "\$HOME/.local/bin/uv pip install -p \$HOME/proj/agents/.venv/bin/python langchain langgraph crewai autogen-agentchat pydantic-ai smolagents openai-agents openai mcp" || true
need_node 22
retry "an npm project with every npm framework" \
  try_user "an npm project with every npm framework" \
  "mkdir -p \$HOME/proj/web && cd \$HOME/proj/web && npm init -y >/dev/null && npm install --no-audit --no-fund langchain @langchain/langgraph @mastra/core @openai/agents ai @openworkerai/harness-sdk" || true
retry "a second npm project with only @langchain/openai" \
  try_user "a second project with only @langchain/openai, so @langchain/core arrives alone" \
  "mkdir -p \$HOME/proj/web2 && cd \$HOME/proj/web2 && npm init -y >/dev/null && npm install --no-audit --no-fund @langchain/openai" || true
try_user "the negative controls are installed" \
  "\$HOME/.local/bin/uv pip show -p \$HOME/proj/agents/.venv/bin/python langchain-core openai mcp litellm >/dev/null && test -f \$HOME/proj/web2/node_modules/@langchain/core/package.json && ls \$HOME/proj/web/node_modules/@openworkerai/harness-runtime-linux-*/bin/openworker-harness" \
  || { echo "FAIL: a negative control did not install, so declining it would prove nothing" >&2; exit 1; }
# What landed, as osquery reads it, so a value is read off this log and never typed.
HOMEDIR="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
echo "--- python_packages in the project venv:"
osqueryi --csv --separator ' ' "SELECT name, version FROM python_packages WHERE directory = '$HOMEDIR/proj/agents/.venv/lib/python3.12/site-packages' ORDER BY name" 2>/dev/null | sed 's/^/  /' | head -400
echo "--- npm_packages at the top of the project:"
osqueryi --csv --separator ' ' "SELECT name, version FROM npm_packages WHERE directory = '$HOMEDIR/proj/web' AND depth = 0 ORDER BY name" 2>/dev/null | sed 's/^/  /' | head -400
