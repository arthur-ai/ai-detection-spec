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
# macOS and Linux. The file lists every user's installs, so keep it where only you can read it.
$ mkdir -p ~/gap
$ chmod 700 ~/gap
$ sudo osquery/bin/discover --write ~/gap/scan.json

# For an MCP server a client is configured with, install the extension once and load it
$ sudo osquery/bin/install-extension
$ sudo osquery/bin/discover --write ~/gap/scan.json --extension /usr/local/osquery-ext/macadmins_extension.ext

# Windows, from an elevated cmd
> powershell -NoProfile -ExecutionPolicy Bypass -File osquery\bin\discover.ps1 --write "%USERPROFILE%\scan.json"
```

Paste the rows that name the tool, and every row whose `kind` is `scan`. The scan rows show
whether each part of the scan finished. Do not paste the whole file, and remove usernames,
internal hostnames and private project names from the rows you paste. Delete the file when you
are done.

On Windows, the scan reads no container images or project packages. Those and the other limits
in `docs/limits.md` are known, not gaps.

**What you expected**

Which row, with which `kind` and `id`.

**Environment**

OS and version, architecture, osquery version.
