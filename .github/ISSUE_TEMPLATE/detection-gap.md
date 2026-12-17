---
name: Detection gap
about: A tool the catalog lists that a scan misses
labels: bug
---

> **Stop:** if this is a technique for deliberately *evading* detection rather than a tool we
> simply miss, please email security@arthur.ai instead. See SECURITY.md.

**What is installed**

Tool, version, and how it was installed.

**What the scan returned**

```console
# macOS and Linux
$ sudo osquery/bin/discover --write scan.json

# macOS and Linux, for an MCP server a client is configured with: install the extension
# once, then load it in the scan
$ sudo osquery/bin/install-extension
$ sudo osquery/bin/discover --write scan.json --extension /usr/local/osquery-ext/macadmins_extension.ext

# Windows, from an elevated prompt
> powershell -NoProfile -ExecutionPolicy Bypass -File osquery\bin\discover.ps1 --write scan.json
```

Paste the rows that name the tool, and every row whose `kind` is `scan`. The scan rows show
whether each part of the scan finished. Do not paste the whole file, which lists everything
installed, and remove usernames and internal hostnames from the rows you paste.

On Windows, the scan reads no container images or project packages. Those and the other limits
in `docs/limits.md` are known, not gaps.

**What you expected**

Which row, with which `kind` and `id`.

**Environment**

OS and version, architecture, osquery version.
