-- name: mcp
-- description: MCP servers each user's AI clients are configured to use, from the Mac Admins osquery extension
-- tables: mcp_servers, users, file, os_version
-- min-osquery: 5.10.0
-- cost: extension
-- platform: posix
--
-- MCP SERVER ROWS, NOT AGENT EVIDENCE (SPEC.md 5.3). A server is not an agent, so no route
-- declares this kind and nothing here is matched against the catalog.
--
-- `mcp_servers` IS NOT A CORE TABLE. It comes from the Mac Admins osquery extension
-- (github.com/macadmins/osquery-extension), pinned to v1.5.5 in osquery/docs/mcp.md, which
-- reads each client's own configuration files. osquery has no table that returns a file's
-- contents, measured on 5.24.0: `augeas` loads no lens for these paths, `curl` refuses
-- `file://`, and `yara` returns offsets. So this is `cost: extension`: it never reaches a
-- composed artifact or the pack, where one missing table fails the whole statement and
-- prints "[\n\n]". It ships as dist/discovery-mcp.sql, and only bin/mcp-scan runs it, when
-- bin/discover is given --mcp. Those two files are the opt-in MCP extension on an endpoint.
--
-- WHAT LEAVES THE MACHINE IS CHOSEN HERE, COLUMN BY COLUMN, on top of the extension's own
-- redaction. `env_keys`, `requested_spec`, `args_count`, `source_context`, `warning` and
-- `user` never reach a row: nothing downstream reads them, and a column no row carries
-- cannot leak.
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
-- THE CTE `m` ALREADY HAS THE SIX COLUMNS, in order and aliased, because test/lint.sh reads
-- the contract off the text before the first FROM. Its `perms` is this statement's own
-- working column and never leaves it: `incomplete` on a row that says an account's listing
-- is short. The diagnostic rows have no server name, so they feed the marker and are not
-- rows. What counts:
--
--   - AN MCP SERVER ROW, BY `scan_complete`. That flag is the extension's own judgment, made from
--     its closed list of warning codes (`scope()` in tables/mcp_servers/warnings.go).
--   - A DIAGNOSTIC ROW, BY ITS SENTENCE. The extension writes `scan_complete = 0` on every
--     diagnostic row, including the ones that report a loss-free fact, such as a recorded
--     project outside the home. v1.5.5 publishes no code column, and its README says to
--     select a kind of warning with LIKE on the sentence's opening words. So `descriptive`
--     holds the opening words of every code `scope()` classifies as descriptive, copied from
--     v1.5.5. Any other sentence counts, so the list fails safe: a sentence reworded
--     upstream reads `unhealthy:incomplete`, never `ok`.
--   - ONE MORE SENTENCE, REPLACED BY A CHECK OF OUR OWN: the row that counts the login
--     accounts whose home is undeclared or missing. It names no account, and stock macOS
--     always produces it, for `_mbsetupuser`, whose /var/setup does not exist. A person's
--     offline network home lands in it too, and the extension cannot tell offline from
--     absent. So the row does not count, and `homeless` below checks each declared home
--     itself, for the accounts the next bullet counts that can log in (a shell other than
--     nologin or false). One whose home is undeclared, missing, or not a directory makes
--     the marker `unhealthy:incomplete`: the extension skips all three. `file` reports a
--     symlinked directory as a directory, so a symlinked home passes here, and the
--     extension's own row for it counts above. The trade-off: an account kept after its home was deleted
--     reads incomplete until the account is removed too.
--   - EVERY PERSON'S ACCOUNT, AND root. Not every account: Debian's `sync` logs in with
--     /bin for a home, a symlink the extension refuses to follow, and counting it marked
--     every Debian host incomplete. So `person` holds the first uid the OS gives a person,
--     501 on macOS and 1000 on Linux (login.defs' UID_MIN), and an account at or above it
--     counts wherever its home is: bounding on the home read a person's loss under
--     /srv/users, Fedora Silverblue's /var/home or a Mac's external volume as `ok`. Below
--     it, a service account with its home outside /home and /Users does not count. When
--     `os_version` answers nothing, the bound is 501, which counts more, not less. The
--     extension never inspects an account that cannot log in, so `nobody` produces no row.
--     `account` is one row per uid, a person if any account with that uid is one: two
--     accounts sharing a uid once doubled every MCP server row joined to them.
--   - AND A ROW NAMING NO ACCOUNT. When the extension cannot list accounts it returns one
--     diagnostic row with an empty `user_id` (tables/mcp_servers/discover.go). That row
--     joins to no account, and bounding on the account's home alone read it as `ok`: no rows
--     and an `ok` marker, the clean machine this repo exists not to fake.
--
-- A HOME NO ACCOUNT DECLARES IS A HOME NOT READ. The extension lists accounts through
-- osquery's `users` table, which on Linux reads local accounts only, so an LDAP, SSSD or AD
-- user's home under /home is never scanned and no row says so. Such a directory makes the
-- marker `unhealthy:incomplete`. /home only: on macOS /home is an empty automount point,
-- and a folder under /Users with no account is almost always a deleted user's, kept by
-- choice, whose clients nobody can run. Two directories under /home are never a home:
-- lost+found, where /home is its own filesystem, and linuxbrew, the prefix Homebrew's
-- installer creates on Linux with no account for it.
WITH descriptive(words) AS (VALUES
  ('recorded projects lie outside '),
  ('recorded projects are on another host '),
  ('recorded project locations were not usable '),
  ('recorded projects are marked untrusted '),
  ('a settings file recording which project servers are approved '),
  ('a plugin version is present in the cache but is not '),
  ('it could not be established whether this cached plugin '),
  ('the command name in this entry '),
  ('this server''s name could not be published safely '),
  ('the project path in this entry''s location '),
  ('the endpoint in this entry '),
  ('environment variable names in this entry '),
  ('this entry supplies an HTTP header value literally '),
  ('the package this entry launches '),
  ('the account identity the roster supplied '),
  ('this entry passes an option '),
  ('accounts with no usable home directory ')
),
m AS MATERIALIZED (
  SELECT 'mcp' AS kind, s.server_name AS id, s.pinned_version AS ver, s.source_path AS loc,
         json_object('client', s.client, 'transport', s.transport,
                     'launcher', s.command_basename, 'manager', s.package_manager,
                     'package', s.package_name, 'endpoint', s.url_endpoint,
                     'state', CASE WHEN s.disabled = 1 THEN 'disabled'
                                   ELSE s.approval_state END,
                     'complete', s.scan_complete) AS extra,
         CASE WHEN s.scan_complete = 1 OR d.words IS NOT NULL THEN ''
              WHEN a.uid IS NULL OR a.person = 1 THEN 'incomplete'
              ELSE '' END AS perms
    FROM mcp_servers s
    LEFT JOIN account a ON a.uid = s.user_id
    LEFT JOIN descriptive d
           ON s.server_name = '' AND substr(s.warning, 1, length(d.words)) = d.words
),
-- Defined after `m`, which reads them, so that no FROM precedes m's own: test/lint.sh reads
-- `m`'s columns from the first SELECT to the first FROM. SQLite resolves a CTE named later
-- in the same WITH.
person(first_uid) AS (
  SELECT COALESCE((SELECT 1000 FROM os_version WHERE platform != 'darwin'), 501)
),
account(uid, person) AS (
  SELECT CAST(a.uid AS TEXT),
         max(a.uid = 0 OR a.uid >= p.first_uid
             OR a.directory LIKE '/home/%' OR a.directory LIKE '/Users/%')
    FROM users a CROSS JOIN person p
   GROUP BY a.uid
),
homeless AS (
  SELECT u.uid FROM users u CROSS JOIN person p
   WHERE (u.uid = 0 OR u.uid >= p.first_uid
          OR u.directory LIKE '/home/%' OR u.directory LIKE '/Users/%')
     AND u.shell NOT LIKE '%/nologin' AND u.shell NOT LIKE '%/false'
     AND (u.directory = ''
          OR NOT EXISTS (SELECT 1 FROM file h
                          WHERE h.path = u.directory AND h.type = 'directory'))
),
unread AS (
  SELECT f.path FROM file f
   WHERE f.path LIKE '/home/%' AND f.type = 'directory'
     AND f.path NOT IN ('/home/lost+found/', '/home/linuxbrew/')
     AND rtrim(f.path, '/') NOT IN (SELECT rtrim(directory, '/') FROM users)
)
SELECT 'mcp' AS kind, id AS id, ver AS ver, loc AS loc, extra AS extra, '' AS perms
  FROM m
 WHERE id != ''
UNION ALL
SELECT 'scan', 'mcp', CAST(strftime('%s','now') AS TEXT), '',
       CASE WHEN c.n > 0 THEN 'unhealthy:incomplete' ELSE 'ok' END, ''
  FROM (SELECT (SELECT count(*) FROM m WHERE perms != '')
             + (SELECT count(*) FROM homeless)
             + (SELECT count(*) FROM unread) AS n) c
