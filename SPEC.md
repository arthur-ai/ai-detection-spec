# ai-detection-spec

Version 0.6.1. Draft. Published at https://ai-detection-spec.arthur.ai/0.6/ under the Apache
License 2.0; https://github.com/arthur-ai/ai-detection-spec holds its source. The paths this
document names, such as `schema/catalog.schema.json`, are relative to where it is published.

ai-detection-spec is an open specification for telling which AI agents, agent frameworks and
MCP servers a computer has or uses. It defines what a catalog contains, what evidence a
collector reports, and how a matcher pairs the two. Its goal is that a catalog, a collector and
a matcher written by different people give the same answer about the same machine.

**It is written to be adopted.** Anyone may implement any part of it, in any tool and any
language, and the parts are independent: a catalog from one source, a collector from another
and a matcher from a third interoperate when each conforms (§9). Conformance is defined by
this document, its schemas and its conformance vectors, never by an implementation, including
the one published beside it. Proposals to change it are welcome; §10 says how a change is
versioned.

## 1. Introduction

Existing agent standards describe agents that someone chose to register, such as A2A Agent
Cards, the Open Agentic Schema Framework and the CSA Agent Registry. Others describe what an
agent is built from, such as CycloneDX AI-BOM and SPDX AI. Neither kind answers the question an
endpoint inventory asks: is this software on this machine? The agents an inventory most needs to
find are the ones nobody registered.

This specification answers that question from evidence the machine already holds: an
application's bundle identifier, a package in a package manager's database, a browser
extension's id, a directory an agent creates when it first runs. A catalog lists those
identifiers for each agent, agent framework and MCP server, and says how each one is matched.
A collector, called a binding, reports what it found as rows. A matcher pairs the rows with the
catalog.

Two properties shape everything else:

1. **An empty result is never ambiguous.** A binding that could not read a source reports
   that in its output (§5.2). A reader can then tell a clean machine from a scan that could
   not look everywhere.
2. **Every identifier carries its proof.** An identifier enters a catalog only after an
   installation of the real software produced it, and the catalog records which installation
   (§7).

## 2. Conventions

The key words MUST, MUST NOT, REQUIRED, SHOULD, SHOULD NOT, MAY and OPTIONAL are to be
interpreted as described in RFC 2119 and RFC 8174 when, and only when, they appear in capitals.

| term | meaning |
|---|---|
| agent | software that acts on a user's behalf (§3) |
| agent framework | a library an agent is built with, listed apart from agents (§3.1) |
| MCP server | a Model Context Protocol (MCP) server an agent can reach, listed apart from agents (§3.2) |
| catalog | a document listing agents, agent frameworks and MCP servers, and how to recognise each (§4) |
| route | one way an agent's identity reaches a binding, such as a package name in npm's global packages |
| identifier | a value on a route, such as `@anthropic-ai/claude-code` on an `npm` route |
| binding | a way of collecting evidence for routes, such as osquery (§8) |
| evidence row | one thing a binding observed (§5.1) |
| scan marker | an evidence row that reports on a source rather than on what the source contains (§5.2) |
| MCP server row | an evidence row that reports an MCP server a client is configured to use (§5.3) |
| matcher | software that pairs evidence rows with a catalog's identifiers (§6) |
| finding | one agent a matcher found, with the rows that prove it (§6.6) |

## 3. Scope: what counts as an agent

An agent is software that acts on the user's behalf. That is the whole test. A conforming catalog
MUST NOT list software that fails it, however easy that software is to detect, because counting
it among the agents found on a machine overstates the finding.

These classes fail the test:

| class | why it is not an agent |
|---|---|
| a library an agent is built with | detecting it says a developer imported a protocol. One subclass, the agent framework, is listed apart under its own test (§3.1) |
| a gateway an agent calls through | detecting it says traffic may be proxied |
| a container or language runtime | it is how a binding looks, not what it looks for |
| a model runner | it serves models; an agent is what drives one |
| a completion engine | it suggests, and the user accepts |

A server that an agent calls for its tools, such as a Model Context Protocol (MCP) server,
fails the test as well: it is what an agent can reach, not something that acts. A binding MAY
report the MCP servers a client is configured to use, as MCP server rows (§5.3), and a catalog
MAY list known MCP servers (§3.2). A matcher reports both apart from the agents and MUST NOT
count an MCP server as an agent found.

A catalog declares its own classification vocabulary, with a definition for each term (§4.2).
This version does not fix that vocabulary.

### 3.1 Agent frameworks

An agent framework is a library whose purpose is building software that acts on a user's
behalf. It runs the loop in which a model chooses a tool and the library executes it. A model
client, a protocol SDK, a gateway, a vector store and an observability library are not agent
frameworks: each is used by agents and by software that is not one.

A catalog MAY list agent frameworks, under `agent_frameworks` (§4.5) and never under `agents`.
An agent framework finding says that an agent MAY be built or run on the machine, never that
one is. A matcher MUST report agent frameworks apart from agents (§6.6) and MUST NOT count
them among the agents found.

### 3.2 MCP servers

An MCP server is a Model Context Protocol server: software that offers an agent tools to call.
A catalog MAY list MCP servers, under `mcp_servers` (§4.6) and never under `agents` or
`agent_frameworks`. An MCP server finding says that the MCP server is configured, running or
present on the machine, and which (§6.6). A matcher MUST report MCP servers apart from agents
and agent frameworks and MUST NOT count them among the agents found.

An MCP server's package is an identifier only when running the package runs the MCP server. A
package that serves the protocol as one of its commands, such as a command-line tool with an
`mcp` subcommand, MUST NOT be listed by its package: its presence says the tool is installed,
not that the MCP server is.

## 4. Catalog

A catalog is a JSON document that validates against `schema/catalog.schema.json`. A consumer
MUST reject a catalog that does not.

### 4.1 Document

| member | |
|---|---|
| `format` | REQUIRED. `ai-detection-spec/<major>.<minor>`; this version is `ai-detection-spec/0.6` |
| `platforms` | REQUIRED. The platform names a route may use: `darwin`, `linux`, `windows` |
| `platform_groups` | REQUIRED. Names for sets of platforms, usable wherever a route names a platform. `posix`, for example, is `darwin` and `linux` |
| `classifications` | REQUIRED. §4.2 |
| `routes` | REQUIRED. §4.3 |
| `agents` | REQUIRED. §4.4 |
| `agent_frameworks` | OPTIONAL. §4.5 |
| `mcp_servers` | OPTIONAL. §4.6 |
| `removed` | OPTIONAL. Software the catalog once listed and removed for failing §3, as `{id, what_it_is}`, so that the reason survives the entry |
| `source` | OPTIONAL. Where the document was produced from, for a reader who needs to trace it |

### 4.2 Classifications

A list of `{name, definition}`. Names MUST be unique. Every agent's `classification` MUST be one
of the names.

### 4.3 Routes

`routes` maps a route name to:

| member | |
|---|---|
| `kind` | REQUIRED. The evidence row kind that carries the route (§5.1). Not `scan`, which is reserved for scan markers (§5.2). A route of kind `mcp` reads MCP server rows (§5.3) and declares `reads` |
| `match` | REQUIRED. How an identifier is compared with a row (§6.4) |
| `platform` | REQUIRED. A platform or platform group. Where the route's evidence is collected; it does not filter matching (§6.2) |
| `bindings` | REQUIRED. At least one binding's fields for this route (§8). A route no binding feeds can match nothing |
| `values_from` | OPTIONAL. Another route whose identifiers this route matches, instead of its own (§6.3) |
| `live` | OPTIONAL. `true` when a row of this route says the agent is running, not only installed (§6.6) |
| `retired` | OPTIONAL. `true` when the route identifies nothing. Its kind stays registered, because evidence of that kind is still collected (§6.1) |
| `value_pattern` | OPTIONAL. A regular expression every identifier on the route MUST match in full |
| `purl` | OPTIONAL. The [package-url](https://github.com/package-url/purl-spec) type of the route's identifiers, present only when an identifier alone determines a package URL. A route whose coordinate needs more than the identifier, such as a distribution namespace, does not declare one |
| `reads` | REQUIRED on a route of kind `mcp`, and not allowed on any other. What of an MCP server row the route compares: `package` or `endpoint-host` (§6.4.10). Such a route's `match` is `exact`, `exact-normalised` or `pypi-normalised`, each of which compares one whole value, and `exact` when it reads `endpoint-host`: a host is lowercased as it is read, and either normalisation would compare something that is not a host |
| `managers` | REQUIRED with `reads: package`, and not allowed otherwise. The non-empty list of `manager` values whose `package` the route compares (§6.4.10). A `manager` value is on one route at most, so a row's `manager` picks at most one such route |

### 4.4 Agents and identifiers

An agent is `{id, name, classification, platforms, identifiers}`. `id` is lowercase, with
hyphens, and unique in the catalog. `platforms` lists the platforms the agent can be found on.
`identifiers` is a non-empty list of `{route, value, status}`, with the optional members
described in §7.

A conforming catalog MUST meet all of these:

1. An identifier's `route` exists, and is not a route with `values_from`: an identifier sits
   on the route that owns it.
2. No identifier sits on a retired route.
3. Each of the agent's routes is available on at least one of its platforms, and each of its
   platforms has at least one of its routes.
4. A value on a `home-dir` or `home-prefix` route starts with `~/` and contains no `\`. `/`
   separates its components on every platform (§6.4.7).
5. A value on an `exact-normalised` or `pypi-normalised` route is already in normalised form
   (§6.4.3, §6.4.9).
6. **No two agents claim the same row.** No value of one agent may match a row that a value of
   another agent matches on a route of the same kind. This covers equal values, and also
   containment: a `prefix` value that another agent's value starts with, or a `home-prefix`
   value that another agent's path sits under. Because of this rule, the order in which a
   matcher tries identifiers (§6.5) can never decide which agent a row belongs to.
7. An identifier on a route that declares `purl` carries `purl`: the package URL of that
   type that the identifier names, with no version. One on any other route carries none.
   Route names are the catalog's own, so the schema cannot check this.

### 4.5 Agent frameworks

An agent framework (§3.1) is `{id, name, platforms, identifiers}`: the members of §4.4 except
`classification`, which an agent framework does not carry. The rules of §4.4 apply to an agent
framework as they apply to an agent, and across the two lists together: an `id` is unique
among agents and agent frameworks alike, and rule 6 holds between an agent and an agent
framework as it holds between two agents.

### 4.6 MCP servers

An MCP server (§3.2) is `{id, name, platforms, identifiers}`, as an agent framework is (§4.5).
The rules of §4.4 apply across all three lists: an `id` is unique among agents, agent
frameworks and MCP servers, and rule 6 holds between any two entries of any list.

Only an MCP server's identifiers are compared with an MCP server row (§6.1), so a route of
kind `mcp`, or one whose values it reads, carries a meaning for MCP servers only. An agent or
agent framework lists no identifier on a route of kind `mcp`: it would match nothing. A value
of an agent or agent framework on a route that a route of kind `mcp` reads through
`values_from` is still compared with the rows of that route's own kind.

## 5. Evidence

### 5.1 Evidence rows

A binding reports a JSON array of objects that validates against
`schema/evidence.schema.json`. Each object is one row:

| member | |
|---|---|
| `kind` | REQUIRED. What sort of thing was observed, matching some route's `kind`, or one of `scan` (§5.2) and `mcp` (§5.3), which keep their meaning whether or not a route declares them |
| `id` | REQUIRED. The identifier, in the form that route compares |
| `loc` | Where it lives, usually a path |
| `ver` | Its version, where the source records one, and empty otherwise. A scan marker's is a time (§5.2) |
| `extra` | Kind-specific detail |
| `perms` | Kind-specific capabilities, such as a browser extension's permissions |

A member that is not present reads as the empty string. Every value is a string. A binding MAY
add members, and a matcher MUST ignore members it does not know.

### 5.2 Scan markers

A row of kind `scan` reports on a source rather than on what the source contains. Its `id` names
the source, such as a query or a container daemon. `ver` is the time the source was read, in
unix seconds. `loc` MAY say where the source was looked for. `extra` is the outcome:

| outcome | meaning |
|---|---|
| `ok` | the source was read, and its rows are in the payload |
| `absent` | the binding read the machine, and nothing of the source's kind is there |
| `error` | reading the source failed |
| `no-cache` | a cached payload was asked for and none existed |
| `unreadable:<runtime>` | the source exists in a form the binding does not read, named |
| `requires:<what>` | the binding did not read the source, because something reading it needs is not on the machine. `<what>` names it, such as a table an osquery extension provides |
| `unhealthy:<reason>` | the source answered, but not with its contents. `<reason>` says why, such as an HTTP status |
| `timeout:<seconds>` | reading was stopped after the given bound |

1. **A binding MUST NOT report a source it could not read as a source with nothing in it.** When
   reading fails, it MUST emit a scan marker whose outcome is neither `ok` nor `absent`.
2. A binding SHOULD emit an `ok` marker for each source it read.
3. A binding MUST use `absent` only when it read the machine and found nothing of the source's
   kind. A source that is present and that it did not read is `unreadable:<runtime>`, and one it
   could not look for is `requires:<what>`. Declining to look and finding nothing MUST NOT share
   a word.
4. The vocabulary above is closed in this version. `schema/evidence.schema.json` declares it, and
   adding an outcome is a change to the specification (§10).
5. A binding does not judge staleness. A reader computes a marker's age from `ver` and applies
   its own threshold.

### 5.3 MCP server rows

A row of kind `mcp` is an MCP server row. It reports one MCP server that a client on the
machine is configured to use. It is not evidence for an agent (§3).

| member | |
|---|---|
| `id` | REQUIRED. The MCP server's name, as the client's configuration gives it |
| `loc` | The configuration file that declares the MCP server |
| `ver` | The version the configuration pins, and empty when it pins none. Never the version installed |
| `extra` | A JSON object, as a string, of what the binding established about the MCP server |

The members of `extra`, each a string unless said otherwise and each empty when it does not
apply:

| member | |
|---|---|
| `client` | The client whose configuration declares the MCP server |
| `transport` | `stdio`, `http`, `sse` or `unknown` |
| `launcher` | For an MCP server the client starts: the name of the executable, without its directory |
| `manager` | The package manager or runtime the launcher is, such as `npx`, `uvx` or `docker` |
| `package` | The package or image the launcher runs |
| `endpoint` | For an MCP server the client connects to: its scheme, host and port |
| `state` | Whether the client would load the MCP server: `enabled`, `disabled`, `not_approved`, `unknown`, or `not_applicable` for a client that asks no approval |
| `complete` | The number `1` when every MCP server `loc` declares was reported, and `0` otherwise |

A reader MUST ignore a member of `extra` it does not know.

1. **A binding MUST NOT report a credential.** From an MCP server's configuration it MUST NOT
   report the value of an environment variable or a header, an argument as written, or any part
   of a URL other than its scheme, host and port. Those are where a configuration keeps its
   secrets.
   The one thing it MAY take from the arguments is what `package` and `ver` hold: the package or
   image the launcher runs, and the version pinned on it, each parsed out on its own.
2. A binding that cannot report an MCP server's name safely MUST report the row under a
   placeholder that names `loc`, and MUST NOT leave the row out.
3. A binding that reports MCP server rows MUST emit a scan marker (§5.2) for the source it read
   them from. No MCP server rows, without an `ok` marker, is not a machine with no MCP servers.

## 6. Matching

A matcher takes a catalog and a list of evidence rows. It reports findings, agent framework
findings and MCP server findings (§6.6), unmatched rows, dropped rows, MCP server rows, and
the scan markers sorted into three groups (§6.7).

A matcher MUST reject a catalog with an identifier on a route it cannot index: one the
catalog does not declare, one with `values_from`, or a retired one (§4.4, rules 1 and 2).
Such an identifier would match nothing, and say nothing. A matcher MUST also reject a catalog
that declares a route of kind `scan` (§4.3): a scan marker is never compared with a route, so
the route could match nothing either. It MUST reject a route of kind `mcp` without `reads`,
and a route of another kind with one (§4.3), for the same reason. It MUST also reject a route
of kind `mcp` whose `match` is another mode, one reading `endpoint-host` whose `match` is
not `exact`, a `manager` value on two routes (§4.3), and an
agent or agent framework with an identifier on a route of kind `mcp` (§4.6).

### 6.1 Rows and kinds

A row is compared only with routes of its own kind.

- A row of kind `scan` is a scan marker (§5.2). It is never evidence for an agent.
- A row of kind `mcp` is an MCP server row (§5.3). It is compared with routes of kind `mcp`
  through what each `reads` (§6.4.10), never through its `id`, and only with MCP servers'
  identifiers. It is never evidence for an agent or an agent framework, whatever it holds, and
  it is neither unmatched nor dropped. A matcher MUST report every MCP server row apart from
  the findings, unchanged and in input order, whether or not an MCP server finding also
  carries it.
- A row whose kind no route in the catalog declares is **dropped**. A matcher MUST count dropped
  rows and SHOULD report the count. A kind missing from a catalog otherwise makes evidence
  vanish without a trace.
- A row whose kind is declared, but that no identifier matches, is **unmatched**. A matcher
  SHOULD be able to list unmatched rows on request.

Retired routes still declare their kind, so rows of that kind are unmatched rather than
dropped.

### 6.2 Platform does not filter

A route's `platform` says where its evidence is collected. A matcher MUST NOT discard a row
because of the platform it came from. Rows from several platforms may be matched in one run.

### 6.3 Routes that read another route's values

A route with `values_from: R` matches the identifiers that sit on `R`, and has none of its own.
An identifier matched this way keeps the status it has on `R`.

### 6.4 Match modes

Every comparison is case-sensitive. A line break is a character like any other, so where a
mode compares up to the end of a row's value, a path followed by a line break is not that path.
Only `exact-normalised` trims whitespace (§6.4.3).

#### 6.4.1 `exact`

The row's `id` equals the identifier.

#### 6.4.2 `prefix`

The row's `id` starts with the identifier.

#### 6.4.3 `exact-normalised`

For container image repositories. The row's `id` is a comma-separated list of image references.
Each item is trimmed of surrounding whitespace, empty items are dropped, and each remaining
item is normalised. The identifier matches if it equals any normalised item. To normalise a
reference:

1. Remove leading and trailing whitespace.
2. Remove the tag: everything from the last `:` onwards, if that `:` comes after the last `/`.
   A `:` before the last `/` belongs to a registry port.
3. Remove the first of these prefixes that is present: `docker.io/`, `index.docker.io/`,
   `registry-1.docker.io/`.
4. If what remains is `library/` followed by a name with no further `/`, remove `library/`.

A catalog writes these identifiers already normalised (§4.4). This version does not define
digest references (`@sha256:…`), so an item that carries one, with or without a tag, does
not match.

#### 6.4.4 `home-dir`

The identifier is `~/` followed by a path `P`. It matches a row whose `id` or `loc` is `H` + `P`,
or `H` + `P` + `/`, for any home root `H` (§6.4.7). It does not match anything below `P`, or a
name that only starts with `P`.

#### 6.4.5 `home-prefix`

The identifier is `~/` followed by a path `P`. It matches a row whose `id` or `loc` is `H` + `P`,
or starts with `H` + `P` + `/`. When `P` ends with `/`, it matches anything that starts with
`H` + `P`. It does not match a name that only starts with `P`: `~/.local/bin/tool` does not
match `~/.local/bin/tool-helper`.

#### 6.4.6 `tool-dir`

For packages installed by pipx or uv, which give each tool a directory named after its
distribution. In a row of the route's kind, each of `id` and `loc` that is `H` + `L` + `<name>`,
optionally followed by `/`, yields `<name>`: one or more characters other than a separator of
`H`'s root. `L` is one of `.local/pipx/venvs/`, `.local/share/uv/tools/`,
`AppData/Local/pipx/pipx/venvs/` and `AppData/Roaming/uv/tools/`, the last two being pipx's and
uv's defaults on Windows, and every `L` is tried under every home root. The route matches when
either name equals one of its identifiers.

#### 6.4.7 Home roots

| home root | its separators |
|---|---|
| `/Users/<segment>/`, `/home/<segment>/`, `/root/` | `/` |
| `<drive>:\Users\<segment>\` | `\` and `/` |

`<drive>` is one ASCII letter. `<segment>` is one or more characters other than the root's
separators. Each separator written in a root, and each `/` that §6.4.4 to §6.4.6 write after
`H`, including those in `P`, matches any one of that root's separators: `C:\Users\u\.agent`,
`C:/Users/u/.agent` and `C:\Users\u/.agent` are each `H` + `.agent`. Under a root whose only
separator is `/`, `\` is an ordinary character. Every other character compares as §6.4 says,
`Users` included.

A matcher MUST try every home root for every row, whatever platform the row came from.

#### 6.4.8 Unknown modes

A matcher MUST stop with an error when a catalog declares a match mode it does not implement.
Skipping the route would match nothing, silently.

#### 6.4.9 `pypi-normalised`

For Python distribution names, which several spellings name: a wheel's `dist-info` directory
escapes `-` and `.` as `_`, and a person types any of the three. The row's value is normalised
as Python's package index compares names (PEP 503): lowercase ASCII letters, and each run of
one or more `-`, `_` and `.` becomes a single `-`. The identifier matches if it equals the
result. A catalog writes these identifiers already normalised (§4.4).

#### 6.4.10 What an MCP server row compares

A route of kind `mcp` compares one value of an MCP server row (§5.3), taken from its `extra`,
which the route's `reads` names. When `extra` is not a JSON object, or the member a route
reads is missing, empty or not a string, the row yields no value for that route.

- `package`: the row's `package`, when its `manager` equals one of the route's `managers` and
  the row has no `endpoint`. A row whose `endpoint` is a non-empty string yields no package:
  its MCP server is the host, and a package beside it launches or bridges to that host.
- `endpoint-host`: the host of the row's `endpoint`. It is what follows the first `://` after a
  scheme of an ASCII letter and then ASCII letters, digits, `+`, `-` and `.`, with any userinfo
  up to an `@` removed, up to the first `/`, `?`, `#` or `:`. A host that starts with `[` is an
  IPv6 literal and runs to the next `]`, inclusive. ASCII letters are lowercased. An `endpoint`
  that does not start with a scheme yields no value.

The value is compared by the route's `match` mode as a row's `id` would be. A row's `id` is
never compared: it is a name the user chose, and an MCP server named for an agent is not that
agent.

### 6.5 Evaluation order

For each row that is not a scan marker or an MCP server row:

1. If the row's kind is the kind of a `tool-dir` route, the names its `id` and `loc` yield
   (§6.4.6) are looked up on the `tool-dir` routes, `id`'s first. A match ends the search.
2. Otherwise, the row is tried on each `exact-normalised` and `pypi-normalised` route of its
   kind, in the catalog's route order.
3. Otherwise, it is tried on each remaining route of its kind, in the catalog's route order. For
   each route, the `exact` identifiers are tried first, then `prefix`, then `home-dir` and
   `home-prefix`, each in the order the agents appear.

An MCP server row is tried on each route of kind `mcp`, in the catalog's route order, with the
value §6.4.10 takes from it for that route, against MCP servers' identifiers only.

The first identifier that matches assigns the row to that identifier's agent, agent framework
or MCP server. A row belongs to at most one of them. In a conforming catalog, the order
decides only which identifier is credited, never which entry (§4.4, rule 6; §4.5; §4.6). An
MCP server row yields a value for one `reads` at most (§6.4.10), and a package for one route
at most (§4.3), so the same holds for it.

### 6.6 Findings

For each agent with at least one matched row, a matcher reports a finding with:

- the agent's `id`, `name` and `classification`;
- `evidence`: the matched rows, unchanged and in input order;
- `running: true`, when any evidence row has the kind of a `live` route;
- `superseded`: the `id`s of the evidence rows matched by a superseded identifier, and
  `only_superseded: true` when every evidence row was. Both appear only when at least one row
  was matched by a superseded identifier.

Findings are reported in order of agent `id`. A superseded identifier still produces a finding:
a matcher MUST NOT withhold or downgrade it (§7.1). A matcher MAY add members.

For each agent framework (§3.1) with at least one matched row, a matcher reports an agent
framework finding with the same members except `classification`, in order of agent framework
`id`, apart from the agents' findings. An agent framework finding MUST NOT be reported among
the agents' findings or counted with them.

For each MCP server (§3.2) with at least one matched row, a matcher reports an MCP server
finding with the members of an agent framework finding, plus `configured: true` when any
evidence row is an MCP server row, in order of MCP server `id`, apart from the agents' and the
agent frameworks' findings. An MCP server finding MUST NOT be reported among either or counted
with them. `configured` says a client's configuration names the MCP server; `running` that it
runs; a finding with neither says only that its package or image is on the machine, which can
outlive the configuration that put it there.

### 6.7 Scans, absences and gaps

A matcher sorts scan markers into three groups and reports each one:

| group | outcomes | what it means for the findings |
|---|---|---|
| scans | `ok` | the source was read; its age comes from `ver` |
| absences | `absent` | the source was read, and nothing was there |
| gaps | anything else | the source was not read; the findings are incomplete |

A matcher MUST NOT present findings as complete while a gap is open.

## 7. Provenance

### 7.1 Status

Every identifier has a status:

| status | meaning |
|---|---|
| `current` | installing the software today produces this identifier |
| `superseded` | an installation once produced it, and the release installed today no longer does |

An identifier that no installation of the real software has produced MUST NOT be in a catalog.
There is no third status. A superseded identifier stays in the catalog and keeps matching,
because machines that have not updated still carry it, and those are the machines an inventory
most needs to name.

### 7.2 Proof

An identifier MAY carry `proof`: the observations that produced it. Each one is:

| member | |
|---|---|
| `binding` | REQUIRED. The binding whose rows produced the identifier |
| `scenario` | REQUIRED. The installation procedure that produced it |
| `platform` | REQUIRED. The platform it ran on |
| `run` | REQUIRED. The identifier of that execution |
| `os`, `arch` | The operating system release and architecture, as the machine reported them |
| `agent_version` | The software's version, where the row carried one |

A superseded identifier carries `superseded`: `{last_version, last_proved, by, run}`. These name
the last release that produced it, the date of that proof, and the procedure and execution that
proved it.

A catalog distributed for others to use MUST give every `current` identifier at least one proof.

### 7.3 Proof belongs to a binding

A proof holds only for the binding that produced it. An identifier proved by one binding is not
proved for another, which may read a different source.

### 7.4 Consistency

A superseded identifier MUST NOT be produced by a current proof. If an installation still
produces it, it is current.

### 7.5 What is not proved

A `running` finding says that a route marked `live` matched. This version does not record proof
that a given identifier appears in a live route's rows.

## 8. Bindings

A binding collects evidence rows for the routes it binds. A conforming binding:

1. emits rows as described in §5.1, of the kinds of the routes it binds;
2. emits scan markers as described in §5.2;
3. declares, under `bindings.<name>` on each route it binds, the fields it needs;
4. proves identifiers as described in §7, from its own rows and from installations of the real
   software.

A binding SHOULD report a path as the operating system reports it, without rewriting its
separators or its case. The home roots (§6.4.7) are written for those forms, and a rewritten
path can match nothing.

### 8.1 osquery

The binding named `osquery` declares two fields on each route:

| field | |
|---|---|
| `table` | The osquery table the route's evidence comes from |
| `min_osquery` | The lowest osquery version whose `table` provides what the route needs |

## 9. Conformance

- **A catalog conforms** when it validates against `schema/catalog.schema.json` and meets every
  requirement in §3, §4 and §7.
- **A matcher conforms** when it meets §6 and produces the expected result for every vector in
  `conformance/vectors.json`.
- **A binding conforms** when its output validates against `schema/evidence.schema.json` and it
  meets §8.

Conformance is claimed per role and per version: *an ai-detection-spec 0.6 matcher*. A catalog
states its version in `format`.

Each vector names the section it tests. It carries a catalog, a list of rows and the expected
result:

- which agent, agent framework or MCP server each row belongs to, if any;
- which rows are unmatched or dropped, and which are MCP server rows;
- how the scan markers are grouped;
- the `running`, `configured` and `superseded` members of the findings, and which findings
  are agent frameworks' or MCP servers';
- or, for a catalog a matcher must refuse (§6.4.8, §10), `error`: what the refusal names.

Every match mode has at least one row that must match and one that must not.

## 10. Versioning

The `format` member carries the major and minor version. This document is version 0.6.1.

- A change that alters what a conforming matcher reports for an existing catalog and rows, or
  that removes or renames a member, increases the major version.
- An addition that leaves every existing result unchanged increases the minor version.
- A clarification that changes no requirement increases the patch version.

A consumer MUST reject a document whose major version it does not support. While the major
version is 0, a minor version may also contain breaking changes, so a consumer MUST also
reject a minor version it does not support. A rejection is an error the consumer reports,
never a catalog with no agents.
