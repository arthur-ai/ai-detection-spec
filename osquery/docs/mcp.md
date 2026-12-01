# MCP servers

`osquery/bin/discover --mcp` adds one row for each Model Context Protocol server that a
client on the machine is configured to use: Claude Code, Claude Desktop, Cursor, VS Code and
the other clients the extension below reads. The rows are server rows
([SPEC.md §5.3](../../SPEC.md#53-server-rows)): `bin/classify` reports them apart from the
agents, and never as one.

## It needs an extension

Core osquery cannot read these files. Measured on 5.24.0, no table returns a file's
contents: `augeas` loads no lens for the paths, `curl` refuses `file://`, and `yara` returns
offsets. The rows come from the `mcp_servers` table of the
[Mac Admins osquery extension](https://github.com/macadmins/osquery-extension), v1.5.5 or
later, which is a second binary on the endpoint. Its
[README](https://github.com/macadmins/osquery-extension/blob/main/tables/mcp_servers/README.md)
says which files it reads and how it bounds the read.

Load it one of two ways:

- osquery's own autoload: the binary's path in `/etc/osquery/extensions.load`;
- `osquery/bin/discover --extension PATH`, which implies `--mcp`.

osquery refuses an extension that a user other than root could have written.

## What leaves the machine

`osquery/queries/mcp.sql` selects the columns, on top of the extension's own redaction: the
server's name, the client, the transport, the launcher's name, the package, a remote
server's scheme, host and port, whether the client would load it, and the file that
declares it. It selects no environment variable, name or value, no argument and no header.

A name the extension cannot publish safely arrives as `[redacted:<file>]`. Measured: a
server named `internal tools` did, for the space in it.

## The marker

Every `--mcp` run emits a `kind=scan` row with `id=mcp`:

| `extra` | meaning |
|---|---|
| `ok` | the table was read |
| `unhealthy:incomplete` | it was read, and the extension says a user's configuration was not listed in full |
| `unreadable:no-extension` | `--mcp` was asked for and osqueryi has no `mcp_servers` table |
| `timeout:30` | the read did not finish |
| `error` | the read failed |

Without `--mcp` there is no marker: a fleet that never deployed the extension has not failed
to look.

## Not built

- **Windows.** `osquery/bin/discover.ps1` has no `--mcp`, and `mcp.sql` is `platform: posix`.
- **The pack and the bundle.** `osquery/dist/discovery-mcp.sql` is not in
  `osquery/dist/ai-detection-spec.conf`, where a machine without the extension would report a
  failed query on every run, and `osquery/tools/bundle.py` does not ship it yet.
- **A scenario.** No CI scenario installs the extension, so nothing here has run against a
  real client's configuration. It was run in a container against fixture files for Claude
  Desktop, Cursor and Codex.
