#!/bin/bash
# MCP servers a real Claude Code is configured with, read by osquery/bin/discover --mcp
# through the Mac Admins osquery extension (SPEC.md 5.3). `claude mcp add` needs no login,
# and four calls write the shapes the extension parses: a stdio server with a pinned
# version, a remote server, a project's .mcp.json awaiting approval, and a server scoped to
# one project inside ~/.claude.json.
#
# EACH CARRIES A PLANTED SECRET where a configuration keeps one: an environment value, a
# URL query, a header, a launcher flag, and a `-e` passed to docker. expected.json's
# must_not_contain holds the payload to none of them, and the loop below proves every one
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
    echo "FAIL: FAKE_SECRET_$n reached no configuration file, so must_not_contain proves nothing"
    exit 1; }
done

# The installer osquery/docs/mcp.md's quickstart runs, from this tree, so what CI installs is
# what a reader installs. retry() for the download, as every other install here has.
retry "the Mac Admins osquery extension" sudo_maybe \
  "$(cd "$(dirname "$0")/../../.." && pwd)/osquery/bin/install-extension" \
  /usr/local/osquery-ext/macadmins_extension.ext || exit 1
