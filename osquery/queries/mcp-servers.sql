-- name: mcp-servers
-- description: Packages npx and uvx fetched, and npx-launched packages running now
-- tables: file, processes
-- min-osquery: 5.17.0
-- cost: fast
-- platform: posix
--
-- Six columns: kind, id, ver, loc, extra, perms. See CONTRIBUTING.md before changing them.
--
-- ENUMERATE, DO NOT MATCH: no package name appears below (tools/check_no_catalog.py). The
-- catalog's `mcp_servers` (SPEC.md 3.2) are what reads these rows today. No agent sits on
-- the `npx` or `uv` routes, for the reason under the first branch.
--
-- WHAT A CLIENT LAUNCHES, NOT WHAT IT IS CONFIGURED TO LAUNCH. An MCP client starts a local
-- server as `npx <pkg>` or `uvx <pkg>`, which fetch it into a cache rather than install it,
-- so no package table sees it. Core osquery cannot read the clients' configuration files
-- (osquery/queries/mcp.sql says why), so this file reads the caches and the processes
-- instead. A cache entry outlives the configuration that caused it: these rows say a
-- package was fetched, never that a client still uses it.
--
-- min-osquery IS 5.17.0, where `file` gained `symlink_target_path`. A column the table
-- lacks fails the statement, so on 5.10 to 5.16 the composed artifact fails whole, as it
-- does below 5.18.0 for queries/jetbrains.sql. `osquery/bin/discover --write` runs this
-- branch on its own and reports it as `error` (docs/blind-spots.yaml).
--
-- HOMES ARE GLOBBED, not joined from `users`: a single `%` is one path component, and
-- /home and /Users each hold every person's home on the platform that has them.

-- NPX'S CACHE, one row per package per home. npx installs the asked-for package and its
-- dependencies flat under ~/.npm/_npx/<hash>/node_modules/, so a directory cannot tell them
-- apart (1938 directories on a reference Mac). The `.bin` links can, nearly: npx runs the
-- asked-for package through one, so it is always among their owners, and a dependency is
-- only when it ships a command of its own. Measured on a Mac, 2026-12-04: 22 cache entries,
-- 194 owners across them, every asked-for package among them, 0.24s. That residue is why
-- no agent is catalogued on this route: a dependency's command is a package someone's tool
-- pulled in, not one a person ran.
--
-- `loc` IS THE CACHE, not the entry: one package fetched into several entries is one row,
-- 77 rows against 194 on the same Mac.
SELECT 'npx' AS kind,
       regex_match(symlink_target_path,
                   '^\.\./((?:@[A-Za-z0-9][A-Za-z0-9._-]*/)?[A-Za-z0-9][A-Za-z0-9._-]*)/', 1) AS id,
       '' AS ver,
       regex_match(path, '^(.*/\.npm/_npx)/', 1) AS loc,
       '' AS extra, '' AS perms
  FROM file
  WHERE path LIKE '/Users/%/.npm/_npx/%/node_modules/.bin/%'
     OR path LIKE '/home/%/.npm/_npx/%/node_modules/.bin/%'
     OR path LIKE '/root/.npm/_npx/%/node_modules/.bin/%'
  GROUP BY id, loc
  HAVING id IS NOT NULL
UNION ALL
-- UV'S CACHED ENVIRONMENTS, one row per distribution per home. `uvx <pkg>` builds an
-- environment once and keeps it, linked from ~/.cache/uv/environments-v2/, and `uv run
-- --with` does the same. Nothing in one marks the asked-for package: uv writes REQUESTED into every
-- dist-info. So these are every distribution in those environments, dependencies included.
--
-- THE ENVIRONMENTS, NOT THE WHOLE CACHE: archive-v0 also unpacks every wheel any project
-- installed. Measured on the same Mac: 544 names in the cache against 166 in the
-- environments, which still held the uvx-launched server a client was configured with.
-- The cache's 544 would have taken that Mac's payload from 21.3KB to 26.6KB of its 30KB.
--
-- `id` IS THE DIST-INFO NAME, as the wheel wrote it, which escapes `-` and `.` as `_`. The
-- `uv` route compares it `pypi-normalised` (SPEC.md 6.4.9). `ver` is empty: one name sits in
-- several environments at several versions, and a row per version was 685 rows, not 166.
-- `environments-v%`, because uv versions its cache layout and a new one is a new name.
SELECT 'uv',
       regex_match(path, '/([^/]+)-[^-/]+\.dist-info/$', 1) AS id,
       '',
       regex_match(path, '^(.*/\.cache/uv)/', 1) AS loc,
       '', ''
  FROM file
  WHERE path LIKE '/Users/%/.cache/uv/environments-v%/%/%/lib/%/site-packages/%.dist-info/'
     OR path LIKE '/home/%/.cache/uv/environments-v%/%/%/lib/%/site-packages/%.dist-info/'
     OR path LIKE '/root/.cache/uv/environments-v%/%/%/lib/%/site-packages/%.dist-info/'
  GROUP BY id, loc
  HAVING id IS NOT NULL
UNION ALL
-- RUNNING: A PACKAGE NPX LAUNCHED, read off the process that runs it, and named through the
-- `.bin` link it runs from. `proc` is liveness (queries/running.sql), so an agent launched
-- through npx reads as running on its own `running_npm` route, and a server on
-- `running_npx`.
--
-- NOT npx's PROCESS TITLE. npm retitles itself `npm exec <positionals>`, which names the
-- package for `npx @playwright/mcp` and only the command for `npx --package=<pkg> <cmd>`:
-- measured in node:22-bookworm-slim, `npx -y --package=@upstash/context7-mcp context7-mcp`
-- read `npm exec context7-mcp`. The process npm starts runs
-- ~/.npm/_npx/<hash>/node_modules/.bin/<cmd>, under node or directly, on macOS and Linux
-- alike, and that link names the package either way. A shell whose command line merely
-- mentions such a path is not that package running, so the path must be the executable or
-- a runtime's first argument. The path may hold a space, because a home may
-- (`/Users/Dana Smith`): the capture runs from the first `/` to the link, and the `file`
-- join keeps it only when that is a real path, which `/bin/sh -c /home/...` is not.
--
-- `loc` IS THE LINK, NOT THE CLIENT, because `loc` is matched as a path (SPEC.md 6.4.4):
-- Claude Code's native install runs from a path its own `process_paths` value names, so a
-- MCP server row carrying it would be credited to Claude Code. The client that launched npm is
-- `extra`'s `client`, the executable path of npm's parent: npm is the server's parent on
-- macOS and its grandparent on Linux, where `sh -c` sits between. Empty when npm is
-- neither, or when the reader may not see the path. Only the link's target leaves the
-- command line, which can carry a token.
SELECT 'proc',
       regex_match(b.symlink_target_path,
                   '^\.\./((?:@[A-Za-z0-9][A-Za-z0-9._-]*/)?[A-Za-z0-9][A-Za-z0-9._-]*)/', 1) AS id,
       '',
       r.bin AS loc,
       json_object('client', r.client) AS extra,
       ''
  FROM (SELECT regex_match(p.cmdline,
                           '^(?:(?:[^ ]*/)?(?:node|nodejs|bun|deno) +)?(/.*?/\.npm/_npx/[0-9a-f]+/node_modules/\.bin/[^/ ]+)', 1) AS bin,
               CASE WHEN a1.cmdline LIKE 'npm exec%' THEN coalesce(a2.path, '')
                    WHEN a2.cmdline LIKE 'npm exec%' THEN coalesce(a3.path, '')
                    ELSE '' END AS client
          FROM processes p
          LEFT JOIN processes a1 ON a1.pid = p.parent
          LEFT JOIN processes a2 ON a2.pid = a1.parent
          LEFT JOIN processes a3 ON a3.pid = a2.parent
         WHERE p.cmdline LIKE '%/.npm/_npx/%/node_modules/.bin/%') r
  CROSS JOIN file b ON b.path = r.bin
  GROUP BY id, loc, extra
  HAVING id IS NOT NULL
