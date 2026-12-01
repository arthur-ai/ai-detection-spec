-- name: mcp
-- description: MCP servers each user's AI clients are configured to use, from the Mac Admins osquery extension
-- tables: mcp_servers, users
-- min-osquery: 5.10.0
-- cost: extension
-- platform: posix
--
-- SERVER ROWS, NOT AGENT EVIDENCE (SPEC.md 5.3). A server is not an agent, so no route
-- declares this kind and nothing here is matched against the catalog.
--
-- `mcp_servers` IS NOT A CORE TABLE. It comes from the Mac Admins osquery extension
-- (github.com/macadmins/osquery-extension, v1.5.5 or later), which reads each client's
-- own configuration files. osquery has no table that returns a file's contents, measured
-- on 5.24.0: `augeas` loads no lens for these paths, `curl` refuses `file://`, and `yara`
-- returns offsets. So this is `cost: extension`: it never reaches a composed artifact or
-- the pack, where one missing table fails the whole statement and prints "[\n\n]". It
-- ships as dist/discovery-mcp.sql, and bin/discover --mcp runs it only after asking
-- osquery_registry whether the table is there.
--
-- WHAT LEAVES THE MACHINE IS CHOSEN HERE, COLUMN BY COLUMN, on top of the extension's own
-- redaction. Never `env_keys`, `requested_spec`, `args_count`, `source_context` or `user`:
-- nothing downstream reads them, and a column nobody selects cannot leak.
--
-- Six columns: kind, id, ver, loc, extra, perms. See CONTRIBUTING.md before changing them.
-- `extra` is a JSON object, because a server has more facts than six columns and a
-- comma-joined list would bet that no value holds a comma.
--
-- `user_id`, NOT `uid`: v1.5.5 has no `uid` column, though the extension's README on its
-- main branch describes one. On POSIX `user_id` is the uid as text.
--
-- MATERIALIZED, because the table reads the filesystem on every scan and the marker below
-- must describe the rows above it, not a second reading.
--
-- THE CTE ALREADY HAS THE SIX COLUMNS, in order and aliased, because test/lint.sh reads the
-- contract off the text before the first FROM. Its `perms` is this statement's own working
-- column and never leaves it: `incomplete` on a row that says a real user's configuration
-- was not read in full, which is the extension's own completeness test (its README,
-- "Completeness query") kept to accounts under a home root. Without that bound every
-- Debian host is incomplete, because `sync` has /bin for a home and /bin is a symlink the
-- extension refuses to follow. The diagnostic rows have no server name, so they feed the
-- marker and are not rows.
WITH m AS MATERIALIZED (
  SELECT 'mcp' AS kind, s.server_name AS id, s.pinned_version AS ver, s.source_path AS loc,
         json_object('client', s.client, 'transport', s.transport,
                     'launcher', s.command_basename, 'manager', s.package_manager,
                     'package', s.package_name, 'endpoint', s.url_endpoint,
                     'state', CASE WHEN s.disabled = 1 THEN 'disabled'
                                   ELSE s.approval_state END,
                     'complete', s.scan_complete) AS extra,
         CASE WHEN s.scan_complete = 0 AND s.warning NOT LIKE 'recorded project%'
               AND (u.directory LIKE '/home/%' OR u.directory LIKE '/Users/%'
                    OR u.directory = '/root')
              THEN 'incomplete' ELSE '' END AS perms
    FROM mcp_servers s LEFT JOIN users u ON CAST(u.uid AS TEXT) = s.user_id
)
SELECT 'mcp' AS kind, id AS id, ver AS ver, loc AS loc, extra AS extra, '' AS perms
  FROM m
 WHERE id != ''
UNION ALL
SELECT 'scan', 'mcp', CAST(strftime('%s','now') AS TEXT), '',
       CASE WHEN c.n > 0 THEN 'unhealthy:incomplete' ELSE 'ok' END, ''
  FROM (SELECT count(*) AS n FROM m WHERE perms != '') c
