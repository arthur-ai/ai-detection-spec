#!/bin/zsh
# MCP servers a real Claude Code is configured with, read by osquery/bin/discover --mcp
# through the Mac Admins osquery extension (SPEC.md 5.3), on the platform the Jamf pilot
# runs on. 128-linux-mcp-servers is its Linux twin and says why each server is there.
# `claude mcp add` needs no login.
#
# EACH SERVER CARRIES A PLANTED SECRET, and expected.json's must_not_contain holds the
# payload to none of them. The loop below proves every one reached a file the extension
# reads, or that assertion would pass on nothing.
set -e
source "$(cd "$(dirname "$0")/../../lib" && pwd)/guest.sh"
curl --retry 3 -fsSL https://claude.ai/install.sh | bash || echo "WARN: claude code install failed"

C="$HOME/.local/bin/claude"
"$C" mcp add --scope user github-fake -e GITHUB_TOKEN=ghp_FAKE_SECRET_1111 \
  -- npx -y @modelcontextprotocol/server-github@2025.4.8 </dev/null
"$C" mcp add --scope user --transport http remote-fake \
  'https://mcp.example.com/mcp?token=FAKE_SECRET_2222' \
  --header 'Authorization: Bearer FAKE_SECRET_3333' </dev/null
mkdir -p "$HOME/proj"
(cd "$HOME/proj" && "$C" mcp add --scope project proj-fake \
  -- uvx mcp-server-fetch==2025.1.1 --api-key=FAKE_SECRET_4444 </dev/null)
(cd "$HOME/proj" && "$C" mcp add --scope local local-fake \
  -- docker run -i --rm -e TOKEN=FAKE_SECRET_5555 ghcr.io/github/github-mcp-server </dev/null)
for n in 1111 2222 3333 4444 5555; do
  grep -q "FAKE_SECRET_$n" "$HOME/.claude.json" "$HOME/proj/.mcp.json" || {
    echo "FAIL: FAKE_SECRET_$n reached no configuration file, so must_not_contain proves nothing"
    exit 1; }
done

# The installer osquery/docs/mcp.md's quickstart runs, from this tree, so what CI installs is
# what a reader installs. retry() for the download, as every other install here has.
retry "the Mac Admins osquery extension" sudo -n \
  "$(cd "$(dirname "$0")/../../.." && pwd)/osquery/bin/install-extension" \
  /usr/local/osquery-ext/macadmins_extension.ext || exit 1
