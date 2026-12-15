# MCP servers

MCP servers are found two ways, and `bin/classify` reports both apart from the agents, never
as one ([SPEC.md §3.2](../../SPEC.md#32-mcp-servers)):

- **By default, with core osquery**: a known server's package that npx or uvx fetched, and
  one npx launched that is running now, with the client that launched it.
  `osquery/queries/mcp-servers.sql` reads npx's cache, uv's cached environments and the process
  table, so every scan does this, with no extension.
- **Opt-in, with the Mac Admins extension**: `osquery/bin/discover --mcp` adds one row for
  each server a client on the machine is configured to use: Claude Code, Claude Desktop,
  Cursor, VS Code and the other clients the extension below reads. The rows are MCP server rows
  ([SPEC.md §5.3](../../SPEC.md#53-mcp-server-rows)). Only a configuration names a remote server,
  so only these rows find one. This half is off by default, and the spec does not require
  it.

A known server is one the catalog lists under `mcp_servers:`, and each is graded by how it was
found: **configured**, **running**, or **fetched**. A fetched package outlives the
configuration that caused it, so a server found only that way may no longer be in use.
Without the extension, `bin/classify` says that no configuration was read.

## Quickstart

From the root of a clone, with osquery and PyYAML installed as in the
[osquery quickstart](../README.md#quickstart), on macOS or Linux, install the extension once,
then scan:

```console
$ sudo osquery/bin/install-extension
$ sudo osquery/bin/discover --extension /usr/local/osquery-ext/macadmins_extension.ext | bin/classify
```

`osquery/bin/install-extension` downloads v1.5.5, checks it against the SHA-256 it pins, and
installs this machine's build at `/usr/local/osquery-ext/macadmins_extension.ext`, owned by
root. Nothing there changes unless the download matches. The MCP scenarios install with the
same script. If it fails, do not scan: `discover` would load any extension already at that
path, without checking its version.

`bin/classify` lists the known servers after the agents, under `MCP servers`, then every
MCP server row under `MCP servers configured`, each with the file that declares it, known or not.
A `COULD NOT LOOK: mcp` line above the agents means some configuration was not read, and
[the marker](#the-marker) says why. With neither, the scan read every account and found no
server.

Run the scan as root. Measured on macOS 26.6.2: without `sudo`, the extension cannot open
root's home, and the marker reads `unhealthy:incomplete`. From a terminal, macOS charges each
read to the terminal app, so give the terminal Full Disk Access to reach a project under
`~/Documents` or `~/Desktop` ([below](#on-a-managed-mac-full-disk-access)).

## It needs an extension

Core osquery cannot read these files. Measured on 5.24.0, no table returns a file's
contents: `augeas` loads no lens for the paths, `curl` refuses `file://`, and `yara` returns
offsets. The rows come from the `mcp_servers` table of the
[Mac Admins osquery extension](https://github.com/macadmins/osquery-extension), a second
binary on the endpoint. Its
[README](https://github.com/macadmins/osquery-extension/blob/v1.5.5/tables/mcp_servers/README.md)
says which files it reads and how it bounds the read.

**This binding is built and tested against v1.5.5, and only v1.5.5.** Later commits to the
table change its columns and its completeness rules, and `osquery/queries/mcp.sql` reads both.
The release has one asset, `macadmins_extension.zip`, and `osquery/bin/install-extension`
holds the SHA-256 GitHub records for it. Inside it:

| platform | file |
|---|---|
| macOS, both architectures | `macadmins_extension/darwin/macadmins_extension.ext` |
| Linux | `macadmins_extension/linux/macadmins_extension.amd64.ext`, `.arm64.ext` |
| Windows | `macadmins_extension/windows/macadmins_extension.amd64.ext.exe`, which this binding does not use |

To install it another way, such as in an MDM package, install the file owned by root, mode
755, in a directory only root can write, as `osquery/bin/install-extension` does. osquery
refuses an extension that a user other than root could have written.

On macOS the binary is signed with the Mac Admins Developer ID (Team ID `T4SK8ZXCXG`) and is
not notarized. Gatekeeper checks only quarantined files, and an MDM package install adds no
quarantine flag, so it runs. A binary-authorization tool such as Santa, or an EDR allow-list,
must allow that Team ID or the file's hash.

## Load it

- **`osquery/bin/discover --extension PATH`**, which implies `--mcp`. Prefer this: the flag
  loads the extension for that one run of `discover`.
- Or osquery's autoload file: `/var/osquery/extensions.load` on macOS,
  `/etc/osquery/extensions.load` on Linux, listing the path, and `--mcp`. The same file loads
  it into any `osqueryd` the machine runs, and into every `osqueryi`: a scan without `--mcp`
  then starts the extension and never queries it.

Run it on the scheduled writer. A clone has everything. From a release, the default bundle
does not carry this branch, so take the bundle whose name ends in `-mcp`, or add the
`mcp-scan` and `discovery-mcp.sql` assets to the loose files
([where each goes](../README.md#what-a-release-attaches)):

```console
$ ./ai-detection-spec-darwin-mcp.sh --write /var/lib/ai-detection-spec/inventory.json \
      --status /var/lib/ai-detection-spec/status.txt \
      --extension /usr/local/osquery-ext/macadmins_extension.ext
```

`--cache` refuses `--mcp`: it runs no query, so the flag belongs on the `--write` that fills
the cache.

## On a managed Mac: Full Disk Access

macOS privacy protection (TCC) guards `~/Documents`, `~/Desktop`, `~/Downloads`, iCloud Drive
and other apps' data, even from root. Repositories, and their `.mcp.json` files, often sit
there. The extension never uses a grant of its own: macOS charges each read to the program
responsible for it. Measured on macOS 26.6.2:

| what starts the scan | whose grant counts |
|---|---|
| a terminal | the terminal app's |
| a LaunchDaemon running `/bin/bash`, which runs `osqueryi` | osquery's, `io.osquery.agent` |
| a program that is not Apple's, such as the `jamf` agent | that program's. Measured with `python3` standing in; not measured under `jamf` itself |

So a scan from a Jamf policy probably inherits the `jamf` agent's Full Disk Access, and a
scan from your own LaunchDaemon needs a Privacy Preferences Policy Control (PPPC) profile
granting osquery `SystemPolicyAllFiles`. In Jamf Pro that is Configuration Profiles, then
Privacy Preferences Policy Control, with the identifier `io.osquery.agent` and the code
requirement `codesign -dr - /opt/osquery/lib/osquery.app` prints.

Without a grant, a refused file is a gap, not a clean machine. Measured in a macOS 26.6.2 VM
with SIP on, from a root LaunchDaemon: the extension reported the refused `.mcp.json` as a
warning row ("this configuration file could not be read", `reason=denied`), the servers in
readable files were still reported, and the marker read `unhealthy:incomplete`.

## What leaves the machine

`osquery/queries/mcp.sql` selects the columns, on top of the extension's own redaction: the
server's name, the client, the transport, the launcher's name, the package and the version
pinned on it, a remote server's scheme, host and port, whether the client would load it, and
the file that declares it. It selects no environment variable, name or value, no other
argument and no header. The CI scenarios plant a secret in each of those places and assert
none reaches the payload.

A name the extension cannot publish safely arrives as `[redacted:<file>]`. Measured: a
server named `internal tools` did, for the space in it.

## The marker

Every `--mcp` run emits a `kind=scan` row with `id=mcp`:

| `extra` | meaning |
|---|---|
| `ok` | the table was read, and it says every account's configuration was listed in full |
| `unhealthy:incomplete` | the table was read, and some account's configuration was not listed in full |
| `requires:mcp_servers` | `--mcp` was asked for, and osqueryi has no `mcp_servers` table. With `--extension`, `loc` is the path given, whose extension did not load |
| `requires:mcp-scan` | `--mcp` was asked for where `mcp-scan` is not installed beside `discover`, as from a default bundle. `loc` is the path looked at |
| `timeout:30` | the read did not finish within 30s |
| `error` | the read failed, with the table present |

`unhealthy:incomplete` covers what the extension reports as lost: a file it could not read
or parse, a project list it could not read, a project in cloud storage, an account it ran out
of time for, and an account list it could not get at all. It also covers a directory under
`/home` that no local account owns, because the extension reads local accounts only, so an
LDAP, SSSD or AD user's home is never scanned. And it covers a person's declared home that
does not exist, which is how an offline network home looks to the extension, so an account
kept after its home was deleted reads incomplete too. A recorded project outside the user's home is
not a loss: the extension does not look there by design. `osquery/queries/mcp.sql` has the
rule, and `osquery/test/test_mcp_sql.py` holds each case.

The extension's own time limit for the whole scan is set to 20s, below the branch's 30s
bound, so a slow machine reports what was read and `unhealthy:incomplete` rather than
`timeout:30` and nothing. Set `MACADMINS_EXTENSION_WALK_TIMEOUT` to override it.

Without `--mcp` there is no marker: a fleet that never deployed the extension has not failed
to look.

## Not built

- **Windows.** `osquery/bin/discover.ps1` has no `--mcp`, `mcp.sql` is `platform: posix`, and
  the extension's Windows build has no Authenticode signature.
- **MCP server rows in an Extension Attribute.** `--names` prints a known server after the agents
  as `mcp_server:<name>`, and the status line carries `mcp=`. An unknown server's row is in the
  payload only.
- **What the default scan does not read**, in `docs/blind-spots.yaml`: a uvx server running
  now, bunx's and pnpm's caches, a cache moved by `npm_config_cache` or `UV_CACHE_DIR`,
  Windows, and osquery below 5.17.0.
- **Clients the extension does not read**, servers registered by VS Code extensions,
  connectors configured in a cloud account, and configuration passed on a command line.
