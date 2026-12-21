#!/bin/bash
# Agent FRAMEWORKS -- libraries an agent is built with (SPEC.md 3.1) -- installed where a
# developer puts them: a project's venv and a project's node_modules, which no global or tool
# directory holds. Only the projects walk (osquery/queries/projects.sql) reaches them, so this
# scenario is `scheduled: true` and asserts on what bin/discover --write writes.
#
# EVERY FRAMEWORK IN ONE VENV AND ONE PROJECT, deliberately: a scenario per framework would be
# a Linux job each, installing the same resolver and the same node, and the identifiers are
# read off the same two tables either way. If the resolver ever refuses the set, split the
# venv and say which pair conflicts rather than dropping one. It has, twice:
#   ~/proj/agents2  claude-agent-sdk, google-adk, strands-agents and agno. Added to the first
#                   venv, uv resolved google-adk to 1.10.0 (2.17.1 was current) on 2026-12-21
#   ~/proj/maf      agent-framework, whose `[all]` needs mcp>=2.2 where the first venv holds
#                   mcp<2, and pre-release integrations, so Microsoft documents `--pre`
#   ~/proj/web3     @strands-agents/sdk, whose optional peer
#                   @opentelemetry/exporter-metrics-otlp-http@^0.219 conflicts with
#                   @google/adk's ^0.223 in ~/proj/web
#
# THE NEGATIVE CONTROLS ARRIVE WITH THE INSTALLS, and two are added by hand. A model client
# (openai) and a protocol SDK (mcp) are not frameworks; langchain-core, @langchain/core and
# litellm arrive as dependencies of what is. Each must be installed and produce no finding,
# and expected.json names them as exact rows, because `openai` is a substring of
# openai-agents. The composite ships only matched rows, so a control that never installed
# would read exactly as one declined: the check below the installs fails the setup instead.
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
retry "a second project venv" try_user "a second project venv" \
  "mkdir -p \$HOME/proj/agents2 && { test -x \$HOME/proj/agents2/.venv/bin/python || \$HOME/.local/bin/uv venv --python 3.12 \$HOME/proj/agents2/.venv; }" || true
retry "uv pip install of the second venv's frameworks" \
  try_user "uv pip install of claude-agent-sdk, google-adk, strands-agents and agno" \
  "\$HOME/.local/bin/uv pip install -p \$HOME/proj/agents2/.venv/bin/python claude-agent-sdk google-adk strands-agents agno" || true
retry "a Microsoft Agent Framework venv" try_user "a Microsoft Agent Framework venv" \
  "mkdir -p \$HOME/proj/maf && { test -x \$HOME/proj/maf/.venv/bin/python || \$HOME/.local/bin/uv venv --python 3.12 \$HOME/proj/maf/.venv; }" || true
retry "uv pip install of agent-framework" \
  try_user "uv pip install --prerelease=allow agent-framework, uv's spelling of pip's --pre" \
  "\$HOME/.local/bin/uv pip install --prerelease=allow -p \$HOME/proj/maf/.venv/bin/python agent-framework" || true
need_node 22
retry "an npm project with every npm framework" \
  try_user "an npm project with every npm framework" \
  "mkdir -p \$HOME/proj/web && cd \$HOME/proj/web && npm init -y >/dev/null && npm install --no-audit --no-fund langchain @langchain/langgraph @mastra/core @openai/agents ai @anthropic-ai/claude-agent-sdk @google/adk" || true
retry "a second npm project with only @langchain/openai" \
  try_user "a second project with only @langchain/openai, so @langchain/core arrives alone" \
  "mkdir -p \$HOME/proj/web2 && cd \$HOME/proj/web2 && npm init -y >/dev/null && npm install --no-audit --no-fund @langchain/openai" || true
# --before A DAY AGO, because the AWS SDK it depends on releases most weekdays, one package at a time:
# run 50880692671 asked for @aws-sdk/token-providers@^3.1195.0 at 19:42:06Z on 2026-12-21,
# 30s before npm published it, and all three attempts failed ETARGET. A day-old snapshot of
# the registry is one every range in it resolves against.
retry "an npm project with only @strands-agents/sdk" \
  try_user "an npm project with only @strands-agents/sdk" \
  "mkdir -p \$HOME/proj/web3 && cd \$HOME/proj/web3 && npm init -y >/dev/null && npm install --no-audit --no-fund --before=\"\$(node -p 'new Date(Date.now() - 864e5).toISOString()')\" @strands-agents/sdk" || true
# The platform package is checked by glob, because which one npm picks follows the runner.
try_user "the negative controls are installed" \
  "\$HOME/.local/bin/uv pip show -p \$HOME/proj/agents/.venv/bin/python langchain-core openai mcp litellm >/dev/null && test -f \$HOME/proj/web2/node_modules/@langchain/core/package.json && \$HOME/.local/bin/uv pip show -p \$HOME/proj/agents2/.venv/bin/python google-genai agnoctl >/dev/null && test -f \$HOME/proj/web/node_modules/@google/genai/package.json && test -f \$HOME/proj/web/node_modules/@anthropic-ai/sdk/package.json && ls -d \$HOME/proj/web/node_modules/@anthropic-ai/claude-agent-sdk-linux-* >/dev/null" \
  || { echo "FAIL: a negative control did not install, so declining it would prove nothing" >&2; exit 1; }
# What landed, as osquery reads it, so a value is read off this log and never typed.
HOMEDIR="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
for v in agents agents2 maf; do
  echo "--- python_packages in the $v venv:"
  osqueryi --csv --separator ' ' "SELECT name, version FROM python_packages WHERE directory = '$HOMEDIR/proj/$v/.venv/lib/python3.12/site-packages' ORDER BY name" 2>/dev/null | sed 's/^/  /' | head -400
done
for w in web web3; do
  echo "--- npm_packages at the top of ~/proj/$w:"
  osqueryi --csv --separator ' ' "SELECT name, version FROM npm_packages WHERE directory = '$HOMEDIR/proj/$w' AND depth = 0 ORDER BY name" 2>/dev/null | sed 's/^/  /' | head -400
done
