---
name: Detection gap
about: An agent, agent framework or MCP server the catalog lists but a scan fails to find
labels: bug
---

> **Stop:** if this is a technique for deliberately *evading* detection rather than a tool we
> simply miss, please email security@arthur.ai instead. See SECURITY.md.

**What is installed**

Tool, version, and how it was installed.

**What the scan returned**

`--write` runs every branch. On macOS and Linux those include container images and the
packages in each home's virtual environments and `node_modules`. Paste the rows that name the
tool, not the whole file: it lists everything installed.

```console
# macOS and Linux. Add --mcp for a server a client is configured with; it needs the
# extension osquery/bin/install-extension installs.
$ sudo osquery/bin/discover --write scan.json

# Windows, from an elevated prompt
> powershell -NoProfile -ExecutionPolicy Bypass -File osquery\bin\discover.ps1 --write scan.json
```

On Windows, nothing reads a container image or a project's packages. `docs/limits.md` lists
those and the other known limits, which are not gaps.

**What you expected**

Which row, with which `kind` and `id`.

**Environment**

OS and version, architecture, osquery version.
