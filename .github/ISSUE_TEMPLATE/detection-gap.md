---
name: Detection gap
about: An agent, agent framework or MCP server the catalog lists but a scan fails to find
labels: bug
---

> **Stop:** if this is a technique for deliberately *evading* detection rather than a tool we
> simply miss, please email security@arthur.ai instead. See SECURITY.md.

**What is installed**

Tool, version, and how it was installed.

**What the query returned**

```console
$ sudo osqueryi --json < osquery/dist/discovery-darwin.sql    # or discovery-linux.sql
> "C:\Program Files\osquery\osqueryi.exe" --json < osquery\dist\discovery-windows.sql
```

**What you expected**

Which row, with which `kind` and `id`.

**Environment**

OS and version, architecture, osquery version.
