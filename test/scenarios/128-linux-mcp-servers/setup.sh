#!/bin/bash
# MCP servers a real Claude Code is configured with, read by osquery/bin/discover --mcp
# through the Mac Admins osquery extension (SPEC.md 5.3). `claude mcp add` needs no login,
# and four calls write the shapes the extension parses: a stdio server with a pinned
# version, a remote server, a project's .mcp.json awaiting approval, and a server scoped to
# one project inside ~/.claude.json.
#
# EACH CARRIES A PLANTED SECRET where a configuration keeps one: an environment value, a
# URL query, a header, a launcher flag, and a `-e` passed to docker. expected.json's
# must_not_contain_text holds the payload to none of them, and the loop below proves every one
# reached a file the extension reads, or that assertion would pass on nothing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest-linux.sh"
need_curl
need_pkgs unzip
need_user
try_user "the Claude Code native installer" \
  'curl --retry 3 -fsSL https://claude.ai/install.sh | bash' || true

home="$(getent passwd "$SCENARIO_USER" | cut -d: -f6)"
as_user '~/.local/bin/claude mcp add --scope user github-fake -e GITHUB_TOKEN=ghp_FAKE_SECRET_1111 -- npx -y @modelcontextprotocol/server-github@2025.4.8 </dev/null'
as_user "~/.local/bin/claude mcp add --scope user --transport http remote-fake 'https://mcp.example.com/mcp?token=FAKE_SECRET_2222' --header 'Authorization: Bearer FAKE_SECRET_3333' </dev/null"
as_user 'mkdir -p ~/proj && cd ~/proj && ~/.local/bin/claude mcp add --scope project proj-fake -- uvx mcp-server-fetch==2025.1.1 --api-key=FAKE_SECRET_4444 </dev/null'
as_user 'cd ~/proj && ~/.local/bin/claude mcp add --scope local local-fake -- docker run -i --rm -e TOKEN=FAKE_SECRET_5555 ghcr.io/github/github-mcp-server </dev/null'
for n in 1111 2222 3333 4444 5555; do
  sudo_maybe grep -q "FAKE_SECRET_$n" "$home/.claude.json" "$home/proj/.mcp.json" || {
    echo "FAIL: FAKE_SECRET_$n reached no configuration file, so must_not_contain_text proves nothing"
    exit 1; }
done

# KNOWN SERVERS (SPEC.md 3.2), each identifier read off what this run does to the machine,
# the way a client does it: npx and uvx fetch into their caches (osquery/queries/mcp-servers.sql),
# one server keeps running through the scan, and each remote host answers an MCP request
# before it is configured. proj-fake's `uvx mcp-server-fetch` and local-fake's image above
# are configured as well, so mcp-fetch and github-mcp are found that way too.
need_node 22 || echo "WARN: Node 22 did not install"
try_user "the uv installer" 'curl --retry 3 -fsSL https://astral.sh/uv/install.sh | sh' || true
# --help exits once the package is fetched, so nothing is left running. mcp-remote is the
# control: a bridge to a remote server, fetched the same way, which must claim nothing.
retry "npx @playwright/mcp" try_user "npx @playwright/mcp" \
  'npx -y @playwright/mcp@0.0.86 --help >/dev/null' || true
retry "uvx mcp-server-fetch" try_user "uvx mcp-server-fetch" \
  '$HOME/.local/bin/uvx --python 3.12 mcp-server-fetch@2026.11.27 --help >/dev/null' || true
# Fetched and never configured, so the npx row is its only witness here. The variable stops the
# detached registry check it otherwise leaves running after --help exits.
retry "npx chrome-devtools-mcp" try_user "npx chrome-devtools-mcp" \
  'CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1 npx -y chrome-devtools-mcp@1.17.0 --help >/dev/null' || true
# Its control: the same build under a second npm name, whose own command is a CLI, so it must
# claim nothing. Fetched and not run. Checked here because must_contain_row matches by
# substring, and chrome-devtools-mcp's row would satisfy it.
retry "npx chrome-devtools" try_user "npx chrome-devtools" \
  'npx -y -p chrome-devtools@1.17.0 -c true' || true
as_user 'ls ~/.npm/_npx/*/node_modules/chrome-devtools/package.json >/dev/null' || {
  echo "FAIL: the control chrome-devtools was not fetched, so declining it proves nothing"; exit 1; }
try_user "npx mcp-remote" 'npx -y mcp-remote@0.17.4 --help >/dev/null 2>&1; true' || true
# RUNNING, as a client runs one: its stdin held open by a sleep, and setsid so it outlives
# this shell into the query step. --package names the package apart from the command, the
# form npm's own process title reduces to the command alone.
as_user 'setsid sh -c "sleep 1800 | npx -y --package=@upstash/context7-mcp@4.9.4 context7-mcp" \
  </dev/null >/tmp/context7.log 2>&1 &' || true
for _ in $(seq 1 60); do
  grep -qs '/_npx/[0-9a-f]*/node_modules/.bin/context7-mcp' /proc/[0-9]*/cmdline && break
  sleep 2
done
echo "--- the running server's process, as osquery reads it:"
sudo_maybe osqueryi --json \
  "SELECT pid, parent, substr(cmdline, 1, 120) AS cmd FROM processes WHERE cmdline LIKE '%/_npx/%'" \
  | sed 's/^/      /'
echo "--- npx's and uv's caches, as osquery/queries/mcp-servers.sql reads them:"
sudo_maybe osqueryi --csv --separator ' ' \
  "SELECT substr(path, length('$home') + 1), symlink_target_path FROM file WHERE path LIKE '$home/.npm/_npx/%/node_modules/.bin/%'" \
  | sed 's/^/      /' | head -40
sudo_maybe osqueryi --csv --separator ' ' \
  "SELECT substr(path, length('$home') + 1) FROM file WHERE path LIKE '$home/.cache/uv/environments-v%/%/%/lib/%/site-packages/%.dist-info/'" \
  | sed 's/^/      /' | head -40
# REMOTE SERVERS: configured by host, and only once the host has answered as one.
mcp_probe="$(cd "$(dirname "$0")/../../lib" && pwd)/mcp-initialize.sh"
for pair in vanta=https://mcp.vanta.com/mcp linear=https://mcp.linear.app/mcp \
            notion=https://mcp.notion.com/mcp sentry=https://mcp.sentry.dev/mcp \
            context7=https://mcp.context7.com/mcp; do
  retry "an MCP answer from ${pair#*=}" "$mcp_probe" "${pair#*=}" || {
    echo "FAIL: ${pair#*=} did not answer as an MCP server; its value is not a fact"; exit 1; }
  as_user "~/.local/bin/claude mcp add --scope user --transport http ${pair%%=*} ${pair#*=} </dev/null"
done
as_user '~/.local/bin/claude mcp add --scope user playwright -- npx -y @playwright/mcp@0.0.86 </dev/null'

# The installer osquery/docs/mcp.md's quickstart runs, from this tree, so what CI installs is
# what a reader installs. retry() for the download, as every other install here has.
retry "the Mac Admins osquery extension" sudo_maybe \
  "$(cd "$(dirname "$0")/../../.." && pwd)/osquery/bin/install-extension" \
  /usr/local/osquery-ext/macadmins_extension.ext || exit 1
