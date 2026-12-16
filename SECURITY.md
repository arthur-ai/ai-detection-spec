# Security

## Reporting a vulnerability

Email **security@arthur.ai**. You will get an acknowledgement within five working days.

Please include what you found, how to reproduce it, and how you would like to be credited. We
will tell you when a fix ships and will not disclose your report before then without asking you.

## Reporting a detection gap or an evasion

This project exists to find AI agents, agent frameworks and MCP servers, so a second class of
report matters as much as a vulnerability: **something it should find and does not.**

- **An agent, agent framework or MCP server we do not know about, or one we know and miss**, is
  not sensitive. Open a public issue with the *New agent, agent framework or MCP server*
  template or the *Detection gap* template.
- **A technique that deliberately evades detection** is different. Email security@arthur.ai
  rather than opening an issue, and we will work out disclosure with you.

The distinction is between *"you missed this tool"* and *"here is how to hide any tool"*.

## What this project is not

It has **no runtime and no service**. What it puts on an endpoint is the osquery binding: SQL
that osquery executes, and the bash and PowerShell scripts that run it. By default, none of it
makes a network call; the one `curl` in a scan probes the local Docker socket. There is no
agent to compromise and no endpoint to attack.

One capability is an opt-in extension, outside that default: listing the MCP servers that
clients name in their configuration files. It needs the Mac Admins osquery extension, a
third-party binary this project does not build, and the spec does not require it. Its script
and its query are files of their own, which the default bundle does not carry.
`osquery/bin/install-extension` downloads that binary and checks it against a pinned SHA-256.
It is the only endpoint script that reaches the network, and an operator runs it by hand.
An extension you install or load another way is yours to verify
([osquery/docs/mcp.md](osquery/docs/mcp.md#load-it)).

One part does talk to the network, off the endpoint: `bin/classify` sends one anonymous usage
event per run. [`docs/telemetry.md`](docs/telemetry.md) lists every field and how to turn it
off.

The realistic security question is therefore not "can this be exploited" but **"can this be made
to lie"**, and the answer shapes what we treat as severe:

| Concern | Severity |
|---|---|
| An identifier that matches software it should not, creating false findings across a fleet | **High.** Wrong data people act on |
| A query that reads something outside its stated scope, such as file contents or credentials | **High.** Breaks the promise [osquery/README.md](osquery/README.md#what-it-collects-and-what-it-does-not) makes |
| A query that stalls long enough to be dropped by its caller, reporting nothing | **High.** Silence reads as a clean machine |
| Telemetry carrying anything beyond the counts `docs/telemetry.md` lists — a path, a hostname, an identifier, an exception message | **High.** That page is the promise, and `test/test_telemetry.py` is what keeps it |
| A missing identifier for a known agent | Ordinary issue, not a vulnerability |

The third row is the one people underrate: to whatever consumes the output, a scan that timed
out and one that found nothing look identical, so a performance regression is a correctness bug.

## Supported versions

The latest tagged release. Identifiers change weekly, so pin a version and update deliberately
rather than tracking `main`.
