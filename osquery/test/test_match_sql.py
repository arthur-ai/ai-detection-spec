#!/usr/bin/env python3
"""Does the rendered match SQL agree with bin/classify, evidence row for evidence row?

tools/render_match.py renders the catalog into SQL that matches on the endpoint. It is
derived from bin/classify's own index, which makes agreement LIKELY and proves nothing:
a route the renderer skips, a regex osquery's engine reads differently, a predicate that
is case-insensitive where the classifier is not -- each would match a little less or a
little more, silently, which is the failure this repo exists to refuse. So every payload
here is matched both ways and the two answers are compared as a MULTISET of (agent,
kind, id, loc), not as a set of agents: a row counted twice inside one agent, or an
unmatched row that leaked into a finding, both go red.

Needs osqueryi, because the SQL side is the thing under test and there is no other
engine that runs it. Without one this prints SKIP and exits 0 so test/lint.sh can run
on a runner with no osquery; `--require-osqueryi` turns that into a failure for the
jobs that do have it. Extra arguments are payload files to check besides the fixtures.

Two more modes serve the scenario harness (test/lib/assert.sh's assert_match_sql):

    --wrapper <payload.json>     print the SQL bin/discover --names would run over it
    --assert <actual> --platform <p> [--must-find <agent> ...]
             [--agents <json>] [--parity <json>] [--root <dir>]
                                 parity over <actual>, then dist/agents-<platform>.sql's
                                 findings against must_find, and nothing else. The harness
                                 passes both from the scenario, which this file never reads.
                                 Given the two json files it runs no osqueryi at all,
                                 which is how the Tart harness asserts on a host without one.
"""
import collections
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent  # osquery/, the binding
FIXTURES = ROOT.parent / "test" / "fixtures"  # the matcher's, at the repository root
sys.path.insert(0, str(ROOT / "tools"))
import render_match as R  # noqa: E402
os.environ.setdefault("AI_DETECTION_SPEC_TELEMETRY", "0")

failures = []


def check(label, condition, detail=""):
    print(f"  {'ok  ' if condition else 'FAIL'}  {label}{'' if condition else '  ' + detail}")
    if not condition:
        failures.append(label)


def osqueryi_path():
    """$OSQI, then tools/measure.py's candidate list -- one list, not a third copy."""
    import shutil
    import measure
    for c in [os.environ.get("OSQI")] + list(measure.OSQI_CANDIDATES):
        if not c:
            continue
        found = c if os.path.isabs(c) and os.access(c, os.X_OK) else shutil.which(c)
        if found:
            return found
    return None


def run_sql(osqi, sql, privileged=False, timeout=None):
    """osqueryi --json over `sql` on stdin. `privileged` adds `sudo -n` when not root,
    for the standalone artifact, which reads other users' homes; the parity wrapper
    reads a document and never needs it. `timeout` bounds the projects composite, which
    walks a home."""
    cmd = [osqi, "--json"]
    # No sudo on Windows: a CI runner there is already elevated, and os.geteuid() is POSIX.
    if privileged and hasattr(os, "geteuid") and os.geteuid() != 0:
        proc = subprocess.run(["sudo", "-n"] + cmd, input=sql, capture_output=True, text=True,
                              encoding="utf-8", timeout=timeout)
        if proc.returncode == 0:
            return json.loads(proc.stdout or "[]")
        if "password" not in proc.stderr:
            raise RuntimeError(f"osqueryi exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        # A developer's Mac, where sudo wants a password. Say so and read what this
        # account can: the live check then sees one home rather than all of them, so it can
        # miss a must_find agent, and "claims nothing beyond must_find" cannot see an agent
        # in another home. CI runners and the containers never land here.
        print("  (sudo -n refused; running the live artifact unprivileged, so other "
              "users' homes are unread)")
    proc = subprocess.run(cmd, input=sql, capture_output=True, text=True, encoding="utf-8",
                          timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"osqueryi exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return json.loads(proc.stdout or "[]")


def shipped_fragment():
    """dist/identifiers.sql as it ships -- the file under test, never a fresh render."""
    return (ROOT / "dist" / "identifiers.sql").read_text()


def platform_here():
    return R.build.HOST_PLATFORM


# The `ev` CTE bin/discover --names builds over a payload, written once here and asserted
# against the runner's own text below, so the test cannot pass on a wrapper the runner
# does not use.
EV_FROM_DOC = (
    "ev AS (SELECT json_extract(e.value,'$.kind') AS kind,"
    " coalesce(json_extract(e.value,'$.id'),'') AS id,"
    " coalesce(json_extract(e.value,'$.ver'),'') AS ver,"
    " coalesce(json_extract(e.value,'$.loc'),'') AS loc,"
    " json_extract(e.value,'$.extra') AS extra"
    " FROM d, json_each(d.doc) e)")
# `class` last, so a framework rendered as an agent, or the reverse, fails every parity
# check: fixtures, controls, vectors and each scenario's rows (SPEC.md 3.1).
HIT_SELECT = "SELECT agent, kind, id, loc, class FROM hit ORDER BY agent, kind, id, loc;"


def wrapper(doc, fragment_text, select=HIT_SELECT):
    return ("WITH d(doc) AS (VALUES ('" + doc.replace("'", "''") + "')), "
            + EV_FROM_DOC + "\n" + fragment_text + select)


def sql_hits(osqi, rows, fragment_text):
    out = run_sql(osqi, wrapper(json.dumps(rows), fragment_text))
    return collections.Counter((r["agent"], r["kind"], r["id"], r["loc"], r["class"])
                               for r in out)


def classify_hits(classify, rows, catalog, routes):
    findings, *_ = classify.classify(rows, catalog, routes)
    return collections.Counter(
        (aid, str(r.get("kind")), str(r.get("id", "")), str(r.get("loc", "")), meta["class"])
        for aid, hits in findings.items() for meta, r in hits)


def diff(a, b):
    """Rows in exactly one side, as a short string."""
    only_a = sorted((a - b).elements())
    only_b = sorted((b - a).elements())
    return (f"classify-only={only_a[:4]} sql-only={only_b[:4]}"
            if only_a or only_b else "")


def assert_mode(argv):
    """The scenario assertion: parity on the rows a scenario collected, then the
    standalone artifact's findings against the scenario's must_find, and nothing else."""
    import argparse
    ap = argparse.ArgumentParser(prog="test_match_sql.py --assert")
    ap.add_argument("actual")
    # The scenario's platform and its must_find as derived from the catalog, which
    # test/lib/assert.sh asks of the root's scenario reader and passes here.
    ap.add_argument("--platform", required=True)
    ap.add_argument("--must-find", nargs="*", default=[])
    ap.add_argument("--agents", help="dist/agents-<platform>.sql's output, already run")
    ap.add_argument("--parity", help="the --wrapper SQL's output, already run")
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args(argv)
    rows = json.load(open(a.actual))
    plat, must_find = a.platform, set(a.must_find)
    frag = shipped_fragment()
    classify = R.load_classify()
    catalog = classify.load_catalog(R.CATALOG)
    routes = classify.load_routes()
    osqi = None
    if not (a.agents and a.parity):
        osqi = osqueryi_path()
        if osqi is None:
            sys.exit("  FAIL: assert_match_sql needs osqueryi, or --agents and --parity "
                     "from a machine that has one")

    # Parity on the rows the scenario actually collected: the one place real installs
    # meet the rendered SQL.
    want = classify_hits(classify, rows, catalog, routes)
    parity = (json.load(open(a.parity)) if a.parity
              else run_sql(osqi, wrapper(json.dumps(rows), frag)))
    got = collections.Counter((r["agent"], r["kind"], r["id"], r["loc"], r["class"])
                              for r in parity)
    check(f"match SQL agrees with the classifier on {sum(want.values())} evidence rows",
          want == got, diff(want, got))

    # The standalone artifact, live. It has no container branch, so it is expected to
    # find an agent only when THIS PAYLOAD found it through a kind the artifact reads.
    #
    # DECIDED FROM THE EVIDENCE, NOT THE CATALOG. This first asked whether the agent had
    # any non-container identifier, and aider does -- a state dir and a pipx/uv name --
    # so 79-linux-image, which installs aider only as an image, demanded the standalone
    # file find it and failed. Whether an agent is reachable here is a fact about how it
    # was installed on this machine, which only the classifier's evidence records. An
    # agent found only through images is still asserted above, by the parity check over
    # a payload that carries the bounded container branch.
    live = (json.load(open(a.agents)) if a.agents
            else run_sql(osqi, (pathlib.Path(a.root) / "dist" / f"agents-{plat}.sql")
                         .read_text(), privileged=True))
    live_found = {r["agent"] for r in live}
    inline_kinds = {k for q in R.build.queries() if q["inline"]
                    and plat in q["platforms"] for k in q["kinds"]}
    # A row the projects walk produced (extra=project) is out of the standalone file's reach
    # whatever its kind: npm is an inline kind, and the inline branch reads global prefixes.
    walked = {(r.get("kind"), r.get("id"), r.get("loc")) for r in rows
              if r.get("extra") == "project"}
    found_by = collections.defaultdict(set)
    for agent, kind, rid, loc, _ in want:
        found_by[agent].add("the projects walk" if (kind, rid, loc) in walked else kind)
    for agent in sorted(must_find):
        # NOT FOUND AT ALL IS NOT A BLIND SPOT, and the two may not share a line: when npm
        # failed to install cline, this called it "found only through nothing; covered by
        # the parity check", which compares rows and says nothing about an absent agent.
        # test/assert.sh runs assert_classified first on the same payload, and its
        # must_find is what fails.
        if agent not in found_by:
            print(f"  (dist/agents-{plat}.sql not checked for {agent!r}: the classifier "
                  f"found no evidence of it here, which `classified must_find` reports)")
            continue
        if not found_by[agent] & inline_kinds:
            kinds = ", ".join(sorted(found_by[agent]))
            print(f"  (dist/agents-{plat}.sql cannot see {agent!r} here: this payload "
                  f"found it only through {kinds}; covered by the parity check above)")
            continue
        check(f"dist/agents-{plat}.sql finds {agent!r}", agent in live_found,
              f"found {sorted(live_found)}")
    # NOTHING ELSE, as the classifier is held to: an agent must_find does not name is an
    # identifier too broad, whichever matcher claims it.
    check(f"dist/agents-{plat}.sql claims nothing beyond must_find", live_found <= must_find,
          f"also claimed {sorted(live_found - must_find)}")
    return 1 if failures else 0


def main():
    if "--wrapper" in sys.argv:
        path = sys.argv[sys.argv.index("--wrapper") + 1]
        sys.stdout.write(wrapper(pathlib.Path(path).read_text(), shipped_fragment()))
        return 0
    if "--assert" in sys.argv:
        return assert_mode(sys.argv[sys.argv.index("--assert") + 1:])

    require = "--require-osqueryi" in sys.argv
    extra = [pathlib.Path(a) for a in sys.argv[1:] if not a.startswith("--")]
    osqi = osqueryi_path()
    if osqi is None:
        if require:
            sys.exit("FAIL: --require-osqueryi and no osqueryi found (set OSQI)")
        print("SKIP: no osqueryi on this machine; the rendered SQL cannot be run here")
        return 0

    classify = R.load_classify()
    catalog = classify.load_catalog(R.CATALOG)
    routes = classify.load_routes()
    registry = classify.Registry(routes)
    idents = R.identifiers(classify, catalog, registry)
    tool_dirs = [p.pattern for p in classify.TOOL_DIRS]
    frag = R.fragment(idents, tool_dirs)

    # --- the shipped fragment is the one under test, not a fresh render -------------
    shipped = shipped_fragment()
    check("dist/identifiers.sql carries the fragment this test renders", frag in shipped,
          "run osquery/tools/render_match.py")

    # --- the wrapper under test is the wrapper the runner builds ----------------------
    # bin/discover prints its `ev` CTE through printf, with `$` escaped, so the text is
    # compared expression by expression after unescaping rather than as one string.
    runner = (ROOT / "bin" / "discover").read_text().replace("\\$", "$")
    for expr in EV_FROM_DOC[len("ev AS (SELECT "):-1].split(" FROM ")[0].split(", "):
        check(f"bin/discover builds `{expr}`", expr in runner)
    check("bin/discover reads the rows FROM d, json_each(d.doc) e",
          "FROM d, json_each(d.doc) e)" in runner)

    # --- parity on every payload --------------------------------------------------
    payloads = sorted(FIXTURES.glob("*.json")) + extra
    for path in payloads:
        rows = json.loads(path.read_text())
        want = classify_hits(classify, rows, catalog, routes)
        got = sql_hits(osqi, rows, frag)
        check(f"parity on {path.name}: {sum(want.values())} evidence rows across "
              f"{len({a for a, *_ in want})} agents", want == got, diff(want, got))

    # --- controls: what must and must not match, said explicitly ------------------
    # Parity alone would pass if the classifier and the SQL drifted TOGETHER. Each row
    # below names its expected agent (or None), so a shared regression still goes red.
    controls = [
        ("file", "/Users/u/.claude/", "claude-code"),
        ("file", "/Users/u/.claude", "claude-code"),
        ("file", "/Users/u/.claudefoo/", None),                 # home-dir is anchored
        ("file", "/opt/dana/.claude/", None),                    # outside every home root
        ("file", "/root/.claude/", "claude-code"),               # /root is its own root
        ("file", "C:\\Users\\dana\\.claude\\", "claude-code"),   # a Windows root, SPEC.md 6.4.7
        ("file", "d:/Users/dana/.claude", "claude-code"),        # ...either separator, any drive
        ("file", "C:\\Users\\dana\\.claudefoo\\", None),
        ("file", "C:\\users\\dana\\.claude\\", None),            # `Users` is compared as written
        ("file", "/home/dana\\.claude", None),                   # `\` is no separator under /home
        ("file", "C:\\Users\\dana\\.local\\bin\\hermes", "hermes"),
        ("file", "C:\\Users\\dana\\.local\\bin\\hermes-acp", None),
        ("file", "C:\\Users\\dana\\.local\\pipx\\venvs\\aider-chat\\", "aider"),
        ("proc", "C:\\Users\\dana\\.local\\share\\claude\\versions\\2.1.292", "claude-code"),
        ("daemon", "ai.openclaw.gateway", "openclaw"),
        ("daemon", "AI.OPENCLAW.X", None),                       # prefix is case-sensitive
        ("file", "/Users/u/.local/bin/hermes", "hermes"),             # home-prefix: the path
        ("file", "/Users/u/.local/bin/hermes-acp", None),             # ...not a name prefix
        ("file", "/home/u/.local/bin/muse-bin-1.4.10-R6427.1", None),
        ("file", "/home/u/.local/bin/musescore", None),
        ("file", "/home/u/.local/bin/claude-monitor", None),
        ("file", "/home/u/.local/share/uv/tools/openclaw/", None),   # pypi only, no npm half
        ("file", "/root/.local/pipx/venvs/aider-chat/", "aider"),          # tool-dir
        ("file", "/home/u/.local/share/uv/tools/crewai/", "crewai"),   # a framework, apart (SPEC.md 3.1)
        ("image", "docker.io/paulgauthier/aider:v1,paulgauthier/aider:latest", "aider"),
        ("image", "paulgauthier/aider-fork:latest", None),
        ("image", "notpaulgauthier/aider:latest", None),
        ("image", "myreg:5000/paulgauthier/aider:1", None),
        ("image", "paulgauthier/aider:v1:v2", None),          # the tag starts at the LAST `:`
        ("deb", "libxcursor1", None),
        ("deb", "cursor", "cursor"),
        ("npm", "@anthropic-ai/claude-code", "claude-code"),
        ("npm", "mcp", None),
        ("npm", "@langchain/langgraph", "langgraph"),         # a framework's npm half
        ("npm", "@langchain/core", None),                      # a dependency of non-agents
        ("pip", "smolagents", "smolagents"),                   # python_packages reads pypi's values
        ("pip", "aider-chat", "aider"),                        # ...for an agent too
        ("pip", "langchain-core", None),
        ("pip", "openai", None),                               # a model client is not a framework
        ("pysite", "/Users/u/proj/.venv/lib/python3.12/site-packages", None),   # retired kind
        ("proc", "ai.openclaw.mac", "openclaw"),               # running_apps reads bundle_ids
        ("proc", "@openai/codex", "codex-cli"),                # running_npm reads npm
        ("proc", "com.apple.finder", None),
        ("proc", "/home/u/.local/share/claude/versions/2.1.292", "claude-code"),   # process_paths
        ("proc", "/home/u/.local/share/claude-fork/versions/1", None),
        ("jbplugin", "cline", "cline"),
        ("jbplugin", "cline-2.0.6.jar", None),                 # a bare jar is not the directory
        ("jbplugin", "continue-intellij-extension", "continue"),
        ("scan", "containers", None),
        # MCP servers (SPEC.md 3.2), apart from the agents, and what must not be one.
        ("npx", "@playwright/mcp", "playwright"),               # npx's cache
        ("npx", "mcp-remote", None),                           # a bridge, not a server
        ("npx", "@modelcontextprotocol/inspector", None),      # a developer's tool
        ("npm", "@playwright/mcp", None),                      # npx's values are npx's alone
        ("proc", "@playwright/mcp", "playwright"),             # running_npx reads npx
        ("uv", "mcp_server_fetch", "mcp-fetch"),               # a dist-info name, PEP 503's way
        ("uv", "MCP.Server-Fetch", "mcp-fetch"),
        ("uv", "mcp-server-fetch2", None),
        # PEP 503 folds a run of any length, and the SQL once folded 256 at most; a row that
        # repeats the value has the value at its end, which instr() also finds at its start.
        ("uv", "mcp" + "_" * 300 + "server.fetch", "mcp-fetch"),
        ("uv", "mcp-server-fetch-mcp-server-fetch", None),
        ("pip", "mcp-server-fetch", None),                     # uv's values are uv's alone
    ]
    rows = [{"kind": k, "id": i, "ver": "", "loc": i if k == "file" else "",
             "extra": "absent" if k == "scan" else "", "perms": ""}
            for k, i, _ in controls]
    got = sql_hits(osqi, rows, frag)
    want = classify_hits(classify, rows, catalog, routes)
    check("parity on the control rows", want == got, diff(want, got))
    by_id = collections.defaultdict(set)
    for agent, kind, ident, *_ in got:
        by_id[(kind, ident)].add(agent)
    for kind, ident, agent in controls:
        found = by_id.get((kind, ident), set())
        if agent is None:
            check(f"{kind} {ident!r} is NOT matched", not found, f"matched {sorted(found)}")
        else:
            check(f"{kind} {ident!r} is {agent}", found == {agent}, f"got {sorted(found)}")

    # --- MCP server rows: compared through `extra` (SPEC.md 6.4.10), never by id -------------
    # Each `id` is distinct so a hit names its row; s7 to s9 must claim nothing: an agent's
    # package a client launches, a server named for a package, and `extra` that is not
    # JSON, which json_extract() would abort the statement on if the CASE did not guard.
    def mcp_server_row(ident, extra):
        return {"kind": "mcp", "id": ident, "ver": "", "loc": "/Users/u/.claude.json",
                "extra": extra if isinstance(extra, str) else json.dumps(extra), "perms": ""}
    mcp_server_controls = [
        (mcp_server_row("s0", {"manager": "npx", "package": "@playwright/mcp"}), "playwright"),
        (mcp_server_row("s1", {"manager": "uvx", "package": "MCP_Server.fetch"}), "mcp-fetch"),
        (mcp_server_row("s2", {"manager": "docker",
                               "package": "ghcr.io/github/github-mcp-server-fork"}), None),
        (mcp_server_row("s3", {"manager": "docker",
                               "package": "ghcr.io/github/github-mcp-server:v1"}), "github-mcp"),
        (mcp_server_row("s4", {"manager": "mcp-remote",
                               "endpoint": "https://MCP.Vanta.com:443"}), "vanta"),
        (mcp_server_row("s5", {"manager": "mcp-remote",
                               "endpoint": "https://mcp.vanta.com.example.net"}), None),
        (mcp_server_row("s6", {"manager": "uvx", "package": "@playwright/mcp"}), None),
        (mcp_server_row("s7", {"manager": "npx", "package": "@openai/codex"}), None),
        (mcp_server_row("@playwright/mcp", {}), None),
        (mcp_server_row("s9", "npx @playwright/mcp"), None),
        # A ROW WITH AN ENDPOINT IS ITS HOST'S, its package unread, so one row never names
        # two servers: Context7's package beside Vanta's host is Vanta, and an empty
        # endpoint leaves the package to be read.
        (mcp_server_row("s10", {"manager": "npx", "package": "@upstash/context7-mcp",
                                "endpoint": "https://mcp.vanta.com/mcp"}), "vanta"),
        (mcp_server_row("s11", {"manager": "npx", "package": "@upstash/context7-mcp",
                                "endpoint": ""}), "context7"),
        # PEP 503 on a configured package, past the run the SQL's fold once stopped at, and
        # the manager compared as written, never lowercased.
        (mcp_server_row("s12", {"manager": "uvx",
                                "package": "MCP" + "-_." * 100 + "Server_Fetch"}), "mcp-fetch"),
        (mcp_server_row("s13", {"manager": "UVX", "package": "mcp-server-fetch"}), None),
        # An image is the whole package too: repeated, its last copy is the leftmost match,
        # and instr() would find that text at the start.
        (mcp_server_row("s14", {"manager": "docker", "package": "ghcr.io/github/github-mcp-server"
                                " docker ghcr.io/github/github-mcp-server"}), None),
        (mcp_server_row("s15", {"manager": "docker",
                                "package": " ghcr.io/github/github-mcp-server:v1 "}), "github-mcp"),
        (mcp_server_row("s16", {"manager": "docker",
                                "package": "ghcr.io/github/github-mcp-server:v1:v2"}), None),
    ]
    srows = [r for r, _ in mcp_server_controls]
    got = sql_hits(osqi, srows, frag)
    want = classify_hits(classify, srows, catalog, routes)
    check("parity on the MCP server rows", want == got, diff(want, got))
    claimed = {(i, a, c) for a, _, i, _, c in got}
    for row, mcp_server in mcp_server_controls:
        mine = {(a, c) for i, a, c in claimed if i == row["id"]}
        check(f"MCP server row {row['id']} ({row['extra'][:48]}) is "
              f"{mcp_server or 'NOT matched'}",
              mine == ({(mcp_server, "mcp_server")} if mcp_server else set()),
              f"got {sorted(mine)}")

    # --- the spec's conformance vectors, through the SQL ---------------------------
    # The same vectors the repository's conformance test holds bin/classify to (SPEC.md 9),
    # each with its own catalog. The SQL answers which agent a row belongs to, which is what
    # a vector's `matches` states; unmatched, dropped and the scan groups are the
    # classifier's to report, and are held there.
    sys.path.insert(0, str(ROOT.parent / "test"))
    import conformance
    for v in conformance.load():
        if v["expect"].get("error"):
            # A refusal names what the vector refuses. Any other exception is a crash.
            try:
                vcat, vroutes = conformance.authoring_form(classify, v["catalog"])
                R.identifiers(classify, vcat, classify.Registry(vroutes))
                check(f"vector {v['id']}: the renderer refuses it", False, "it rendered")
            except (ValueError, SystemExit) as exc:
                check(f"vector {v['id']}: the renderer refuses it",
                      v["expect"]["error"] in str(exc), str(exc))
            continue
        vcat, vroutes = conformance.authoring_form(classify, v["catalog"])
        vreg = classify.Registry(vroutes)
        vhits = sql_hits(osqi, v["rows"], R.fragment(R.identifiers(classify, vcat, vreg),
                                                     [p.pattern for p in classify.TOOL_DIRS]))
        got = []
        for r in v["rows"]:
            key = (str(r.get("kind")), str(r.get("id", "")), str(r.get("loc", "")))
            agents = sorted({a for a, *rest in vhits if tuple(rest[:3]) == key})
            got.append(agents[0] if len(agents) == 1 else (agents or None))
        check(f"vector {v['id']} ({v['section']}): the SQL gives each row its expected agent",
              got == v["expect"]["matches"], f"got {got}")

    # --- the image regex, rule for rule, in osquery's regex engine ------------------
    table = [
        ("paulgauthier/aider", "paulgauthier/aider:latest", True),
        ("paulgauthier/aider", "docker.io/paulgauthier/aider:v1", True),
        ("paulgauthier/aider", "index.docker.io/paulgauthier/aider:v1", True),
        ("paulgauthier/aider", "paulgauthier/aider", True),
        ("paulgauthier/aider", "x/y:1,paulgauthier/aider:2", True),
        ("paulgauthier/aider", "paulgauthier/aider-fork:latest", False),
        ("paulgauthier/aider", "notpaulgauthier/aider:latest", False),
        ("paulgauthier/aider", "myreg:5000/paulgauthier/aider:1", False),
        ("paulgauthier/aider", "paulgauthier/aider/sub:1", False),
        ("paulgauthier/aider", "docker.io/library/paulgauthier/aider:1", False),
        ("ghcr.io/block/goose", "ghcr.io/block/goose:latest", True),
        ("alpine", "alpine:3", True),
        ("alpine", "library/alpine:3", True),
        ("alpine", "docker.io/library/alpine:3", True),
        ("alpine", "public.ecr.aws/docker/library/python:3.12", False),
        ("python", "public.ecr.aws/docker/library/python:3.12", False),
    ]
    vals = ",".join(f"('{tag}','{R.image_regex(repo).replace(chr(39), chr(39) * 2)}',{int(exp)})"
                    for repo, tag, exp in table)
    out = run_sql(osqi, f"WITH t(tag, pat, want) AS (VALUES {vals}) SELECT tag, want, "
                        f"(regex_match(tag, pat, 0) IS NOT NULL) AS got FROM t;")
    for r in out:
        check(f"image regex: {r['tag']} -> {bool(int(r['want']))}", r["want"] == r["got"])
    for repo, tag, exp in table:
        # And the classifier's own normalisation agrees with the table, so the table is
        # not merely describing the regex to itself.
        check(f"image_repo agrees: {tag}",
              (classify.image_repo(tag) == repo) == exp or
              # image_repo('library/alpine:3') is 'alpine'; the regex says the same.
              (repo in classify.image_repos(tag)) == exp)

    # --- Fleet policies: pass exactly when the classifier finds no evidence of the kinds
    # the policy reads ---------------------------------------------------------------
    import yaml
    docs = [d for d in yaml.safe_load_all((ROOT / "dist" / "fleet-policies.yml").read_text())
            if d]
    check("fleet-policies.yml holds at least one policy", bool(docs))
    ident_re = re.compile(r"\('((?:[^']|'')*)','(?:[^']|'')*','(?:[^']|'')*','((?:[^']|'')*)',")
    fixture_rows = {p.name: json.loads(p.read_text()) for p in sorted(FIXTURES.glob("*.json"))}
    fixture_rows["controls"] = rows
    policies = []
    for d in docs:
        q = d["spec"]["query"].strip()
        head, sep, rest = q.partition(", identifiers(")
        check(f"policy {d['spec']['name']!r} is WITH ev AS (...) then the fragment",
              head.startswith("WITH ev AS (") and sep and rest.endswith(
                  "SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM hit);"))
        pairs = ident_re.findall(rest)
        agents = {a for a, _ in pairs}
        kinds = {k for _, k in pairs}
        check(f"policy {d['spec']['name']!r} names one agent", len(agents) == 1, str(agents))
        policies.append((d["spec"]["name"], agents.pop() if agents else None, kinds, rest))
    check("policy names are unique, so a verdict below names one policy",
          len({p[0] for p in policies}) == len(policies))
    # A POLICY READS EXACTLY THE KINDS ITS AGENT'S ROUTES COLLECT ON ITS PLATFORM, of those
    # an inline query emits there, derived here from catalog/routes.yaml and the queries
    # rather than from render_match's identifiers(); targets() there says why. Both ways:
    # the verdicts below take their kinds from the policy, so they cannot see a missing one.
    collects = collections.defaultdict(set)
    for a in classify.entries(catalog):
        for route, spec in registry.routes.items():
            if route not in registry.retired and a.get(registry.values_from.get(route, route)):
                for p in registry.platforms_of(route):
                    collects[(a["id"], p)].add(spec["kind"])
    # The composed artifact's kinds, and apart from them the projects walk's: an entry no
    # inline branch reaches on a platform is reached through the walk there, and only then.
    # A framework's policy reads both, because a framework is found in a project.
    agent_framework_ids = {f["id"] for f in catalog.get("agent_frameworks") or []}
    inline, walk = collections.defaultdict(set), collections.defaultdict(set)
    for q in R.build.queries():
        for p in q["platforms"]:
            if q["inline"]:
                inline[p] |= set(q["kinds"])
            elif q["scheduled"]:
                walk[p] |= set(q["kinds"])
    for d, (pname, agent, kinds, _) in zip(docs, policies):
        plat = d["spec"]["platform"]
        have = collects[(agent, plat)]
        want = (have & (inline[plat] | walk[plat]) if agent in agent_framework_ids
                else have & inline[plat] or have & (walk[plat] - inline[plat]))
        check(f"policy {pname!r} reads exactly the kinds its routes collect on {plat}",
              kinds == want, f"reads {sorted(kinds)}, routes collect {sorted(want)}")
    # ONE STATEMENT PER PAYLOAD, every policy a labelled arm of it. This ran one osqueryi
    # per (policy, payload): 69 policies over four payloads was 276 process spawns and 70s
    # of the CI step at 13% CPU. Each policy's `identifiers` and `hit` now run as a scalar
    # subquery over the shared `ev`, which SQLite resolves from the enclosing WITH, and the subquery
    # is NULL exactly when the policy's `SELECT 1 WHERE NOT EXISTS` returns no row. The
    # top-level shape is still held by the string check above, and both forms substitute
    # the payload's `ev` for the shipped one, as this test always has. A hard SQL error in
    # one arm fails the whole payload with osqueryi's message rather than a policy name;
    # render_match.py compiles every regex before writing it, so that is a build error
    # here, not a diagnosis this test is expected to make.
    for name, prow in fixture_rows.items():
        found = {aid: {str(r.get("kind")) for _, r in hits}
                 for aid, hits in classify.classify(prow, catalog, routes)[0].items()}
        arms = " UNION ALL ".join(
            f"SELECT '{pname.replace(chr(39), chr(39) * 2)}' AS policy, "
            f"((WITH identifiers({rest.rstrip().rstrip(';')}) IS NOT NULL) AS pass"
            for pname, _, _, rest in policies)
        sql = ("WITH d(doc) AS (VALUES ('" + json.dumps(prow).replace("'", "''")
               + "')), " + EV_FROM_DOC + " " + arms + ";")
        got = {r["policy"]: str(r["pass"]) == "1" for r in run_sql(osqi, sql)}
        for pname, agent, kinds, _ in policies:
            want_pass = not (found.get(agent, set()) & kinds)
            check(f"policy {pname!r} over {name}: {'passes' if want_pass else 'fails'}",
                  got.get(pname) == want_pass, f"got {got.get(pname)!r}")

    # --- the standalone artifact for this platform runs ---------------------------
    plat = platform_here()
    if plat:
        try:
            out = run_sql(osqi, (ROOT / "dist" / f"agents-{plat}.sql").read_text())
            check(f"dist/agents-{plat}.sql runs here ({len(out)} agents found, "
                  f"unprivileged)", True)
        except RuntimeError as exc:
            check(f"dist/agents-{plat}.sql runs here", False, str(exc))

    # --- the projects composite ships only what an identifier matched ----------------
    # THE CHECK THAT PROVES THE HIT FILTER IS LOAD-BEARING. Unprivileged, so it walks this
    # account's home: every row it returns is either an environment row, whose kind a retired
    # route registers, or a package row bin/classify matches from the row alone. Anything
    # else is a row that left the machine unmatched -- the payload the composite exists to
    # withhold. Bounded, because it is a home walk.
    projects = ROOT / "dist" / "projects.sql"
    if plat and projects.exists() and R.build.runs_on("posix", plat):
        try:
            rows = run_sql(osqi, projects.read_text(), timeout=300)
            env_kinds = {registry.routes[r]["kind"] for r in registry.retired}
            matched = {(str(r.get("kind")), str(r.get("id")), str(r.get("loc")))
                       for hits in classify.classify(rows, catalog, routes)[0].values()
                       for _, r in hits}
            # The walk's own marker is no stray: unprivileged, a directory another account
            # owns is refused, and the walk says so (osquery/test/test_projects_sql.py).
            marker = [r for r in rows if r.get("kind") == "scan" and r.get("id") == "projects"]
            stray = [r for r in rows if r.get("kind") not in env_kinds and r not in marker
                     and (str(r.get("kind")), str(r.get("id")), str(r.get("loc"))) not in matched]
            if marker:
                print(f"  (the walk could not list: {marker[0].get('loc')})")
            check(f"dist/projects.sql runs here and ships only matched package rows "
                  f"({len(rows)} rows, {sum(r.get('kind') in env_kinds for r in rows)} "
                  f"environments)", not stray, str(stray[:3]))
            check("every projects row is the six-column contract",
                  all(set(r) == set(R.build.COLUMNS) for r in rows),
                  str([sorted(r) for r in rows[:1]]))
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            check("dist/projects.sql runs here", False, str(exc)[:300])

    # --- entries the standalone files can never find are named in their headers -----
    every = R.build.queries()
    qs = [q for q in every if q["inline"]]
    inline_kinds = {k for q in qs for k in q["kinds"]}
    # A kind only a scheduled query emits is as unreachable here as an image kind.
    sched_only = {k for q in every if q["scheduled"] for k in q["kinds"]} - inline_kinds
    image_only = R.image_only_agents(idents, inline_kinds)
    # An MCP server row comes from the opt-in extension's query alone, which nothing here composes,
    # so a server known only by one is unreachable too, and named apart from the images.
    config_only = R.config_only_mcp_servers(idents)
    by_kinds = sorted({a for a, *_ in idents}
                      - {a for a, _, _, k, *_ in idents
                         if k not in {"image", "container", "ilabel", "mcp"} | sched_only})
    check(f"unreachable entries are exactly those with no inline kind: {image_only}, and the "
          f"configuration-only MCP servers {config_only}",
          sorted(image_only + config_only) == by_kinds and not set(image_only) & set(config_only),
          str(by_kinds))
    for p in [o for o in R.OUTPUTS if o != "identifiers.sql"]:
        text = (ROOT / "dist" / p).read_text()
        check(f"{p} names every image-only agent",
              all(a in text for a in image_only))
    for plat in ("darwin", "linux", "windows"):
        text = (ROOT / "dist" / f"agents-{plat}.sql").read_text()
        check(f"agents-{plat}.sql names every configuration-only MCP server",
              bool(config_only) and all(a in text for a in config_only))

    # --- the comparison itself bites: drop one agent and it must say so --------------
    without = [row for row in idents if row[0] != "openclaw"]
    broken = R.fragment(without, tool_dirs)
    known = json.loads((FIXTURES / "known-agents.json").read_text())
    check("dropping openclaw from the fragment is detected",
          classify_hits(classify, known, catalog, routes) != sql_hits(osqi, known, broken))

    # --- the names half: the agents or `none`, then the frameworks ----------------------
    # A Smart Group reads "begins with none" as "no agent", so a framework alone must not
    # take `none`'s place. It did while both classes shared one list. bin/discover is bash,
    # and discover.ps1 has no --names, so on Windows there is nothing here to run.
    if os.name == "nt":
        print("  SKIP  --names checks: bin/discover is bash, and the Windows writer has no --names")
        return report()
    now = str(int(time.time()))
    scan = {"kind": "scan", "id": "apps", "ver": now, "loc": "", "extra": "ok", "perms": ""}
    tool = "/Users/x/.local/share/uv/tools/crewai/"
    fw = {"kind": "file", "id": tool, "ver": "", "loc": tool, "extra": "", "perms": ""}
    ag = {"kind": "npm", "id": "@anthropic-ai/claude-code", "ver": "2.1.0",
          "loc": "/usr/local/lib/node_modules/@anthropic-ai/claude-code", "extra": "", "perms": ""}
    # A server takes `none`'s place no more than a framework does (SPEC.md 3.2).
    sv = {"kind": "npx", "id": "@playwright/mcp", "ver": "", "loc": "/Users/x/.npm/_npx",
          "extra": "", "perms": ""}
    with tempfile.TemporaryDirectory() as tmp:
        for label, rows, want in (("an agent framework alone", [scan, fw],
                                   "none, agent_framework:CrewAI"),
                                  ("an agent and an agent framework", [scan, fw, ag],
                                   "Claude Code 2.1.0, agent_framework:CrewAI"),
                                  ("an MCP server alone", [scan, sv],
                                   "none, mcp_server:Playwright MCP"),
                                  ("an agent, an agent framework and an MCP server",
                                   [scan, sv, fw, ag],
                                   "Claude Code 2.1.0, agent_framework:CrewAI, "
                                   "mcp_server:Playwright MCP"),
                                  ("nothing", [scan], "none")):
            cache = pathlib.Path(tmp) / "cache.json"
            cache.write_text(json.dumps(rows))
            proc = subprocess.run([str(ROOT / "bin" / "discover"), "--names", "--cache",
                                   str(cache)], capture_output=True, text=True,
                                  env={**os.environ, "OSQI": osqi})
            got = proc.stdout.split(";")[0].strip()
            check(f"--names over {label} reads {want!r}", got == want,
                  f"got {got!r}, exit {proc.returncode}: {proc.stderr.strip()[-200:]}")
    return report()


def report():
    print()
    if failures:
        print(f"{len(failures)} FAILED")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("all match-SQL checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
