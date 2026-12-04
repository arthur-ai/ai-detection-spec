#!/bin/bash
# mcp-initialize.sh URL: exit 0 when URL answers an unauthenticated MCP `initialize` the way
# an MCP server does, and 1 otherwise, saying what came back.
#
# WHAT MAKES A HOST A FACT BEFORE A SCENARIO CONFIGURES IT. `claude mcp add` writes any URL it
# is given, so a server row proves only what the scenario typed; this proves the host serves
# the protocol. Two answers count, measured against eight vendors' hosts on 2026-12-04:
#
#   401 with a WWW-Authenticate naming `resource_metadata`, which is the MCP authorization
#       spec's challenge (OAuth protected-resource metadata, RFC 9728): Vanta, Linear,
#       Notion, Sentry and four more answered this way
#   200 whose body carries an initialize result's `protocolVersion`: Context7, which needs
#       no login, answered with an event stream
#
# A web server answers neither: example.com said 405 with an HTML page. No credential is
# sent, and the request is the protocol's own first message.
set -u
url="$1"
body="$(mktemp)"
headers="$(curl -sS --max-time 20 -o "$body" -D - -X POST "$url" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  --data '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"ai-detection-spec-scenario","version":"0"}}}' \
  2>&1)"
# The last status line, because a redirect or a 100 Continue comes first.
code="$(printf '%s\n' "$headers" | awk 'toupper($1) ~ /^HTTP/ { c = $2 } END { print c }')"
ok=1
case "$code" in
  401) printf '%s\n' "$headers" | grep -qi '^www-authenticate:.*resource_metadata' && ok=0 ;;
  200) grep -q '"protocolVersion"' "$body" && ok=0 ;;
esac
if [ "$ok" != 0 ]; then
  echo "not an MCP answer from $url: status ${code:-none}; headers and body follow" >&2
  printf '%s\n' "$headers" | sed 's/^/  /' | head -20 >&2
  head -c 400 "$body" | sed 's/^/  /' >&2
fi
rm -f "$body"
exit "$ok"
