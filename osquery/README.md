# The osquery binding

The first binding of [ai-detection-spec](../SPEC.md): osquery queries that collect
evidence on macOS, Linux and Windows, and the scripts that run them on a machine. The
repository's [catalog](../catalog/catalog.yaml) says which of those things are agents, and
which are agent frameworks or MCP servers, each on a list of its own. [The root
README](../README.md) says what counts as each and how every identifier is proved.

- **It is SQL you can read.** `osquery/dist/discovery-darwin.sql`,
  `osquery/dist/discovery-linux.sql` and `osquery/dist/discovery-windows.sql` are everything
  it collects: names, paths, versions and declared permissions.
- **The inventory names no agent.** It reports what is installed, and matching happens
  later, so a catalog fix re-matches evidence you already collected.
- **One catalog, matched where you need it**: off the machine with `bin/classify`, or on it
  with a query, a Fleet policy or a Jamf Extension Attribute.
- **Its blind spots are [written down](../docs/limits.md).**

## Quickstart

```console
$ git clone https://github.com/arthur-ai/ai-detection-spec
$ cd ai-detection-spec                 # or download the assets from a tagged release
$ brew install --cask osquery          # or https://osquery.io/downloads
$ python3 -m pip install pyyaml        # for bin/classify only; the endpoint needs nothing

# Match on the machine: one query, agent names out
$ sudo osqueryi --json < osquery/dist/agents-darwin.sql
$ sudo osquery/bin/discover --names                   # the same as one line, for a Jamf Extension Attribute

# Match off the machine: evidence out, classify wherever you keep it. discover prints
# nothing and exits 1 when osqueryi fails, so a failed run cannot pass for a clean machine
$ sudo osquery/bin/discover | bin/classify
$ sudo osquery/bin/discover --deep | bin/classify     # the same, plus container images

# On Linux, osquery/bin/discover picks the platform itself, and osqueryi takes agents-linux.sql
$ sudo apt install ./osquery_5.23.1-1.linux_amd64.deb
$ sudo osqueryi --json < osquery/dist/agents-linux.sql

# On Windows, osquery/bin/discover does not run: it is bash. Run osqueryi.exe from cmd,
# because Windows PowerShell 5.1's > writes UTF-16. Keep the || del: on a table it lacks,
# osqueryi.exe prints valid empty JSON and exits 1, which classify would call a clean machine
> "C:\Program Files\osquery\osqueryi.exe" --json < osquery\dist\agents-windows.sql
> "C:\Program Files\osquery\osqueryi.exe" --json < osquery\dist\discovery-windows.sql > inventory.json || del inventory.json
$ bin/classify < inventory.json                       # off the machine, as above
```

`osquery/dist/` is committed, so a clone has nothing to build. Pin a tagged release in
production ([SECURITY.md](../SECURITY.md)). On a fleet, schedule `osquery/bin/discover --write`,
or `osquery\bin\discover.ps1 --write` on Windows, and read the file instead
([Running it on a fleet](#running-it-on-a-fleet)).

`bin/classify` prints each agent with its evidence:

```
Claude Code  [Coding agent]
    file    /Users/dana/.local/bin/claude  2.1.314
    file    /Users/dana/.claude/

OpenClaw  [Personal agent]
    app     ai.openclaw.mac  2026.7.1
            /Applications/OpenClaw.app
    daemon  ai.openclaw.gateway
    npm     openclaw  2026.8.1
```

Agent frameworks and MCP servers follow the agents, each under its own heading
([the root README](../README.md#agent-frameworks-and-mcp-servers) shows that output).

The inventory alone is the evidence rows ([SPEC.md §5.1](../SPEC.md#51-evidence-rows)):

```json
[
  {"kind":"app",  "id":"com.anthropic.claudefordesktop","ver":"1.37937.2","loc":"/Applications/Claude.app"},
  {"kind":"npm",  "id":"@openai/codex",                "ver":"0.150.1"},
  {"kind":"file", "id":"/Users/dana/.local/bin/claude", "ver":"2.1.314"},
  {"kind":"ext",  "id":"kbhkmjgjmpbaeoinipbngmmpjppjlkmm","perms":"tabs,cookies,nativeMessaging,<all_urls>"}
]
```

## Two ways to match

- **Off the machine.** The endpoint runs the inventory, and `bin/classify` matches the JSON
  wherever you keep it. A new identifier re-matches evidence you already have.
- **On the machine.** osquery runs `agents-darwin.sql`, `agents-linux.sql` or
  `agents-windows.sql` and returns one row per agent, agent framework and MCP server found.
  The `class` column says which of the three a row is. Fleet loads `fleet-policies.yml`. A
  Jamf Extension Attribute runs `osquery/bin/discover --names`, which prints one line. A new
  identifier reaches these files only when you redeploy them.

Both ways read the same `catalog/catalog.yaml`: `bin/classify` at run time, the on-machine
files when they are rendered. CI holds the two to the same answer on the same evidence.

## What a release attaches

**28 assets**: `discovery-darwin.sql`, `discovery-linux.sql`, `discovery-windows.sql`,
`discovery-deep.sql`, `discovery-mcp.sql`, `ai-detection-spec.conf`, `identifiers.sql`, `agents-darwin.sql`,
`agents-linux.sql`, `agents-windows.sql`, `projects.sql`, `fleet-policies.yml`, `discover`,
`discover.ps1`, `container-scan`, `mcp-scan`, `classify`, `catalog.yaml`, `routes.yaml`,
`catalog.json`, `channel-public-key.pem`, `catalog.schema.json`, `evidence.schema.json`,
`ai-detection-spec-darwin.sh`, `ai-detection-spec-linux.sh`, `ai-detection-spec-darwin-mcp.sh`,
`ai-detection-spec-linux-mcp.sh`, `ai-detection-spec-windows.ps1`.

Each asset runs on the endpoint or off it. The tables below group them that way, so take the
ones for the place you deploy to.

**On the endpoint: the inventory**

| | |
|---|---|
| `discovery-darwin.sql`<br>`discovery-linux.sql`<br>`discovery-windows.sql` | The query for each platform. `discover` picks between the first two by `uname -s`, so you can ship both. Nothing here runs the third: `discover.ps1` runs the pack, so run it with `osqueryi` ([quickstart](#quickstart)) |
| `discovery-deep.sql` | The container query, a supplement rather than a superset. Only `container-scan` runs it, because the wall-clock bound lives there |
| `ai-detection-spec.conf` | The osqueryd pack, every platform's queries with osqueryd's per-query `platform` field. Take it *instead of* the `.sql` files if you schedule through osqueryd |
| `discover` | Runs the query for its platform and prints one JSON array |
| `discover.ps1` | The scheduled writer on Windows: runs each Windows query of `ai-detection-spec.conf` on its own and writes one JSON file. It reads the pack from `dist/` beside its own `bin/` |
| `container-scan` | Runs the deep query under a time limit |

**Off the machine**

| | |
|---|---|
| `classify` | The reference matcher: evidence in, and agents, agent frameworks and MCP servers out. Never runs on the endpoint |
| `catalog.yaml`, `routes.yaml` | The catalog in this repository's authoring form, which `classify` reads by default. `routes.yaml` must sit beside `catalog.yaml` |
| `catalog.json` | The catalog as the spec defines it ([SPEC.md §4](../SPEC.md#4-catalog)), which any conforming matcher reads, `classify --catalog catalog.json` included: every identifier with its status, its package URL where one exists, and the CI runs that proved it |
| `channel-public-key.pem` | The key that checks the [catalog channel](../docs/catalog-channel.md), for a tool that pulls the newest catalog between releases. Take it from a release, never from the site it checks |
| `catalog.schema.json`, `evidence.schema.json` | The spec's schemas. `classify` validates `catalog.json` against the first before reading it, which needs `jsonschema` |

**On the endpoint: the match**, generated from `catalog.yaml`; redeploy them when it changes

| | |
|---|---|
| `agents-darwin.sql`<br>`agents-linux.sql`<br>`agents-windows.sql` | One row per agent, agent framework and MCP server found, told apart by the `class` column: `sudo osqueryi --json < agents-darwin.sql`. No container images, because those need `container-scan`'s bound, and nothing that needs the projects walk or the MCP extension |
| `identifiers.sql` | The catalog as SQL, for `discover --names`. Keep it in `dist/`, beside `discover`'s `bin/` |
| `projects.sql` | The walk of every venv and `node_modules` under a home, matched on the machine because its rows cannot ship unfiltered. `discover --write` runs it as the `projects` branch; keep it in `dist/`, beside `discover`'s `bin/` |
| `fleet-policies.yml` | One Fleet policy per agent, agent framework and MCP server, per platform: `fleetctl apply -f fleet-policies.yml`. [A few entries get none](docs/deployment.md#fleet-policies) |

**Or, instead of the endpoint files, one script**

| | |
|---|---|
| `ai-detection-spec-darwin.sh`<br>`ai-detection-spec-linux.sh` | The endpoint files, `identifiers.sql` and `projects.sql` for one platform, in one self-extracting script that takes `discover`'s arguments and installs nothing. It needs `base64` and `tar` |
| `ai-detection-spec-windows.ps1` | `discover.ps1` and the pack, in one PowerShell script that takes `discover.ps1`'s arguments and installs nothing. It needs nothing `discover.ps1` does not |

**The opt-in MCP extension**, which lists the MCP servers that clients name in their
configuration files ([osquery/docs/mcp.md](docs/mcp.md)). Nothing above carries it or needs
it.

| | |
|---|---|
| `mcp-scan`<br>`discovery-mcp.sql` | The extension's script and its query, which `discover` uses under `--mcp` or `--extension`. The script goes in `bin/` beside `discover`, and the query goes in `dist/` |
| `ai-detection-spec-darwin-mcp.sh`<br>`ai-detection-spec-linux-mcp.sh` | The one-file script above with those two files added. Take it instead of the default one if you opt in |

Loose files go **side by side**, as `bin/`, `dist/`, `catalog/` and `schema/`, because
`discover` and `classify` each resolve what they need from their own parent directory.

## What it collects, and what it does not

The queries read **names, paths, versions and declared permissions**. They never read a file's
contents, capture a secret or credential, touch browser history, cookies or saved passwords,
or run a discovered binary. Nothing that runs on the endpoint changes the machine or makes a
network call; `curl` talks only to the local Docker socket.

All of that is true by default. Listing the MCP servers that clients name in their
configuration files is an opt-in extension, and it goes further: it loads a third-party
binary, the Mac Admins osquery extension, which reads those files, and a script you run by
hand downloads that binary. If osquery's autoload file lists the binary, it starts on every
scan, including one that never asks for the list ([load it](docs/mcp.md#load-it)). It still
reports no environment variable, no header, and no argument but the package a client launches
([osquery/docs/mcp.md](docs/mcp.md#what-leaves-the-machine)).

`bin/classify` sends one anonymous usage event per run, counts only. `--telemetry-check`
prints it and `AI_DETECTION_SPEC_TELEMETRY=0` turns it off
([docs/telemetry.md](../docs/telemetry.md)).

## What it cannot see

It cannot see inside a VM. Inside a container it sees only what `--deep` reads: images,
running containers and their labels. It cannot see snap and Flatpak packages or AppImage
installs. It reports what an agent *may* do, never what it does. These are limits of the
platform and of osquery's tables, not of the tests:
[docs/limits.md](../docs/limits.md#what-osquery-cannot-see) has the list.

## Containers

An agent in a container leaves nothing on the host that another query reads, so one opt-in
branch asks the Docker daemon, under a wall-clock bound, because `docker_images` never
returns against a daemon that accepts the connection and does not answer.
[osquery/docs/containers.md](docs/containers.md) has the bound, the exit codes and how image names
match.

## Running it on a fleet

Do not run the queries on a synchronous reporting path, because the container branch can
hang. Schedule `osquery/bin/discover --write` and read the file. Its `status.txt` is one line
that tells a clean machine from a branch that could not look. With Jamf, point an Extension
Attribute at `osquery/bin/discover --names`; with Fleet, load `fleet-policies.yml`; with your
own pipeline, store the JSON and run `bin/classify` over it.
[osquery/docs/deployment.md](docs/deployment.md) has the schedule, the status line, the one-file
bundle and what a deployment supplies.

**On Windows the writer is `bin/discover.ps1`**, because `bin/discover` is bash. It takes
`--write`, `--status` and `--cache`, and not `--names`, `--deep` or `--mcp`.
[osquery/docs/deployment.md](docs/deployment.md#windows) has what to schedule on a fleet and how to
read what comes back; the [quickstart](#quickstart) has the one-machine command.

## Scope, so you know what you are getting

**macOS, Linux and Windows ship.** CI installs the real software on macOS runners, on Ubuntu
runners (x86_64 and arm64), in Debian, Rocky, Fedora and Amazon Linux containers, and on
Windows Server 2025 runners. Windows has the queries, the rendered match and the scheduled
writer, `osquery/bin/discover.ps1`, which runs them through `osqueryi`; a native PowerShell
binding, for fleets that run no osquery, is not built.

**Agent frameworks and MCP servers are covered on macOS and Linux**, and so is the opt-in
MCP extension. [docs/limits.md](../docs/limits.md#what-osquery-cannot-see) says what a
Windows scan misses.

Each route's platform, and the osquery table and version floor behind it
([SPEC.md §8.1](../SPEC.md#81-osquery)), are declared in
[`catalog/routes.yaml`](../catalog/routes.yaml). Each platform reads its own tables, so each
composed `discovery-<platform>.sql` runs on its own platform only, though a source query
declared `posix` or `all` is composed into several.

## Requirements

| | Needs |
|---|---|
| macOS | Apple Silicon or Intel. No lower bound has been established |
| Linux | Any distro with dpkg or rpm. One artifact serves both: each package table returns no rows on the other family and exits 0 |
| Windows | osquery's x64 MSI, run as an administrator or SYSTEM. CI runs Windows Server 2025; no lower bound has been established, and osquery's arm64 build is untested |
| osquery | **5.10.0** for `osquery/bin/discover --write`, which runs each query separately and reports any that fail. **5.18.0** to run the whole inventory as one query, for the JetBrains table. **5.17.0** on Windows, for MSIX packages |
| `bash` | 3.2, the macOS system `bash` |
| PowerShell | Windows PowerShell 5.1, for `osquery/bin/discover.ps1` and the Windows bundle. Both run unsigned in ConstrainedLanguage mode, which AppLocker and WDAC impose |
| `python3` 3.7 and PyYAML | Off the machine only: `bin/classify`, `tools/` and `osquery/tools/render_match.py`. `bin/classify` also needs `jsonschema` to read `catalog.json` |

`sudo` lets the queries read other users' home directories; without it you see only your own.
On a Mac, the scheduled scan reads projects in Desktop, Documents and Downloads only with
Full Disk Access. Without it the scan still completes, misses projects there, and reports
`degraded` when one of those folders holds anything
([osquery/docs/deployment.md](docs/deployment.md#schedule-the-scan-then-read-the-file)).
[CLAUDE.md](CLAUDE.md) has the closed list of what the endpoint scripts may call.
