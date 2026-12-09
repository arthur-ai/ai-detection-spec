#!/bin/bash
# mcp-initialize.sh URL: exit 0 when URL answers an unauthenticated MCP `initialize` the way
# an MCP server does, and 1 otherwise, saying what came back.
#
# WHAT MAKES A HOST A FACT BEFORE A SCENARIO CONFIGURES IT. `claude mcp add` writes any URL it
# is given, so an MCP server row proves only what the scenario typed; this proves the host serves
# the protocol. Two answers count, measured against eight vendors' hosts on 2026-12-04:
#
#   401 with a WWW-Authenticate challenge whose `resource_metadata` parameter is a URL, which
#       is the MCP authorization spec's challenge (OAuth protected-resource metadata, RFC
#       9728): Vanta, Linear, Notion, Sentry and four more answered this way. A parameter,
#       not the word: an error_description could mention it, and its quotes are escaped
#   200 carrying the JSON-RPC result of request 1 with a string `protocolVersion`, as JSON
#       or in an event stream's `data:` lines: Context7, which needs no login, answered with
#       an event stream. A result, not the word: an error's data could mention it
#
# python3 parses the body, because every guest has it before setup runs (test/run-linux.sh
# installs it in a container).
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
  401) printf '%s\n' "$headers" \
         | grep -qiE '^www-authenticate:.*[ ,]resource_metadata="https?://[^" ]+"' && ok=0 ;;
  200) python3 -I -c '
import json, sys
text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
docs, data = [text], []
for line in text.splitlines() + [""]:
    if line.startswith("data:"):
        data.append(line[5:])
    elif not line and data:
        docs.append("\n".join(data))
        data = []
for doc in docs:
    try:
        msg = json.loads(doc)
    except ValueError:
        continue
    for m in msg if isinstance(msg, list) else [msg]:
        if not isinstance(m, dict) or type(m.get("id")) is not int or m["id"] != 1:
            continue
        r = m.get("result")
        if isinstance(r, dict) and isinstance(r.get("protocolVersion"), str):
            sys.exit(0)
sys.exit(1)' "$body" && ok=0 ;;
esac
if [ "$ok" != 0 ]; then
  echo "not an MCP answer from $url: status ${code:-none}; headers and body follow" >&2
  printf '%s\n' "$headers" | sed 's/^/  /' | head -20 >&2
  head -c 400 "$body" | sed 's/^/  /' >&2
fi
rm -f "$body"
exit "$ok"
