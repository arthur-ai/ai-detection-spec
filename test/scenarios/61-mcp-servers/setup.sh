#!/bin/zsh
# MCP servers a real Claude Code is configured with, read by osquery/bin/discover --mcp
# through the Mac Admins osquery extension (SPEC.md 5.3), on the platform the Jamf pilot
# runs on. 128-linux-mcp-servers is its Linux twin and says why each server is there.
# `claude mcp add` needs no login.
#
# EACH SERVER CARRIES A PLANTED SECRET, and expected.json's must_not_contain_text holds the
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
    echo "FAIL: FAKE_SECRET_$n reached no configuration file, so must_not_contain_text proves nothing"
    exit 1; }
done

# KNOWN SERVERS (SPEC.md 3.2), as in 128-linux-mcp-servers, which says why each step is there.
need_node 22.12.0 || echo "WARN: no npm"  # chrome-devtools-mcp 1.17.0's engines.node
need_brew
brew install uv || echo "WARN: uv did not install"
retry "npx @playwright/mcp" npx -y @playwright/mcp@0.0.86 --help >/dev/null || true
retry "uvx mcp-server-fetch" uvx --python 3.12 mcp-server-fetch@2026.11.27 --help >/dev/null || true
retry "npx chrome-devtools-mcp" env CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS=1 \
  npx -y chrome-devtools-mcp@1.17.0 --help >/dev/null || true
retry "npx chrome-devtools" npx -y -p chrome-devtools@1.17.0 -c true || true
ls "$HOME"/.npm/_npx/*/node_modules/chrome-devtools/package.json >/dev/null || {
  echo "FAIL: the control chrome-devtools was not fetched, so declining it proves nothing"; exit 1; }
npx -y mcp-remote@0.17.4 --help >/dev/null 2>&1 || true
# Running through the scan: zsh's `&!` disowns it, as 50-autonomous does OpenClaw.
sh -c "sleep 1800 | npx -y --package=@upstash/context7-mcp@4.9.4 context7-mcp" \
  </dev/null >/tmp/context7.log 2>&1 &!
for _ in {1..60}; do
  pgrep -f '/_npx/[0-9a-f]*/node_modules/.bin/context7-mcp' >/dev/null && break
  sleep 2
done
echo "--- the running server's process, as osquery reads it:"
osqueryi --json "SELECT pid, parent, substr(cmdline, 1, 120) AS cmd FROM processes WHERE cmdline LIKE '%/_npx/%'" \
  | sed 's/^/      /'
mcp_probe="$(cd "$(dirname "$0")/../../lib" && pwd)/mcp-initialize.sh"
for pair in vanta=https://mcp.vanta.com/mcp linear=https://mcp.linear.app/mcp \
            notion=https://mcp.notion.com/mcp sentry=https://mcp.sentry.dev/mcp \
            context7=https://mcp.context7.com/mcp; do
  retry "an MCP answer from ${pair#*=}" "$mcp_probe" "${pair#*=}" || {
    echo "FAIL: ${pair#*=} did not answer as an MCP server; its value is not a fact"; exit 1; }
  "$C" mcp add --scope user --transport http "${pair%%=*}" "${pair#*=}" </dev/null
done
"$C" mcp add --scope user playwright -- npx -y @playwright/mcp@0.0.86 </dev/null

# The installer osquery/docs/mcp.md's quickstart runs, from this tree, so what CI installs is
# what a reader installs. retry() for the download, as every other install here has.
retry "the Mac Admins osquery extension" sudo -n \
  "$(cd "$(dirname "$0")/../../.." && pwd)/osquery/bin/install-extension" \
  /usr/local/osquery-ext/macadmins_extension.ext || exit 1
