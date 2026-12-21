---
name: add-to-catalog
description: Add an agent, an agent framework or an MCP server to catalog/catalog.yaml, or a missing install route or identifier to an existing entry — decide which list it belongs on, if any, read every value off a real install, prove it in a scenario that can tell it from a lookalike, record the observation, and regenerate osquery/dist/ and the docs. Use when asked to add, catalog or detect a new AI agent, tool, extension or app, a framework an agent is built with (LangChain, CrewAI), or an MCP server, by its package, image or remote host, or to cover another way an existing one installs.
---

# Adding to the catalog

The catalog holds three lists — `agents:`, `agent_frameworks:` and `mcp_servers:` — and one
process serves all three. Steps 2 to 6 are the same for each; where a list differs, the step
says so, and step 4 has a section per list.

The gates already refuse the mechanical mistakes: an entry no scenario installs, a value two
entries claim, an agent's value on an MCP server route, a stale `osquery/dist/` or
`docs/agents.md`, a scenario in no CI matrix. This skill is for what they cannot see — which
list it belongs on, whether every route is covered, whether each value came off a real
install, and whether the scenario can tell a match from a lookalike.

The rules live in `CONTRIBUTING.md` (**Adding an agent or an identifier**), the headers in
`catalog/catalog.yaml` (the file's, and the ones above `agent_frameworks:` and
`mcp_servers:`), and the comment on each route in `catalog/routes.yaml`. Read those; this is
the order to apply them in.

## 1. Decide which list, if any

- **An agent acts on the user's behalf**: `SPEC.md` §3.
  - **Judge a borderline extension or client by its package, not its listing**: what its
    commands or content scripts do. Sider and Merlin read as chat sidebars from their
    listings and were nearly left out; their bundles type into pages.
  - **Something bundled with an editor** reports the editor, not a fleet's choice of agent.
    Copilot in VS Code is in `docs/blind-spots.yaml` for that reason.
  - `classification` is deployment shape, from the `classifications:` list. Not risk.
- **An agent framework runs the agent loop**, where a model chooses a tool and the library
  executes it (`SPEC.md` §3.1). It is never an agent, and carries no `classification`. A
  model client (`openai`), a protocol SDK (`mcp`) or a gateway (`litellm`) is neither, and
  each is in `removed:` or a scenario's negative controls.
- **An MCP server is what an agent can reach** (`SPEC.md` §3.2), never an agent. It is listed
  by the package a client launches, the image it runs, or the host it connects to. A package
  that serves MCP as one of its commands (`sentry mcp`, `snyk mcp`) is not listed by its
  package; a bridge (`mcp-remote`) or a developer's tool (the Inspector) is not a server; a
  host other services share (`api.githubcopilot.com`) is not listed, because the host would
  name the gateway rather than the server.
- **Check it has not been decided already.** `removed:` and the `CONSIDERED AND NEVER ADDED`
  blocks, the one beneath `removed:` and the one in the `mcp_servers:` header, carry
  reasons. Do not re-litigate either without new evidence.
- **Declined?** Add it to the considered block for its list, with the reason. `removed:` is
  only for entries the catalog once carried.

## 2. List every route before writing anything

One entry per tool, carrying **every** way it installs. An identifier written for one route is
blind to a fleet that used another.

- **Which routes a list uses:**
  - An agent: cask or formula, npm, uv or pipx, the vendor's curl installer, deb or rpm, a VS
    Code, JetBrains or Chrome extension, a desktop app, a container image.
  - A framework: `pypi` and `npm`. A `pypi` value reaches a uv or pipx tool directory, and
    through `python_packages`, which borrows it, any site-packages, the projects walk's venvs
    included; an `npm` value reaches a global install and a walked project's
    `node_modules`. **The top-level package only**: `langchain-core` and `@langchain/core`
    arrive as dependencies of software that is not an agent.
  - A server: `npx` and `uv` for a package a client fetches, `images` for a container, and
    `mcp_endpoints` for a remote host. `configured_npm`, `configured_pypi` and
    `configured_images` borrow those values (`values_from`), so a server lists nothing on
    them, and an agent or framework lists nothing on any route of kind `mcp`.
- **Check whether the entry already exists**, by product name rather than id:
  `grep -n -i "<name>" catalog/catalog.yaml`. A renamed product sits under its new id — Amazon
  Q Developer's CLI is `kiro-cli`, while `amazon-q` is its editor extension. A missing route
  on an existing entry is a common change, and a second entry for one tool is a duplicate.
- **Map each route to `catalog/routes.yaml`** and read that route's comment: it says which
  column the value is compared to and, where one has happened, the trap that cost an
  identifier (`vscode_extensions` is `name`, never `publisher_id`; `jetbrains_plugins` is the
  directory, not the plugin.xml id; a `uv` row is a dist-info name, compared by PEP 503).
  Each route's `platform:` is there too, and the entry's `platforms:` must agree. Each
  platform listed needs a CI scenario on it that produces one of the entry's identifiers, or
  the coverage gate fails: list only the platforms a run proves. The projects walk and
  `mcp-servers.sql` are posix, so agent frameworks and MCP servers are `[darwin, linux]`.
- **Not identifiers**: a generic name (Cursor writes `~/.local/bin/agent`, Grok
  `~/.grok/bin/agent`), a listening port, a package a third party publishes for the vendor's
  tool (npm `hermes-agent`). Leave them out and say why in the entry's comment, as `hermes`
  does.
- **No route reaches it** (a snap, an AppImage with no `.desktop` file, a Windows venv): it
  goes in `docs/blind-spots.yaml`, not the catalog. A new route is a bigger change than this
  skill — `routes.yaml` plus a query — so read the `routes.yaml` header and
  `osquery/CLAUDE.md`'s *Traps* first.

## 3. Read each value off a real install

Never from vendor docs, Homebrew metadata or a store listing: the README's `bot.molt.mac` story
is why.

- The scenario in step 4 is the install. Read the value off its payload, or off `osqueryi` on a
  machine that has it, using the table the route names. 129's and 128's setups print what
  osquery read, so a value is copied from the log and never typed.
- **A command name is often not the package name.** `hermes` is `hermes-agent` on every
  registry; `aider` installs as `aider-chat`; Context7's command is `context7-mcp` and its
  package `@upstash/context7-mcp`.
- **A `state_dirs` value usually needs the agent run**, not just installed. `hermes`'s comment
  records which install routes create its directory and which leave it for first run.
  `--help` and `--version` often write nothing. A one-line prompt without credentials usually
  does, and fails harmlessly at authentication: 93's header names the command that worked for
  each agent, such as `qwen -p` and `droid exec`.
- **A server's host is the one exception**, because nothing installs a remote server, so no
  install has a host to read. Take the host the vendor documents, put that page's URL above
  the entry, and use the vendor's own heading there as `name`. Step 4 makes CI prove the host
  answers as an MCP server; if the page is gone, the host is unverified and is declined, as
  Atlassian's was.
- **Comment each value with where it was read**: scenario, date, version and path, as the
  entries after `opencode` and the frameworks do. That comment is the provenance a reviewer
  checks. A value only CI can read is commented as pending until the PR's run reads it, and
  then the comment cites that run's id, as `crush`'s rpm value does.
- **If the local macOS guest cannot reach a download**, read the bundle id off the shipped
  dmg's `Info.plist` on the host, and leave what the local run could not prove for CI — then
  say so in the commit (step 6). A hang rather than an error is the usual sign: on 2026-10-07
  Tart guests on a maintainer's Mac reached IPv6 hosts only.

## 4. Prove it in a scenario

Add the entry to a scenario's `classified.must_find`, which reads all three lists.

What makes the scenario prove the identifier rather than the entry, whichever list it is on:

- **The new value should be the only witness on that host.** If another route also names the
  entry there, `must_find` passes with the new value wrong. 84's `why` says this outright.
  Hold a second witness absent with `must_not_contain_text`, as 87 holds `~/.pi` after an npm
  install that is not run. `must_not_claim_text` asserts only that nothing claims a row, which
  a directory the catalog declines passes while present, and `tools/ci_scope.py` runs a
  scenario carrying it on every catalog edit, because it names no entry.
- **A scenario finds exactly its `must_find`**: anything else the classifier finds fails it.
  So `classified.lookalikes` is not a check. It names every entry the new rows could be
  mistaken for, and the converse, so that a change to one reruns the scenario: 85 lists
  `cline` because `roo-cline` contains its id, and 78 lists `claude-code` while installing
  Cline. Every check starts with `must_` or `must_not_`: `contain` is checked against the
  scanner's rows and `claim` against what a finding cites, `_text` is a string anywhere in a
  row and `_row` the fields of one row. `tools/scenarios.py` holds each key and what it
  asserts (`must_contain_text`, `must_not_contain_text`, `must_contain_row`,
  `must_not_contain_row`, `must_not_claim_text`, `must_not_claim_row`), and refuses one it
  does not read.
- **Install a negative control where one exists, and prove it installed.** A control that
  never installed reads exactly as one declined. 129 fails its setup unless `langchain-core`,
  `openai`, `mcp` and `litellm` are present, and 61 and 128 fetch `mcp-remote` beside the
  servers.
- **Add a lookalike to `test/test_matcher.py`** and assert it is declined, where one exists —
  a generic sibling binary, an id another id contains, or the same name on another registry.
  npm's unscoped `amp`, `crush`, `jules` and `qwen-code` are other people's packages, and
  homebrew-core's `amp` is a text editor.
- **Break it once.** Remove the value from the catalog and confirm the matcher check or the
  scenario goes red. If it stays green, it proves nothing.

### An agent

Extend an existing scenario when the route and platform fit; start a new one when:

- **two routes install the same binary name.** They cannot share a host: npm opencode is in
  71, its curl installer in 84.
- **the download is large.** 13 was split from 10 for Dia's download size, and a separate
  scenario is a separate CI job.
- **it is an older generation** of something another scenario installs current.

**A Chrome extension is added to no scenario by hand.** For each scenario that declares
`every_extension`, `python3 tools/scenarios.py --write` lists the catalog's ids in its
`extension-ids.txt`, its setup installs them, and each agent is in its `must_find`.

### An agent framework

Add it to the existing installs rather than a new scenario: the identifiers are read off the
same two tables either way, and a scenario per framework is a CI job per framework.

- **Linux**: `129-linux-agent-frameworks`. A Python framework joins the `uv pip install` into
  `~/proj/agents/.venv`, an npm one the `npm install` in `~/proj/web`. It is `scheduled`,
  because only the projects walk that `bin/discover --write` runs reaches a project.
- **macOS**: `25-python-agents` (the `venv_with "$HOME/proj/agent"` line) for Python,
  `20-cli-agents` (`agent_frameworks_once`) for npm.
- **The controls are the framework's own core packages.** Name each as an exact row under
  129's `must_not_claim_row`, as `langchain-core` is, and add it to the setup's check that
  the controls installed. Exact rows, because `openai` is a prefix of `openai-agents`.
- **If the resolver refuses the set**, split the venv and say which pair conflicts, rather
  than dropping one (129's header).
- **A documented global install** (`uv tool install crewai`) is the `pypi` route's tool
  directory, proved in the agents' Python scenarios as `crewai` is in 72.

### An MCP server

Every server is proved in both `61-mcp-servers` (macOS) and `128-linux-mcp-servers`, and goes
in both `must_find` lists.

- **A package**: fetch it, with a pinned version, beside the existing ones:
  `retry "npx <pkg>" … npx -y <pkg>@<ver> --help` or
  `uvx --python 3.12 <pkg>@<ver> --help`. `--help` exits once the package is fetched, so
  nothing is left running; check that it does for the new package, or the setup hangs. **A
  configured package proves nothing**: `claude mcp add` of the package alone does not cover
  its `npx` or `uv` value, which only a fetch or a run does.
- **A host**: add `<id>=<url>` to the `for pair in …` loop. The loop runs
  `test/lib/mcp-initialize.sh` first, which passes only on a 401 naming OAuth resource
  metadata or a 200 carrying an `initialize` result, and fails the setup otherwise; then it
  configures a client with the host, which yields the MCP server row the host is compared with.
- **An image**: pull it in `79-linux-image` and add it to 79's `must_find`; it is Linux only.
  A `docker run` configuration in 61 or 128 is the configured grade, not the proof.
- **Running** needs no scenario of its own: `running_npx` borrows the `npx` values, and
  Context7 already holds that route.
- **Configured servers are read by the Mac Admins extension v1.5.5**, whose managers are the
  ones `configured_*` list. A server launched another way is found fetched or running, never
  configured.

### Mechanics, for every list

- `setup.sh` sources `test/lib/guest.sh` (macOS: `need_brew`, `need_node`) or
  `test/lib/guest-linux.sh` (`need_user`, `try`, `try_user`, `install_vscode_ext`,
  `install_jb_plugin`); both carry `retry`. Wrap every download and install in it, npm
  included; the helpers already do. On Linux an npm install is
  `retry "<label>" try "<label>" npm install -g …`, so each failed attempt prints npm's reason
  (93). Running out should `WARN` and continue, so the assertion names which entry is
  missing, or `exit 1` when nothing after it can run.
- **`need_node <major>` follows the package's declared `engines.node`**, not the version a run
  happened to pass on. Qwen Code declares 22 and passed on 20.
- **Download a package installed as root to `mktemp`**, keeping the suffix dnf keys on, as 95
  and `need_chrome` do. A fixed `/tmp` name can be planted before the install.
- **A Windows scenario is `setup.ps1`**, Windows PowerShell 5.1 and ASCII only, dot-sourcing
  `test/lib/guest-windows.ps1` (`Invoke-Retry`, `Invoke-Try`, `Get-Download`, `Install-Exe`,
  `Reset-NpmPrefix`, `Install-NpmGlobal`, `Install-VSCodeExtension`, `Exit-Skip`), and it ends
  in an explicit `exit`. A Windows path in `expected.json` is asserted with
  `must_contain_row`, whose values are substrings of one field: `must_contain_text` matches
  the JSON text, where every `\` is doubled.
- `exit 3` is SKIP, for an environment that cannot host the scenario — a missing package
  family or architecture, never a failed download. Be slow to conclude even that (`CLAUDE.md`,
  *Testing*).
- **A new scenario goes in `.github/workflows/scenarios.yml`.** macOS goes in the `scenario`
  job, which runs it on both macOS labels. Linux goes in `scenario-linux` (Ubuntu) and
  `scenario-linux-container` (Debian, Rocky, Fedora, Amazon Linux); one that needs a package
  family exits 3 on the others, as 74 does off apt, and 77 is left out of the Ubuntu job
  because Ubuntu never has rpm. Windows goes in `scenario-windows`. `tools/check_workflows.py`
  fails until it is listed.
- Run it: `test/run-linux.sh <name>` (Docker; `LINUX_IMAGE=quay.io/rockylinux/rockylinux:9`
  for the rpm family) or `test/run.sh <name>` (Tart). Windows has no local harness, so its CI
  job is the run. **A local pass leaves nothing to commit**: its record lands under
  `test/artifacts/`, and only CI's `collect` job adds to `observed.json` (`CONTRIBUTING.md`,
  **Recording the observation**).
- **Run in the container or VM, not on a host.** A host has agents of its own: its
  `~/.claude` was found as `claude-code` when 93, 94 and 95 were first run on one, and any
  entry a scenario does not name fails it.

## 5. Regenerate and run the gates

```console
$ python3 osquery/tools/build.py                  # osquery/dist/, and the rendered match files if PyYAML is present
$ python3 tools/scenarios.py --write      # each extension-ids.txt, for a Chrome extension
$ python3 tools/agent_status.py --write   # docs/agents.md, docs/limits.md, README badge
$ tools/gates.sh
```

- **A framework reaches the endpoint through `osquery/dist/projects.sql`**, which `build.py`
  composes from the catalog, so a fleet finds it on redeploy. A stale composite fails lint.
- **README's entry and identifier counts are prose**: `check_doc_numbers.py` names the line,
  and you edit it by hand.
- **Values only CI can produce show as pending**, not failed: lint runs the coverage gate with
  `--pending-ok`. That is not a pass: once the scenario has run, the coverage job re-checks
  the gate against the run's observations, merged across scenarios and platforms, and a
  value none of them produced fails there. The scenario itself fails only if the value is the
  sole witness or `must_contain_text` names it. `tools/gates.sh`'s strict check stays red on
  them until main records the run.
- **A draft pull request runs no scenario**, so nothing reads a pending value until the pull
  request is marked ready for review. The scope job's summary says so. To read one sooner,
  dispatch `scenarios.yml` on the branch with the scenario's name.
- `osquery/test/test_match_sql.py` needs `osqueryi` and SKIPs without it. CI runs it for real.

## 6. Commit

Subject in the log's style: `catalog: add <entry>`, or `catalog: read <entry> off its <route>`.
The body is what `.claude/skills/release` writes the notes from, so it says:

- where each value was read: scenario, date, version, or the shipped artifact; for a host,
  the vendor page and the probe's answer
- which scenarios ran locally, and on what OS and image
- which identifiers are **pending CI**, and why they could not run here
- what was considered and left out, if the PR declined anything

## Don'ts

- Don't put a catalog identifier in `osquery/queries/`. The endpoint enumerates;
  `check_no_catalog.py` fails the build.
- Don't write a `superseded:` record yourself. Paste the one `--supersede` prints;
  `validate_catalog.py` refuses a record no archived observation backs.
- Don't bring back `retired:`, `untested:` or `unverified:`. They are gone, and
  `validate_catalog.py` refuses all three, along with any other key no tool reads.
- Don't delete a removed entry's fixture rows. Invert the assertion to *must not match*.
- Don't write a count into a comment, a scenario header or `expected.json`'s prose. Nothing keeps
  it current.
- Don't spell out GitHub's skip-ci marker in a commit message, even to describe it. GitHub
  honours it anywhere in the head commit's message and skips the pull request's CI.
