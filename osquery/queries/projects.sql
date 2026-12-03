-- name: projects
-- description: Installed Python and npm packages, in osquery's own roots and in every project under a home
-- tables: python_packages, npm_packages, file, users
-- min-osquery: 5.10.0
-- cost: scheduled
-- platform: posix
--
-- THE SCHEDULED BRANCH, AND THE ONE THAT IS MATCHED ON THE ENDPOINT. It is composed into no
-- dist/discovery-<platform>.sql (the 10s path), not into the deep artifact (the Docker guard
-- is not its guard) and not into the pack (osqueryd would log every row hourly).
-- tools/render_match.py wraps it with the signature table into dist/projects.sql, which
-- returns the environment rows below and only the package rows a signature matched, and
-- bin/discover --write runs that composite as the `projects` branch under its own bound.
--
-- WHY MATCHED ON THE MACHINE, against the rule every other query keeps: the rows cannot
-- ship unfiltered. One conda root is 508 packages and a loaded developer Mac is 10-20k rows
-- across its venvs and node_modules (queries/COST.md), while the payload cap binds near
-- 1150. This file still holds no catalog: the names arrive only in the rendered composite.
--
-- Six columns: kind, id, ver, loc, extra, perms. See CONTRIBUTING.md before changing them.
--
-- ENUMERATE, DO NOT MATCH: no package name appears below (tools/check_no_catalog.py).
--
-- `pysite` AND `nodeproj` ROWS ARE WHAT MAKE AN EMPTY RESULT READABLE. The composite ships
-- matched package rows only, so without one row per environment a machine with no venvs and
-- one whose venvs carry no framework would read the same. Their routes are retired: a
-- directory identifies nothing, and the kind stays registered so bin/classify reports them
-- unmatched rather than dropped.
--
-- THE WALK IS TWO STAGES AND PRUNED BY NAME, measured on a loaded developer Mac: a flat
-- '/Users/%/%/.../site-packages/' to five levels took 123s with the parse, this shape 4s for
-- the walk and ~15s with it. Stage 1 lists each home's top-level directories, hidden ones
-- included, and drops by path the trees that are huge and hold no project (Library,
-- Applications, Pictures, Music, Movies, Public, .Trash, .cache, .cargo, .rustup, .docker,
-- .gradle, .m2) or that another arm or route already reads: .local (pipx and uv tool
-- directories, the pypi route), .pyenv, miniconda3 and anaconda3 (python_packages' own
-- roots, the third arm), .nvm and .bun (npm_packages' own prefixes, queries/packages.sql) and
-- .npm (the npx cache, which queries/filesystem.sql records as unread). Stage 2 looks up to
-- four levels below each for a site-packages or a node_modules, anchored under it with
-- `f.path LIKE k.path || '...'`, which osquery pushes down per directory.
--
-- THREE osquery FACTS THE PATTERNS ENCODE, each a silent empty when forgotten. `%` never
-- matches a dot-directory, so `.venv` needs the `.%` pattern beside each plain one. `%%`
-- recurses only at the END of a pattern. A directory row's `filename` is `.`, so the
-- exclusions test `path`, never `filename`.
--
-- DEPTH IS A STATED LIMIT: a venv or node_modules more than five levels below a home, or
-- under a hidden directory on the way, is not seen (docs/blind-spots.yaml). Neither is
-- anything under Desktop or Documents when the process lacks Full Disk Access: macOS refuses
-- the read and osquery returns nothing, exit 0.
--
-- `extra` IS 'project' FOR A WALKED ENVIRONMENT and '' for one of python_packages' own roots,
-- so a reader can tell a project's venv from a global install. A dependency hoisted into a
-- project's node_modules is indistinguishable by path from a direct install: a project that
-- depends on an agent's npm package reports that agent with extra=project.
--
-- NESTED node_modules ARE DROPPED by the structural predicate queries/packages.sql uses, so a
-- project is one nodeproj row and npm_packages walks its tree once. The WITH at the top is
-- why this file is one branch rather than several: the roots are named once and read by two
-- arms each. test/lint.sh skips the clause before reading the first arm.
WITH homes AS (
  -- Real users' homes only, as queries/filesystem-linux.sql anchors them: a system account's
  -- home is /usr/sbin or /, and walking those is the whole disk.
  SELECT directory AS home FROM users
   WHERE directory LIKE '/Users/%' OR directory LIKE '/home/%' OR directory = '/root'
  UNION
  SELECT rtrim(path, '/') FROM file
   WHERE path LIKE '/home/%/' OR path = '/root/' OR path LIKE '/Users/%/'
),
top AS (
  SELECT f.path FROM homes h CROSS JOIN file f ON f.path LIKE h.home || '/%/'
  UNION ALL
  SELECT f.path FROM homes h CROSS JOIN file f ON f.path LIKE h.home || '/.%/'
),
kept AS (
  SELECT path FROM top
   WHERE path NOT LIKE '%/./' AND path NOT LIKE '%/../'
     AND path NOT LIKE '%/Library/' AND path NOT LIKE '%/Applications/'
     AND path NOT LIKE '%/Pictures/' AND path NOT LIKE '%/Music/'
     AND path NOT LIKE '%/Movies/' AND path NOT LIKE '%/Public/'
     AND path NOT LIKE '%/.Trash/' AND path NOT LIKE '%/.cache/'
     AND path NOT LIKE '%/.cargo/' AND path NOT LIKE '%/.rustup/'
     AND path NOT LIKE '%/.docker/' AND path NOT LIKE '%/.gradle/'
     AND path NOT LIKE '%/.m2/'
     AND path NOT LIKE '%/.local/' AND path NOT LIKE '%/.pyenv/'
     AND path NOT LIKE '%/miniconda3/' AND path NOT LIKE '%/anaconda3/'
     AND path NOT LIKE '%/.nvm/' AND path NOT LIKE '%/.bun/'
     AND path NOT LIKE '%/.npm/'
),
pyroots AS (
  SELECT rtrim(f.path, '/') AS dir FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || 'lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '.%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/.%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/.%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/%/%/lib/python%/site-packages/'
  UNION ALL
  SELECT rtrim(f.path, '/') FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/%/.%/lib/python%/site-packages/'
),
nmroots AS (
  -- The directory that HOLDS node_modules, which is what npm_packages.directory means.
  SELECT substr(f.path, 1, length(f.path) - length('/node_modules/')) AS dir FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || 'node_modules/'
  UNION ALL
  SELECT substr(f.path, 1, length(f.path) - length('/node_modules/')) FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/node_modules/'
  UNION ALL
  SELECT substr(f.path, 1, length(f.path) - length('/node_modules/')) FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/node_modules/'
   WHERE f.path NOT LIKE '%/node_modules/%/node_modules/'
  UNION ALL
  SELECT substr(f.path, 1, length(f.path) - length('/node_modules/')) FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/%/node_modules/'
   WHERE f.path NOT LIKE '%/node_modules/%/node_modules/'
  UNION ALL
  SELECT substr(f.path, 1, length(f.path) - length('/node_modules/')) FROM kept k
   CROSS JOIN file f ON f.path LIKE k.path || '%/%/%/%/node_modules/'
   WHERE f.path NOT LIKE '%/node_modules/%/node_modules/'
)
SELECT 'pysite' AS kind, dir AS id, '' AS ver, dir AS loc, '' AS extra, '' AS perms
  FROM pyroots
UNION ALL
SELECT 'pip', p.name, p.version, p.directory, 'project', ''
  FROM pyroots r CROSS JOIN python_packages p ON p.directory = r.dir
UNION ALL
-- python_packages' OWN ROOTS: the interpreter installs it knows (conda, pyenv, Homebrew,
-- Poetry's virtualenv cache, the user site). 18s on the developer Mac above, with one conda
-- root's 508 packages counted twice through a lib/python3.1 symlink.
SELECT 'pip', name, version, directory, '', ''
  FROM python_packages
UNION ALL
SELECT 'nodeproj', dir, '', dir, '', ''
  FROM nmroots
UNION ALL
SELECT 'npm', p.name, p.version, p.path, 'project', ''
  FROM nmroots r CROSS JOIN npm_packages p ON p.directory = r.dir
 WHERE p.path NOT LIKE '%/node_modules/%/node_modules/%'
