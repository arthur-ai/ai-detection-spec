#!/usr/bin/env python3
"""Regression tests for bin/classify.

Assertions are on which agents are found and which rows are deliberately NOT claimed.
The second half matters as much: an identifier that over-matches produces confident
wrong findings across a fleet, and nothing errors.
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "test" / "fixtures"
# Every classify below runs as a subprocess and inherits this. A test run is not a use;
# test/test_telemetry.py is the file that exercises the sending path deliberately.
os.environ.setdefault("AI_DETECTION_SPEC_TELEMETRY", "0")
failures = []


def run(fixture):
    out = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "classify"), str(FIXTURES / fixture), "--json",
         "--show-unmatched"],
        capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def unmatched_ids(result):
    """Ids the classifier looked at and declined. Distinct from ids it never saw."""
    return {row["id"] for row in result["unmatched"]}


def check(label, condition, detail=""):
    print(f"  {'ok  ' if condition else 'FAIL'}  {label}{'' if condition else '  ' + detail}")
    if not condition:
        failures.append(label)


# --- a machine with real agents on it -------------------------------------------
r = run("known-agents.json")
found = {f["id"]: f for f in r["findings"]}

check("finds OpenClaw", "openclaw" in found)
check("finds it across all three of its routes",
      len(found.get("openclaw", {}).get("evidence", [])) == 3,
      f"got {len(found.get('openclaw', {}).get('evidence', []))}")

# THE ONLY EVIDENCE THAT CAN EXIST FOR THIS ONE. com.openai.chat is what ChatGPT Desktop
# carried before the Codex rename, and no fresh install produces it any more -- every
# variation of the current cask serves one 26.x build. A real install found it exactly
# once, on the macos-14 runner of 33511815638, whose Homebrew was stale enough to still
# resolve 1.2026.160; that is not repeatable and will stop happening when the image
# updates. So the fixture row is the standing proof, and it is here to stop a tidy-up
# dropping the alias that machines in the field still depend on.
check("the retired com.openai.chat alias still resolves to ChatGPT Desktop",
      any(e["id"] == "com.openai.chat"
          for e in found.get("chatgpt-desktop", {}).get("evidence", [])))
check("com.openai.chat is NOT claimed by Codex CLI",
      not any(e["id"] == "com.openai.chat"
              for e in found.get("codex-cli", {}).get("evidence", [])),
      "one vendor prefix, two products -- the confusion this catalog documents")
check("an Ollama install is NOT an agent finding",
      "ollama" not in found,
      "a model runner serves language models; an agent is what drives one. Its rows stay "
      "in the fixture so this asserts DECLINED rather than absent")
check("an MCP SDK install is NOT an agent finding",
      not any(f["id"] == "mcp-sdk" for f in r["findings"])
      and "@modelcontextprotocol/sdk" in unmatched_ids(r),
      "the SDK is a library an agent is built with. Detecting it says a developer "
      "imported a protocol, not that anything is acting on a user's behalf")

# --- an agent framework is reported apart, never as an agent (SPEC.md 3.1) ----------
# The fixture holds crewai in the same uv tool-dir shape as aider: one is an agent and one
# is a library an agent is built with, and the output must keep them apart.
_fw = {f["id"]: f for f in r["agent_frameworks"]}
check("an agent framework in a uv tool dir is NOT an agent finding", "crewai" not in found,
      "a framework says an agent may be built here, never that one is")
check("...and IS an agent framework finding, matched on the same tool-dir route",
      _fw.get("crewai", {}).get("matches") == [{"route": "pypi", "value": "crewai"}],
      str(_fw.get("crewai")))
check("an agent framework finding carries no classification",
      "crewai" in _fw and "classification" not in _fw["crewai"],
      "the classifications are the agents' vocabulary (SPEC.md 4.5)")
check("the agent_frameworks list is always present, so an empty one says none matched",
      run("no-agents.json").get("agent_frameworks") == [])

# --- PyPI agents installed through pipx or uv -----------------------------------
# The endpoint cannot query python_packages (15.6s, no WHERE push-down), so it globs
# the tool directories instead and those rows arrive as kind 'file'. aider installs as
# 'aider-chat' under uv while its state_dir is ~/.aider, so evidence and identifier once
# never met -- while 25-python-agents' row counts stayed correct the whole time.
check("a uv tool directory resolves by package name (aider-chat -> aider)",
      "aider" in found,
      "the tool dir names the package, which is the only identifier in the path")
check("a LiteLLM install is NOT an agent finding",
      not any(f["id"] == "litellm" for f in r["findings"]),
      "an LLM gateway an agent calls THROUGH. Detecting it says traffic may be proxied")
check("a non-AI tool in the same directory is NOT claimed",
      not any("ruff" in json.dumps(f) for f in r["findings"]),
      "ruff installs through uv like anything else; matching the location must not "
      "mean matching everything in it")
check("carries the display name", found.get("openclaw", {}).get("name") == "OpenClaw")
check("carries the classification",
      found.get("openclaw", {}).get("classification") == "Personal agent")

# The one that matters most. `mcp` is a real npm identifier; `libxdmcp` is an X11
# library. A substring match would claim it, which is exactly the false positive
# that a real probe hit during design.
unmatched = {row["id"] for row in r["unmatched"]}
check("libxdmcp is NOT claimed by the 'mcp' identifier", "libxdmcp" in unmatched)
# npm's `aider` is a static-site component by an unrelated maintainer, not the AI pair
# programmer -- which ships on PyPI as aider-chat and has no npm distribution. It was
# catalogued anyway, with a comment explaining the discrepancy rather than questioning it.
check("npm's `aider` is NOT claimed as the coding agent",
      "aider" in unmatched,
      "the row must arrive and be declined; absent is also what a dropped kind looks like")
check("ordinary software is left alone", {"cmake", "com.apple.Safari"} <= unmatched)

# --- one agent, three registries, and none of them agrees on the name -------------
# Hermes Agent is `hermes` on PATH, `hermes-agent` in Homebrew and `hermes-agent` on PyPI.
# Four rows, four routes, one finding: the formula token, the uv tool directory named for
# the package, the command uv writes beside it, and HERMES_HOME.
hermes_ev = found.get("hermes", {}).get("evidence", [])
check("finds Hermes Agent", "hermes" in found)
check("finds it across all four of its routes", len(hermes_ev) == 4,
      f"got {len(hermes_ev)}: {[e['id'] for e in hermes_ev]}")
check("the Homebrew row is the formula token, not the command it installs",
      any(e["kind"] == "brew" and e["id"] == "hermes-agent" for e in hermes_ev),
      "the formula writes hermes, hermes-agent and hermes-acp; homebrew_packages renders "
      "the formula name, and only an install settles which")

# THE npm-`mcp` SHAPE, AND THE REASON KIND_ROUTES MAPS npm TO npm ALONE. `hermes-agent` is a
# real name on npm and a real name on PyPI, and they are not published by the same people:
# npm's is an "Unofficial npm bridge" from a third-party maintainer, catalogued nowhere here,
# while the PyPI package's own wheel metadata reads Author: Nous Research. If the pypi route
# were reachable from a kind='npm' row -- as it was when npm's `mcp` was reported as the MCP
# SDK -- this row would be claimed on the strength of an identifier written for another
# registry. It must arrive and be DECLINED, which is a different fact from never appearing.
check("npm's `hermes-agent` is NOT claimed by the PyPI identifier of the same name",
      "hermes-agent" in unmatched
      and not any(e["kind"] == "npm" and e["id"] == "hermes-agent" for e in hermes_ev),
      "same token, two registries, two publishers -- exactly the npm `mcp` failure")
# React Native's JavaScript engine, on every machine that has ever built an RN app. Exact
# matching is the only thing standing between it and a confident wrong finding, and this is
# the row that proves the matching is exact -- the `libxdmcp` of this entry.
check("npm's `hermes-engine` is NOT claimed as the agent", "hermes-engine" in unmatched,
      "a JavaScript engine for React Native, and a prefix match claims it")

# --- agent tooling is not an agent ------------------------------------------------
# `mcp` was catalogued and is not any more, and the fixture rows STAY. Deleting them would
# have removed the evidence along with the identifier, leaving nothing to distinguish "we
# correctly decided this is not an agent" from "the npm route silently stopped working".
#
# Two things were also learned while checking it, and both are recorded here because they
# outlived the entry. npm's `mcp` is Mintlify's package -- no repository, unrelated to the
# protocol SDK -- while PyPI's `mcp` is the official one from "Model Context Protocol a
# Series of LF Projects". Same token, different software, different registries. And
# kind='npm' was mapped to the pypi route as well, so a PyPI identifier claimed npm rows
# regardless of what the npm route said; a kind='npm' row comes from npm_packages and is a
# node package by construction, so that mapping had nothing to legitimately match.
u = unmatched_ids(r)
check("npm `mcp` is not claimed", "mcp" in u)
check("a uv tool directory named mcp is not claimed",
      not any("uv/tools/mcp" in json.dumps(f) for f in r["findings"]))

# --- browser extensions ----------------------------------------------------------
# kind='ext' was emitted by browser.sql from the beginning and consumed by nothing, so
# every extension row was DROPPED -- not unmatched, dropped, invisible even under
# --show-unmatched. No test caught it because every assertion here was about agents that
# were found, and Claude WAS found, through its native messaging bridge. The last two
# checks are the guard: they assert on rows the classifier must decline to claim, which is
# the only shape of assertion that can tell "correctly rejected" from "never looked at".
check("the Claude Chrome extension is found by its id", "claude-in-chrome" in found,
      "read off a real install; the VM cannot force-install from the Web Store")
ext_ev = found.get("claude-in-chrome", {}).get("evidence", [])
check("every profile and version carrying it is separate evidence, not a deduped row",
      len(ext_ev) == 2,
      f"got {len(ext_ev)}; one machine legitimately reports the id once per profile")

check("an ordinary extension is NOT claimed (uBlock Origin)",
      "cjpalhdlnbpafiamejdnhcphjbkeiagm" in unmatched,
      "if this is missing, ext rows are being dropped rather than declined")
check("an id one character off the real one is NOT claimed",
      "fcoeoabgfenejglbffodgkkbkcdhcgfa" in unmatched,
      "exact match on the full 32 characters, never a prefix or a substring")

# --- JetBrains plugins -----------------------------------------------------------
# A new kind is dropped, not unmatched, until catalog/routes.yaml registers it, and lint
# does not catch that direction. The declined row is the guard, as for `ext` above.
check("Cline is found through its JetBrains plugin directory",
      any(e["kind"] == "jbplugin" and e["id"] == "cline"
          for e in found.get("cline", {}).get("evidence", [])))
check("an ordinary JetBrains plugin is NOT claimed (AWS Toolkit)",
      "aws-toolkit-jetbrains-standalone" in unmatched,
      "if this is missing, jbplugin rows are being dropped rather than declined")

# --- a machine with none -------------------------------------------------------
r = run("no-agents.json")
check("an ordinary developer machine yields zero findings", r["findings"] == [],
      f"got {[f['id'] for f in r['findings']]}")

check("port 8080 held by java is not claimed as llama.cpp",
      not any(f["id"] == "llama-cpp" for f in r["findings"]),
      "a port alone is not an identifier")

# --- container images -----------------------------------------------------------
# Rows captured from a real daemon (Docker 28.4.0, 27 images, five registries), plus the
# three forms a fixture has to invent: a fully-qualified docker.io/ pull, a fork, and a
# lookalike. An image name is the one identifier here chosen by whoever ran `docker tag`
# rather than by a vendor, so over-matching is easier and matters more.
r = run("container-images.json")
found = {f["id"] for f in r["findings"]}
unmatched = {row["id"] for row in r["unmatched"]}

check("a LiteLLM image is NOT claimed as an agent",
      "litellm" not in found and "ghcr.io/berriai/litellm:main-latest" in unmatched,
      f"got {sorted(found)}; a gateway image is not an agent, and it must be visibly "
      f"declined rather than dropped")
check("the registry host is still parsed, and the image is declined",
      "llama-cpp" not in found and "ghcr.io/ggml-org/llama.cpp:server" in unmatched,
      "a model runner is out of scope, and its image must be visibly unclaimed")
# The images route now rests entirely on aider, so the normalisation rules need a live
# subject. This row was captured from a real docker_images row after side-loading the
# image, the same method the catalog header records.
check("a two-segment Docker Hub image resolves (paulgauthier/aider -> aider)",
      "aider" in found, f"got {sorted(found)}")

# A multi-tag row is ONE row with the tags comma-joined -- measured, not assumed. THE ROW
# MUST CARRY AN AGENT ON ONE OF ITS TAGS, or the assertion is vacuous: an earlier version
# used alpine+localbuild, where neither tag is an agent, so a matcher that never split the
# field passed it just as happily. Verified by mutation.
# THE AGENT IS THE SECOND TAG, deliberately. A matcher that compared the comma-joined
# field whole would miss it, and every real multi-tag row in this fixture now carries no
# catalogued agent -- so they pass whether the field is split or not, and only this row
# can fail. Synthetic, like the fork and the lookalike beside it.
check("a multi-tag row is split, and an agent on ANY tag is found",
      "aider" in found
      and "localbuild-probe:latest,paulgauthier/aider:pinned" not in unmatched,
      "unsplit, this row matches nothing")
check("a multi-tag row of non-agents stays whole and unmatched",
      "ghcr.io/ggml-org/llama.cpp:probe,ghcr.io/ggml-org/llama.cpp:server" in unmatched,
      "declined, and reported by the id the row actually carried")
check("a multi-tag row of non-agents stays unmatched",
      "alpine:3.20,localbuild-probe:latest" in unmatched)

check("a fork is NOT claimed (myorg/ollama-fork)", "myorg/ollama-fork:latest" in unmatched,
      "exact on the normalised repository, never a substring")
check("a lookalike is NOT claimed (not-ollama)", "not-ollama:latest" in unmatched)
check("the LM Studio image is out of scope too", "lm-studio" not in found)
check("ordinary infrastructure images are left alone",
      {"authzed/spicedb:latest",
       "public.ecr.aws/docker/library/python:3.12.8-slim-bookworm"} <= unmatched,
      "the ECR path contains 'library/', which must NOT be stripped the way Docker Hub's is")
# A local model runs on the HOST or in a CONTAINER and both are install paths. This row
# was captured from a real docker_images row after side-loading the vendor's own image
# (lmstudio namespace, "Headless LM Studio Docker Image"); there is no lmstudio/lmstudio.
check("exactly one agent, no more", found == {"aider"},
      f"got {sorted(found)}; every model runner and gateway in this fixture must be declined")

# --- scan rows: provenance, gaps, and staleness -----------------------------------
# All pure bin/classify behaviour, so it lives in the fast suite. osquery/test/docker_states.sh
# proves the daemon states that PRODUCE these rows; this proves what is done with them.
import subprocess as _sp, tempfile as _tf, time as _time


def classify_rows(rows, *extra):
    with _tf.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(rows, fh)
    out = _sp.run([sys.executable, str(ROOT / "bin" / "classify"), fh.name, *extra],
                  capture_output=True, text=True, check=True).stdout
    return out


def scan_row(extra, age=0):
    return {"kind": "scan", "id": "containers", "ver": str(int(_time.time()) - age),
            "loc": "/var/run/docker.sock", "extra": extra, "perms": ""}


r = json.loads(classify_rows([scan_row("ok")], "--json"))
check("a dated success is provenance, not a gap",
      "gaps" not in r and r.get("scans", [{}])[0].get("id") == "containers",
      f"got {r}")
check("...and is not reported stale when fresh", not r["scans"][0]["stale"])

r = json.loads(classify_rows([scan_row("ok", age=4 * 86400)], "--json"))
check("a four-day-old scan is flagged stale", r["scans"][0]["stale"],
      "a writer that stopped must not read as a current scan")
check("...and says so in the text output",
      "STALE:" in classify_rows([scan_row("ok", age=4 * 86400)]))

# Every non-ok outcome must reach the reader as a gap, with its own wording: an operator
# fixes a wedged daemon differently from a machine that has no Docker, and differently
# again from a writer that was never installed.
#
# `error` IS IN THIS LIST NOW, and it is the one that was missing. osquery/bin/discover emits it
# for every non-container branch that ran and failed, and the renderer had no case for
# it, so it fell through to a generic sentence that substituted "the socket" as the
# place -- naming a socket that had nothing to do with a failed `apps` query.
for extra, needle in (("no-cache", "never run"),
                      ("error", "ran and failed"),
                      ("unhealthy:500", "answered 500"),
                      ("timeout:6", "stalled"),
                      ("unreadable:podman", "podman runtime is installed")):
    text = classify_rows([scan_row(extra)])
    check(f"{extra!r} reports COULD NOT LOOK, distinctly",
          "COULD NOT LOOK" in text and needle in text, f"got: {text.splitlines()[:1]}")

# A marker whose branch writes no `loc` must not have a place invented for it. This is
# the assertion the old generic branch would have failed: `apps` never touched a socket.
_no_loc = classify_rows([{"kind": "scan", "id": "apps", "ver": str(int(_time.time())),
                          "loc": "", "extra": "error", "perms": ""}])
check("a marker with no loc names no place",
      "COULD NOT LOOK: apps" in _no_loc and "socket" not in _no_loc,
      f"got: {_no_loc.splitlines()[:1]}")
# The same for a timeout: the projects walk reads local files, so its kill is no stall of a
# connection, and what it read is gone with it.
_walk = classify_rows([{"kind": "scan", "id": "projects", "ver": str(int(_time.time())),
                        "loc": "", "extra": "timeout:60", "perms": ""}])
check("a timeout with no loc claims no connection, and says its rows were not kept",
      "COULD NOT LOOK: projects" in _walk and "connection" not in _walk
      and "none of its rows were kept" in _walk, f"got: {_walk.splitlines()[:1]}")

# bin/classify reads payloads a fleet collector may have merged from several hosts, so it
# is not entitled to say which platform anything is. "no Docker socket on this Mac" was
# the wording that made that claim.
for extra in ("absent", "error", "timeout:6", "unreadable:podman"):
    check(f"{extra!r} claims no platform",
          "this Mac" not in classify_rows([scan_row(extra)]),
          "a matcher over a mixed-platform payload cannot know the platform")

check("a gap is never silently an empty finding set",
      "No AI agents found." not in classify_rows([scan_row("timeout:6")]),
      "'no agents' under an unread branch is the lie this whole marker exists to stop")

# THE DISTINCTION `unreadable:` WAS ADDED FOR, asserted as a DIFFERENCE rather than as a
# string. A host running Podman and a host running no containers at all both reach this
# renderer with no Docker socket behind them; if they read the same, the state an operator
# has to act on is being reported as the one that needs nothing.
#
# WHAT IT CATCHES, checked by mutation rather than assumed: a renderer that gives the two
# reasons the same sentence -- which is what "simplifying" this band into one branch would
# do. It CANNOT see a producer that stops emitting the term, because the rows here are
# written by hand; osquery/test/docker_states.sh owns that half and fails on it.
check("a runtime we cannot read does not read as a machine with none",
      classify_rows([scan_row("unreadable:podman")]) != classify_rows([scan_row("absent")]),
      "`absent` and `unreadable:podman` rendered identically, which is the bug itself")
check("...and it is not folded into an empty finding set either",
      "No AI agents found." not in classify_rows([scan_row("unreadable:podman")]),
      "uncounted containers reported as no agents is the same lie one hop later")

# A DROPPED ROW HEDGES THE HEADLINE, and is said above it. A payload of a kind no route
# declares -- the `ext` bug -- printed an unhedged "No AI agents found." first and named the
# drop only at the foot of the report.
_drop = [{"kind": "zzz", "id": "x", "ver": "", "loc": "", "extra": "", "perms": ""}]
_dt = classify_rows(_drop)
check("a dropped row does not read as a clean machine",
      "No AI agents found." not in _dt and -1 < _dt.find("DROPPED: 1 row(s)")
      < _dt.find("No AI agents found"), _dt)
check("...and the JSON counts it", json.loads(classify_rows(_drop, "--json")).get("dropped") == 1)

# --- home roots and anchors: the two halves of one fix -----------------------------
#
# There were three hand-written copies of `/Users/[^/]+/` -- this matcher's path globs,
# its tool-dir bridge, and tools/agent_status.py's replay, whose comment claimed the two
# "cannot disagree" while being a copy. They are one ROOT_KINDS list in bin/classify now,
# and it covers every platform at once because a fleet payload can carry rows from several.

def classify_json(rows, *extra):
    """classify() over an inline row list, as JSON. The sibling of classify_rows()."""
    return json.loads(subprocess.run(
        [sys.executable, str(ROOT / "bin" / "classify"), "--json", "--show-unmatched",
         *extra],
        input=json.dumps(rows), capture_output=True, text=True, check=True).stdout)


def _rows(*paths):
    return [{"kind": "file", "id": p, "ver": "", "loc": p, "extra": "", "perms": ""}
            for p in paths]

def _ids(rows):
    r = json.loads(subprocess.run(
        [sys.executable, str(ROOT / "bin" / "classify"), "--json", "--show-unmatched"],
        input=json.dumps(rows), capture_output=True, text=True, check=True).stdout)
    return {f["id"] for f in r["findings"]}

def _kind(kind, *ids, extra=""):
    return [{"kind": kind, "id": i, "ver": "1.0", "loc": i, "extra": extra, "perms": ""}
            for i in ids]

def _claims(rows):
    r = classify_json(rows)
    return {e["id"]: f["id"] for f in r["findings"] for e in f["evidence"]}, unmatched_ids(r)

# --- a `pip` row is an installed Python package, matched on pypi's values -------------
# osquery's python_packages reaches a venv the tool-dir glob never sees, and the
# python_packages route borrows the pypi route's list (routes.yaml), so one `pypi:` value
# finds an agent in a venv and a framework in one -- and declines the library a framework is
# built on and the client it calls. A `pysite` row is an environment, registered on a
# retired route, so it is reported unmatched and never dropped.
def _pip(name, own=False):
    """A project venv's row, or with `own` one of python_packages' own roots, the only place
    the binding ships an agent's pip row from (tools/render_match.py's PROJECTS_SELECT)."""
    return {"kind": "pip", "id": name, "ver": "1.0", "extra": "" if own else "project",
            "perms": "", "loc": ("/Users/x/.pyenv/versions/3.12.4/lib/python3.12/site-packages"
                                 if own else "/Users/x/proj/.venv/lib/python3.12/site-packages")}

_rp = json.loads(subprocess.run(
    [sys.executable, str(ROOT / "bin" / "classify"), "--json", "--show-unmatched"],
    input=json.dumps([_pip("smolagents"), _pip("aider-chat", own=True), _pip("langchain-core"),
                      _pip("openai"),
                      {"kind": "pysite", "id": "/Users/x/proj/.venv/lib/python3.12/site-packages",
                       "ver": "", "loc": "/Users/x/proj/.venv/lib/python3.12/site-packages",
                       "extra": "", "perms": ""}]),
    capture_output=True, text=True, check=True).stdout)
check("an agent framework in a venv is an agent framework finding, with the venv as its path",
      [(f["id"], f.get("path")) for f in _rp["agent_frameworks"]]
      == [("smolagents", "/Users/x/proj/.venv/lib/python3.12/site-packages")],
      str(_rp["agent_frameworks"]))
check("an agent in an interpreter's own site-packages is an agent finding, through "
      "the same borrowed values",
      {f["id"] for f in _rp["findings"]} == {"aider"}, str([f["id"] for f in _rp["findings"]]))
check("langchain-core and openai are declined, not dropped",
      {"langchain-core", "openai"} <= unmatched_ids(_rp) and not _rp.get("dropped"),
      f"unmatched={sorted(unmatched_ids(_rp))} dropped={_rp.get('dropped')}")
check("a pysite environment row is unmatched rather than dropped",
      any(r["kind"] == "pysite" for r in _rp["unmatched"]) and not _rp.get("dropped"))
# A GLOBAL INSTALL SPEAKS BEFORE A PROJECT'S COPY, newer or not: the project depends on the
# package, and the finding's version and path are the install a user put there.
_gp = json.loads(subprocess.run(
    [sys.executable, str(ROOT / "bin" / "classify"), "--json"],
    input=json.dumps([{"kind": "npm", "id": "ai", "ver": "5.0.0", "extra": "project", "perms": "",
                       "loc": "/Users/x/proj/web/node_modules/ai/package.json"},
                      {"kind": "npm", "id": "ai", "ver": "4.0.0", "extra": "", "perms": "",
                       "loc": "/usr/local/lib/node_modules/ai"}]),
    capture_output=True, text=True, check=True).stdout)
check("a global install speaks for a finding before a project's newer copy",
      [(f.get("version"), f.get("path")) for f in _gp["agent_frameworks"]]
      == [("4.0.0", "/usr/local/lib/node_modules/ai")], str(_gp["agent_frameworks"]))
# ...OF WHATEVER KIND. A uv tool directory is a `file` row, which is not an install record,
# and the project's `pip` row is; the project's copy still does not speak for the finding.
_gt = json.loads(subprocess.run(
    [sys.executable, str(ROOT / "bin" / "classify"), "--json"],
    input=json.dumps([{"kind": "pip", "id": "crewai", "ver": "1.15.49", "extra": "project",
                       "perms": "", "loc": "/home/dana/proj/crew/.venv/lib/python3.12/site-packages"},
                      {"kind": "file", "id": "/home/dana/.local/share/uv/tools/crewai/", "ver": "",
                       "extra": "", "perms": "",
                       "loc": "/home/dana/.local/share/uv/tools/crewai/"}]),
    capture_output=True, text=True, check=True).stdout)
check("a global tool directory speaks before a project's package row",
      [(f.get("version"), f.get("path")) for f in _gt["agent_frameworks"]]
      == [(None, "/home/dana/.local/share/uv/tools/crewai/")], str(_gt["agent_frameworks"]))

# `matches` NAMES THE IDENTIFIER BEHIND EACH EVIDENCE ROW, in evidence order and on the route
# that holds it: a container row is credited to `images`, whose values container_images
# borrows, and a uv directory to `pypi`.
_mf = classify_json([{"kind": k, "id": i, "ver": "", "loc": i if k == "file" else "",
                      "extra": "", "perms": ""}
                     for k, i in (("container", "paulgauthier/aider:latest"), ("brew", "aider"),
                                  ("file", "/home/dana/.local/share/uv/tools/aider-chat/"),
                                  ("file", "/home/dana/.aider"))])["findings"]
check("--json names the identifier behind each evidence row, on the route that holds it",
      [(f["id"], f.get("matches")) for f in _mf] == [("aider", [
          {"route": "images", "value": "paulgauthier/aider"},
          {"route": "homebrew", "value": "aider"},
          {"route": "pypi", "value": "aider-chat"},
          {"route": "state_dirs", "value": "~/.aider"}])], json.dumps(_mf)[:400])

# THE NEAR MISS. `~/.claude` was front-anchored only, so it also matched `.claudefoo` --
# and that is not hypothetical: `/home/%/.%/` on a real Linux box returns `.claude/` and
# `.claudefoo/` side by side. `home-dir` anchors both ends.
check("a state dir matches, with and without the trailing slash",
      _ids(_rows("/Users/dana/.claude/")) == {"claude-code"}
      and _ids(_rows("/home/dana/.claude")) == {"claude-code"})
for near in ("/Users/dana/.claudefoo/", "/home/dana/.claudefoo/", "/root/.claude-backup/"):
    check(f"a near miss is NOT claimed ({near})",
          _ids(_rows(near)) == set(),
          "front-anchored only, this matched -- the bug the home-dir anchor closes")

# THE OTHER HALF: `binaries` names a command, never a prefix of one. One `uv tool install
# hermes-agent` writes hermes, hermes-acp and hermes-agent, so hermes alone finds the
# install, and a prefix would claim any tool that shares the name -- `claude-monitor`, a
# third-party usage monitor installed with uv, is not Claude Code.
check("the command is claimed, wherever the home is",
      _ids(_rows("/Users/alice/.local/bin/hermes")) == {"hermes"}
      and _ids(_rows("/root/.local/bin/hermes")) == {"hermes"})
for cmd in ("/home/alice/.local/bin/hermes-acp", "/root/.local/bin/hermes-agent",
            "/home/alice/.local/bin/claude-monitor"):
    check(f"a name that merely starts with a value is not claimed ({cmd})",
          _ids(_rows(cmd)) == set(), "a prefix match claims other vendors' tools")

# PI'S LOOKALIKES, which a Python host carries for free: ~/.pipx starts with Pi's ~/.pi.
check("~/.pi is Pi and ~/.pipx is not",
      _ids(_rows("/home/dana/.pi/")) == {"pi"}
      and _ids(_rows("/home/dana/.pipx/", "/Users/dana/.pip/")) == set())
# Pi's own libraries and the unscoped placeholder share its name and are not the agent.
# Current OpenClaw depends on @earendil-works/pi-tui, and a bun global hoists it into a row.
_pi = classify_json([{"kind": "npm", "id": n, "ver": "1.0", "loc": "/x", "extra": "",
                      "perms": ""}
                     for n in ("@earendil-works/pi-coding-agent", "@earendil-works/pi-tui",
                               "@earendil-works/pi-ai", "pi-coding-agent", "pi-acp")])
check("only the coding-agent package is evidence for Pi",
      {e["id"] for f in _pi["findings"] for e in f["evidence"]}
      == {"@earendil-works/pi-coding-agent"},
      f"got {[(f['id'], [e['id'] for e in f['evidence']]) for f in _pi['findings']]}")

# Every home root, on the routes that use them, including root's -- which is not under
# /home and cannot be reached by a `[^/]+` component.
check("Linux and root home roots resolve on the path routes",
      _ids(_rows("/home/dana/.openclaw/")) == {"openclaw"}
      and _ids(_rows("/root/.codex/")) == {"codex-cli"}
      and _ids(_rows("/root/.local/bin/claude")) == {"claude-code"})

# The TOOL_DIR bridge under Linux roots. aider installs as `aider-chat` under uv while
# its state dir is `~/.aider`; without the bridge the evidence says aider and the
# classifier says nothing.
check("the pipx/uv tool-dir bridge works under every home root",
      _ids(_rows("/home/alice/.local/share/uv/tools/aider-chat/")) == {"aider"}
      and _ids(_rows("/root/.local/pipx/venvs/aider-chat/")) == {"aider"})

# A path that is NOT under any home root must not match, or the alternation is really a
# substring search.
check("a path outside every home root is not claimed",
      _ids(_rows("/opt/dana/.claude/", "/srv/home/dana/.claude/")) == set())

# WINDOWS ROOTS (SPEC.md 6.4.7), on real catalog values: either separator, any drive, every
# path route. `\` separates only under a Windows root.
check("a Windows home root resolves on every path route",
      _ids(_rows("C:\\Users\\dana\\.claude\\")) == {"claude-code"}
      and _ids(_rows("d:/Users/dana/.claude")) == {"claude-code"}
      and _ids(_rows("C:\\Users\\dana\\.local\\bin\\hermes")) == {"hermes"}
      and _ids(_rows("C:\\Users\\dana\\.local\\pipx\\venvs\\aider-chat\\")) == {"aider"}
      and _ids([{"kind": "proc", "id": p, "ver": "", "loc": p, "extra": "", "perms": ""}
                for p in ("C:\\Users\\dana\\.local\\share\\claude\\versions\\2.1.292",)])
      == {"claude-code"})
for near in ("C:\\Users\\dana\\.claudefoo\\", "C:\\users\\dana\\.claude\\",
             "C:\\Users\\dana\\.local\\bin\\hermes-acp", "/home/dana\\.claude"):
    check(f"a Windows near miss is NOT claimed ({near})", _ids(_rows(near)) == set())
# `claude.exe` is not `~/.local/bin/claude`: the anchor that refuses claude-monitor refuses it
# too, so the Windows installer's binary is a value of its own, and one that claims nothing
# beside it.
check("claude.exe is Claude Code by its own value, and claude.exe-helper is nothing",
      _ids(_rows("C:\\Users\\dana\\.local\\bin\\claude.exe")) == {"claude-code"}
      and _ids(_rows("C:\\Users\\dana\\.local\\bin\\claude.exe-helper")) == set())

# HERMES, BY THE ROUTES ITS INSTALLER, DESKTOP APPS AND IMAGE ADD. Each value is the narrowest one
# that is the agent, so the lookalikes are the generic `hermes` names other software uses. One
# classifier run, and each check names the agent a row lands on, so a value moved to another
# entry turns it red.
_H = "C:\\Users\\dana\\AppData\\Local\\hermes\\bin\\"
_hrun = classify_json(
    [*_kind("proc", *(_H + n for n in ("hermes.exe", "hermes.exe.deleteme",
                                       "hermes.exe.4242.deleteme", "hermes-acp.exe")),
            "C:\\Users\\dana\\.cargo\\bin\\hermes.exe",
            "C:\\Users\\dana\\AppData\\Local\\hermes\\hermes.exe",
            "C:\\Users\\dana\\AppData\\Local\\hermes-engine\\bin\\hermes.exe",
            "C:\\Users\\dana\\AppData\\Local\\Programs\\hermes\\hermes.exe"),
     *_kind("file", _H + "hermes-acp.exe", _H + "hermes.exe",
            "C:\\Users\\dana\\AppData\\Local\\other\\bin\\hermes-acp.exe"),
     *_kind("msix", "NousResearch.HermesBundled_e60prshbsznhj",
            "NousResearch.HermesLight_e60prshbsznhj"),
     *_kind("app", "com.nousresearch.hermes-bundled", "com.nousresearch.hermes-light"),
     *_kind("image", "docker.io/nousresearch/hermes-agent:latest", "hermes-agent:latest",
            "nousresearch/hermes-sandbox:latest", "nousresearch/hermes-agent-fork:latest")])
_hc = {(e["kind"], e["id"]): f["id"] for f in _hrun["findings"] for e in f["evidence"]}
check("the Windows installer's launchers, running, are Hermes, renamed aside or not",
      all(_hc.get(("proc", _H + n)) == "hermes"
          for n in ("hermes.exe", "hermes.exe.deleteme", "hermes.exe.4242.deleteme",
                    "hermes-acp.exe")), f"got {_hc}")
check("a hermes.exe outside the agent's launcher directory is NOT claimed",
      not [k for k in _hc if k[0] == "proc" and not k[1].startswith(_H)], f"got {_hc}")
check("the installer's hermes-acp.exe, idle, is Hermes; its generic hermes.exe and another "
      "app's hermes-acp.exe are not",
      [k for k in _hc if k[0] == "file"] == [("file", _H + "hermes-acp.exe")]
      and _hc[("file", _H + "hermes-acp.exe")] == "hermes", f"got {_hc}")
check("Hermes Desktop's MSIX family and bundle id are Hermes, and the Light client's are not",
      {k: v for k, v in _hc.items() if k[0] in ("msix", "app")}
      == {("msix", "NousResearch.HermesBundled_e60prshbsznhj"): "hermes",
          ("app", "com.nousresearch.hermes-bundled"): "hermes"}, f"got {_hc}")
check("the vendor's image is Hermes; a local build, the sandbox and a fork are not",
      {k: v for k, v in _hc.items() if k[0] == "image"}
      == {("image", "docker.io/nousresearch/hermes-agent:latest"): "hermes"}, f"got {_hc}")


# --- the Linux package routes, and the lookalikes the base OS ships ----------------
#
# THE POINT: a stock Ubuntu carries `libxcursor1` and `libwayland-cursor0`, both real deb
# packages whose names contain `cursor`. This is `libxdmcp` versus `mcp` again, except it
# arrives for free on every Linux box rather than having to be constructed -- so the
# assertion is cheap and the failure it guards is common.
def _deb(*names):
    return [{"kind": "deb", "id": n, "ver": "1.0", "loc": "", "extra": "amd64",
             "perms": ""} for n in names]

_r = classify_json(_deb("cursor", "libxcursor1", "libwayland-cursor0", "bash", "coreutils"))
_found = {f["id"] for f in _r["findings"]}
check("a real deb identifier is found", _found == {"cursor"},
      f"got {sorted(_found)}")
_evidence = {e["id"] for f in _r["findings"] for e in f["evidence"]}
check("the base OS lookalikes are NOT evidence for it",
      _evidence == {"cursor"},
      "libxcursor1 and libwayland-cursor0 contain the identifier as a substring -- an "
      "exact route must decline both, and this is what tells declined from never-looked-at")
check("...and they are reported unmatched rather than dropped",
      {"libxcursor1", "libwayland-cursor0"} <= set(unmatched_ids(_r)),
      "a kind absent from the registry is DROPPED, not unmatched -- the `ext` bug")

# THE WRONG GUESS FOR KIRO, ASSERTED AS WRONG. `dev.kiro.desktop` was read off
# Kiro.app/Contents/Info.plist in the shipped dmg, but the cask's zap stanza names
# `~/Library/Preferences/dev.kiro.cli.plist` -- so `dev.kiro.cli` is the value a reader
# transcribing vendor metadata would write, and it belongs to a DIFFERENT product (Kiro
# CLI, whose app ships com.amazon.codewhisperer). This is the bot.molt.mac shape exactly,
# and the only way to keep it fixed is to assert that the wrong value does not match.
#
# The helper sub-bundle is the second half: an app bundle ships nested helpers whose ids
# extend the parent's, so `com.google.antigravity.helper.renderer` tests that bundle_ids is
# really exact and not a prefix. If it ever became a prefix route, one install would report
# as several.
def _app(*ids):
    return [{"kind": "app", "id": i, "ver": "1.0", "loc": f"/Applications/{i}.app",
             "extra": "", "perms": ""} for i in ids]

_r = classify_json(_app("dev.kiro.desktop", "dev.kiro.cli",
                        "com.google.antigravity", "com.google.antigravity.helper.renderer"))
_found = {f["id"] for f in _r["findings"]}
check("the agentic IDE forks are found by their real bundle ids",
      _found == {"kiro", "antigravity"}, f"got {sorted(_found)}")
_evidence = {e["id"] for f in _r["findings"] for e in f["evidence"]}
check("the vendor-metadata guess is NOT evidence for kiro",
      "dev.kiro.cli" not in _evidence,
      "dev.kiro.cli is the CLI's preference domain, not this app's bundle id -- if it "
      "matches, the catalog has been written from the zap stanza rather than the artifact")
check("a nested helper bundle is NOT evidence for antigravity",
      "com.google.antigravity.helper.renderer" not in _evidence,
      "bundle_ids is an exact route; as a prefix it would report one install as several")
check("...and both are reported unmatched rather than dropped",
      {"dev.kiro.cli", "com.google.antigravity.helper.renderer"} <= set(unmatched_ids(_r)),
      "a kind absent from the registry is DROPPED, not unmatched -- the `ext` bug")

# rpm carries the same value on a different route, and the two must not be confused: the
# uniqueness check is keyed on (route, value), so `cursor` is legitimately both.
_rpm = [{"kind": "rpm", "id": "cursor", "ver": "3.19.7", "loc": "",
         "extra": "Cursor", "perms": ""}]
check("the rpm route resolves the same identifier",
      {f["id"] for f in classify_json(_rpm)["findings"]} == {"cursor"})

# desktop_ids is the only route that can see an AppImage install, and one install writes
# more than one entry -- so an exact match must take the catalogued one and leave the rest.
_desk = [{"kind": "desktop", "id": n, "ver": "", "loc": f"/usr/share/applications/{n}",
          "extra": "", "perms": ""}
         for n in ("cursor.desktop", "cursor-url-handler.desktop",
                   "com.google.Chrome.desktop", "python3.12.desktop")]
_rd = classify_json(_desk)
check("a desktop entry resolves the agent",
      {f["id"] for f in _rd["findings"]} == {"cursor"})
check("a SECOND entry from the same install is not a second finding",
      {e["id"] for f in _rd["findings"] for e in f["evidence"]} == {"cursor.desktop"},
      "cursor-url-handler.desktop is one install's second file, not a second install")

# The systemd marker carries two values that are easy to read as one thing, and the query
# is where the difference is decided: a host WITH systemd has hundreds of units, so
# zero-with-a-socket is `unhealthy:no-units` and never a clean machine. No socket file at
# all is `absent` -- no systemd, so there are no units to miss.
# This is the branch a container exercises and a CI runner never will.
def _systemd(extra):
    return classify_rows([{"kind": "scan", "id": "systemd",
                           "ver": str(int(_time.time())),
                           "loc": "/run/dbus/system_bus_socket",
                           "extra": extra, "perms": ""}])


_txt = _systemd("unhealthy:no-units")
check("an unreadable systemd unit list is a gap, not silence",
      "COULD NOT LOOK: systemd" in _txt
      and "No AI agents found in the parts that could be read." in _txt,
      "zero units with no bus is indistinguishable from a clean host without this")

_txt = _systemd("absent")
check("...but no systemd at all is an absence, and does not hedge the report",
      "NOTHING TO LOOK AT: systemd" in _txt
      and "No AI agents found." in _txt
      and "No AI agents found in the parts that could be read." not in _txt,
      "hedging here withholds the clean answer from every machine without systemd")

# A systemd unit is EVIDENCE AND NOT AN IDENTIFIER, and this assertion is why.
#
# The obvious catalog entry is `systemd_prefixes: [ai.openclaw.]`, mirroring the macOS
# launchd prefix. It would be a guess: those launchd labels were read off a live install
# and no Linux unit name has been. So the route is registered -- which keeps kind='unit'
# rows unmatched rather than DROPPED -- and carries no values.
#
# This is the test that caught the guess when it was written, and it is what will fail if
# someone adds the prefix without reading it off an install.
_unit = [{"kind": "unit", "id": "ai.openclaw.gateway.service", "ver": "",
          "loc": "/etc/systemd/system/ai.openclaw.gateway.service",
          "extra": "disabled", "perms": ""}]
_ru = classify_json(_unit)
check("a unit name alone does NOT identify an agent",
      not _ru["findings"],
      "no agent's systemd unit name has been read off a real install, so matching one "
      "would be a guess wearing a finding's clothes")
check("...and the unit is still reported, as unmatched evidence",
      "ai.openclaw.gateway.service" in unmatched_ids(_ru),
      "an unregistered kind is dropped, not unmatched -- the `ext` bug")

# A VS Code extension id is `publisher.name`, which is what the row's `name` column already
# holds. The wrong expression -- publisher_id || '.' || name -- yields a GUID-prefixed
# string, and this asserts the catalog carries the right shape.
_vsc = [{"kind": "vscodeext", "id": n, "ver": "4.1.17",
         "loc": "/home/dana/.vscode/extensions/x", "extra": "vscode", "perms": ""}
        for n in ("saoudrizwan.claude-dev", "continue.continue",
                  "6f42e67d-d7ea-4a53-8704-2ae8bf2d86f3.saoudrizwan.claude-dev")]
_rv = classify_json(_vsc)
check("a VS Code extension resolves on publisher.name",
      "cline" in {f["id"] for f in _rv["findings"]})
check("a GUID-prefixed id is NOT claimed",
      "6f42e67d-d7ea-4a53-8704-2ae8bf2d86f3.saoudrizwan.claude-dev"
      in unmatched_ids(_rv),
      "publisher_id is a GUID, so the obvious expression produces this -- it must not "
      "match, or a wrong query would look correct")
# BOTH AGENTS ON THIS ROUTE, AND SEPARATELY. Continue used to be installed by
# 78-linux-vscode and deliberately left out of the catalog, with this assertion checking it
# stayed unmatched. It is catalogued now -- its own manifest calls it an agent and it
# contributes applyCodeFromChat, acceptDiff and focusEdit, so it writes to your files --
# and the assertion inverts. What matters is that the two resolve to DIFFERENT agents:
# they are the same shape, so a matcher that collapsed them would look like it worked.
check("a second agent on the same route resolves separately",
      {f["id"] for f in _rv["findings"]} == {"cline", "continue"},
      f"got {sorted(f['id'] for f in _rv['findings'])}")
check("...and neither claims the other's identifier",
      all({e["id"] for e in f["evidence"]} ==
          {"saoudrizwan.claude-dev" if f["id"] == "cline" else "continue.continue"}
          for f in _rv["findings"]),
      "two extensions of the same shape on one route is exactly where a prefix or "
      "substring match would silently merge two findings into one")


# --- running: a proc row resolves through another route's values ---------------------
# running_apps and running_npm carry no values of their own. They read bundle_ids and npm,
# so a running agent needs no second identifier, and a finding with a proc row says the
# agent is running rather than only installed.
_proc = [
    {"kind": "proc", "id": "ai.openclaw.mac", "ver": "", "loc": "/Applications/OpenClaw.app",
     "extra": "", "perms": ""},
    {"kind": "proc", "id": "@openai/codex", "ver": "",
     "loc": "/opt/homebrew/lib/node_modules/@openai/codex/vendor/codex", "extra": "", "perms": ""},
    {"kind": "npm", "id": "@google/gemini-cli", "ver": "0.63.0",
     "loc": "/usr/local/lib/node_modules/@google/gemini-cli/package.json", "extra": "", "perms": ""},
    {"kind": "proc", "id": "com.apple.finder", "ver": "",
     "loc": "/System/Library/CoreServices/Finder.app", "extra": "", "perms": ""},
]
_rp = classify_json(_proc)
_running = {f["id"]: f.get("running") for f in _rp["findings"]}
check("a running app resolves through bundle_ids and is marked running",
      _running.get("openclaw") is True, f"got {_running}")
check("a running npm package resolves through npm and is marked running",
      _running.get("codex-cli") is True, f"got {_running}")
check("an installed agent with no proc row is NOT marked running",
      "gemini-cli" in _running and _running["gemini-cli"] is None, f"got {_running}")
_rc = classify_json([{"kind": "proc", "id": "/home/dana/.local/share/claude/versions/2.1.292",
                      "ver": "", "loc": "/home/dana/.local/share/claude/versions/2.1.292",
                      "extra": "", "perms": ""}])
check("a native Claude Code process resolves through process_paths and is marked running",
      [(f["id"], f.get("running")) for f in _rc["findings"]] == [("claude-code", True)],
      f"got {[(f['id'], f.get('running')) for f in _rc['findings']]}")
check("an unclaimed process is unmatched, not dropped",
      "com.apple.finder" in unmatched_ids(_rp),
      "a kind absent from the registry is DROPPED, not unmatched -- the `ext` bug")


# --- version skew: refused, never matched in part (SPEC.md 10) ----------------------
# The refusal is an error with a reason and no report, which is distinguishable from a
# clean machine; a partial match is not.
import tempfile as _tf3, yaml as _yaml3

_cat = _yaml3.safe_load((ROOT / "catalog" / "catalog.yaml").read_text())
_cat["version"] = 99
with _tf3.NamedTemporaryFile("w", suffix=".yaml", delete=False) as _fh:
    _yaml3.safe_dump(_cat, _fh)
    _newer = _fh.name
_rows_j = json.dumps(_deb("cursor"))
_proc = subprocess.run(
    [sys.executable, str(ROOT / "bin" / "classify"), "--json", "--catalog", _newer],
    input=_rows_j, capture_output=True, text=True)
check("a catalog version this matcher does not read is refused, with no report",
      _proc.returncode != 0 and not _proc.stdout.strip() and "version 99" in _proc.stderr,
      f"rc={_proc.returncode} out={_proc.stdout.strip()[:80]!r} err={_proc.stderr.strip()[:120]}")
_proc2 = subprocess.run(
    [sys.executable, str(ROOT / "bin" / "classify"), "--json"],
    input=_rows_j, capture_output=True, text=True)
check("...and the shipped catalog is read",
      _proc2.returncode == 0 and "version" not in _proc2.stderr,
      f"rc={_proc2.returncode} err={_proc2.stderr.strip()[:160]!r}")


# --- the coverage recorder must credit the route that actually matched ------------
# tools/agent_status.py --record replays a run and writes which identifiers it proved.
# It used to credit the whole glob GROUP for any kind='file' match, so a row for
# ~/.local/share/uv/tools/aider-chat/ recorded `state_dirs: ~/.aider` as observed in a
# real install -- an identifier that appeared nowhere in that run. A measuring tool
# reporting a plausible wrong answer is the exact failure this repo is built around, so
# it is asserted here rather than trusted.
import importlib.util as _ilu, importlib.machinery as _ilm, tempfile as _tf2

_spec = _ilu.spec_from_loader("agent_status",
    _ilm.SourceFileLoader("agent_status", str(ROOT / "tools" / "agent_status.py")))
_st = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_st)

_rows = [{"kind": "file", "id": "/Users/x/.local/share/uv/tools/aider-chat/", "ver": "",
          "loc": "/Users/x/.local/share/uv/tools/aider-chat/", "extra": "", "perms": ""}]
with _tf2.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh:
    json.dump(_rows, _fh)
with _tf2.TemporaryDirectory() as _d:
    _st.record(_fh.name, _d, out=pathlib.Path(_d) / "observed.json")
    _rec = json.loads((pathlib.Path(_d) / "observed.json").read_text())["identifiers"]
_got = {(r["route"], r["value"]) for r in _rec}

check("recording credits the route that matched (pypi, from the tool dir)",
      ("pypi", "aider-chat") in _got, f"got {sorted(_got)}")
check("recording does NOT credit a state dir the run never produced",
      not any(r == "state_dirs" for r, _ in _got),
      "~/.aider appears in no row here; crediting it would report the strongest evidence "
      "for a path no machine produced")

# A ROW REACHED ONLY THROUGH A values_from ROUTE CREDITS THE ROUTE THAT OWNS THE VALUE.
# running_npm borrows npm's values, so a `proc` row naming the package proves (npm, value).
# It used to prove nothing: the borrowing route has no key of its own in the catalog, so the
# recorder read an empty list under its name -- unnoticed while every scenario also produced
# the owning route's row, and fatal to an entry those rows alone find.
_rows_vf = [{"kind": "proc", "id": "@openai/codex", "ver": "", "loc": "", "extra": "",
             "perms": ""}]
with _tf2.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh_vf:
    json.dump(_rows_vf, _fh_vf)
with _tf2.TemporaryDirectory() as _d:
    _st.record(_fh_vf.name, _d, out=pathlib.Path(_d) / "observed.json")
    _rec_vf =json.loads((pathlib.Path(_d) / "observed.json").read_text())["identifiers"]
check("recording credits the owning route for a row a values_from route matched",
      {(x["route"], x["value"]) for x in _rec_vf} == {("npm", "@openai/codex")},
      str(_rec_vf))

# AN MCP SERVER ROW PROVES ONLY THE ENDPOINT HOST ITS OWN ROUTE OWNS (SPEC.md 3.2). A package a
# configuration names is what a scenario typed, so an MCP server row naming one proves nothing:
# npx or uvx fetching it is what does, and a `uv` row's dist-info spelling credits the value
# as the catalog writes it.
_rows_sv = [
    {"kind": "mcp", "id": "vanta", "ver": "", "loc": "/home/dana/.claude.json",
     "extra": json.dumps({"manager": "mcp-remote", "endpoint": "https://mcp.vanta.com"}),
     "perms": ""},
    {"kind": "mcp", "id": "pw", "ver": "", "loc": "/home/dana/.claude.json",
     "extra": json.dumps({"manager": "npx", "package": "@playwright/mcp"}), "perms": ""},
    {"kind": "uv", "id": "mcp_server_fetch", "ver": "", "loc": "/home/dana/.cache/uv",
     "extra": "", "perms": ""},
]
with _tf2.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh_sv:
    json.dump(_rows_sv, _fh_sv)
with _tf2.TemporaryDirectory() as _d:
    _st.record(_fh_sv.name, _d, out=pathlib.Path(_d) / "observed.json")
    _rec_sv = json.loads((pathlib.Path(_d) / "observed.json").read_text())["identifiers"]
check("an MCP server row credits its endpoint host, a configured package nothing, and a uv row "
      "the catalog's spelling",
      {(x["route"], x["value"]) for x in _rec_sv}
      == {("mcp_endpoints", "mcp.vanta.com"), ("uv", "mcp-server-fetch")}, str(_rec_sv))

# A SCENARIO IS EXPECTED TO PRODUCE ONLY WHAT ITS PLATFORM CAN. macOS and Linux scenarios find
# Cursor too, and counting them toward its Windows Uninstall key read the key as tested-absent
# wherever they had recorded -- and as missing, in the coverage job, wherever they reported.
_cur = next(a for a in _st.collect()["agents"] if a["id"] == "cursor")
_key = next(i for i in _cur["identifiers"] if i["route"] == "uninstall_keys")
_kp = {n: json.loads((ROOT / "test" / "scenarios" / n / "expected.json").read_text())
       .get("platform") for n in _key["asserted_by_ci"]}
check("a Windows-only identifier is expected only of Windows scenarios",
      bool(_kp) and set(_kp.values()) == {"windows"}, str(_kp))

# THE FLOOR NOTE NAMES ONLY SCENARIOS THAT CAN MOVE A COUNT. It named every unrecorded one,
# 00-baseline among them, whose empty must_find can never produce an identifier.
_data = _st.collect()
_short = {s for a in _st.entries(_data) for i in a["identifiers"]
          if i["state"] in ("none", "tested-absent") for s in i["asserted_by_ci"]}
check("the floor note names no scenario that asserts no uncovered identifier",
      set(_data["floor_scenarios"]) <= _short, f"got {_data['floor_scenarios']}")
# ...AND AN AGENT FRAMEWORK HOLDS THE COUNT DOWN AS AN AGENT DOES, since the count is over
# every list: 129-linux-agent-frameworks asserts only agent frameworks, and was left out
# while it had not recorded.
_fw_short = {s for a in _data["agent_frameworks"] for i in a["identifiers"]
             if i["state"] in ("none", "tested-absent") for s in i["asserted_by_ci"]
             if not (ROOT / "test" / "scenarios" / s / "observed.json").exists()}
check("the floor note names an unrecorded scenario an agent framework holds down",
      _fw_short <= set(_data["floor_scenarios"]),
      f"missing {sorted(_fw_short - set(_data['floor_scenarios']))}")
_bare = [n for n in _st.ci_scenarios()
         if not _st._scenarios.must_find(n, lambda m: _st._scenarios.read(m)[0], _cat["agents"])]
check("...and a scenario with an empty must_find is never one of them",
      _bare and not set(_bare) & set(_data["floor_scenarios"]), f"empty must_find: {_bare}")

# classify tries the tool dir `loc` names when `id`'s is unlisted (the tool-dir vectors'
# shape); the recorder must credit what classify matched.
_mixed = [{"kind": "file", "id": "/Users/x/.local/pipx/venvs/not-an-agent/", "ver": "",
           "loc": "/Users/x/.local/share/uv/tools/aider-chat/", "extra": "", "perms": ""}]
with _tf2.NamedTemporaryFile("w", suffix=".json", delete=False) as _fm:
    json.dump(_mixed, _fm)
with _tf2.TemporaryDirectory() as _d:
    _st.record(_fm.name, _d, out=pathlib.Path(_d) / "observed.json")
    _got = {(r["route"], r["value"]) for r in
            json.loads((pathlib.Path(_d) / "observed.json").read_text())["identifiers"]}
check("recording credits a tool dir named by `loc` when `id` names an unlisted one",
      _got == {("pypi", "aider-chat")}, f"got {sorted(_got)}")

# --- an observation names the run that produced it --------------------------------
#
# THE FIELD THAT LETS PROOF OUTLIVE THE RUN. Without it, an observation from a CI runner
# and one from a maintainer's Mac are the same record, so "this identifier was once proved
# by CI" cannot be established after CI stops reproducing it -- which is the whole basis of
# a superseded record.
#
# Asserted in BOTH directions. A run id that appears when none was supplied would be
# manufactured provenance, which is worse than none: it would make a local run look like a
# CI run, and the catalog entry standing on it would cite a run that never happened.
with _tf2.TemporaryDirectory() as _d:
    _st.record(_fh.name, _d, os_version="24.04", arch="arm64", platform="linux",
               run_id="33702118455", out=pathlib.Path(_d) / "observed.json")
    _with_run = json.loads((pathlib.Path(_d) / "observed.json").read_text())["identifiers"]
with _tf2.TemporaryDirectory() as _d:
    _st.record(_fh.name, _d, out=pathlib.Path(_d) / "observed.json")
    _no_run = json.loads((pathlib.Path(_d) / "observed.json").read_text())["identifiers"]

check("an observation records the run that produced it",
      _with_run and all(r.get("run") == "33702118455" for r in _with_run),
      f"got {[r.get('run') for r in _with_run]}")
check("a local run records NO run id rather than inventing one",
      _no_run and not any("run" in r for r in _no_run),
      f"got {[r.get('run') for r in _no_run]}")

# --- a superseded record must be backed by an archived observation -----------------
#
# `superseded:` ships with NO records -- nothing in the catalog qualifies yet -- so every
# branch of its validator is unexercised code until the first real rename. That is exactly
# when you least want to discover it is wrong, so it is driven here with a synthetic
# record instead.
#
# The check that matters is the last one: a record whose cited observation is not in the
# tree is a guess wearing provenance-shaped fields, which is worse than a guess because it
# reads as evidence. The old `retired:` list had no such check at all, which is how two
# values naming a release that was never published stayed exempt from the coverage gate.
_vspec = _ilu.spec_from_loader("validate_catalog",
    _ilm.SourceFileLoader("validate_catalog", str(ROOT / "tools" / "validate_catalog.py")))
_vc = _ilu.module_from_spec(_vspec)
_vspec.loader.exec_module(_vc)

_REC = {"route": "bundle_ids", "value": "com.example.old", "last_version": "1.2.3",
        "last_proved": "2026-08-20", "by": "zz-probe", "run": "33511815638"}

with _tf2.TemporaryDirectory() as _d:
    _fake = pathlib.Path(_d)
    (_fake / "test" / "scenarios" / "zz-probe").mkdir(parents=True)
    _obs = _fake / "test" / "scenarios" / "zz-probe" / "observed.json"
    _saved_root = _vc.ROOT
    _vc.ROOT = _fake
    try:
        _obs.write_text(json.dumps({"scenario": "zz-probe", "identifiers": []}))
        _no_archive = _vc.archived_match("probe-agent", _REC)

        _obs.write_text(json.dumps({"scenario": "zz-probe", "identifiers": [], "archived": [
            {"agent": "probe-agent", "route": "bundle_ids", "value": "com.example.old",
             "agent_version": "1.2.3", "run": "33511815638"}]}))
        _matched = _vc.archived_match("probe-agent", _REC)

        # Same record, different run: the observation exists but is not the one cited.
        _obs.write_text(json.dumps({"scenario": "zz-probe", "identifiers": [], "archived": [
            {"agent": "probe-agent", "route": "bundle_ids", "value": "com.example.old",
             "agent_version": "1.2.3", "run": "99999999999"}]}))
        _wrong_run = _vc.archived_match("probe-agent", _REC)
    finally:
        _vc.ROOT = _saved_root

check("a superseded record with no archived observation is refused", not _no_archive)
check("a superseded record matching an archived observation is accepted", _matched)
check("a superseded record citing the WRONG run is refused", not _wrong_run,
      "the observation exists but did not come from the run the record names")

# The register superseded: replaced must not come back unread. Both directions: the live
# catalog carries only keys a tool reads, and `unverified:` at the top level is refused.
_tle = _vc.top_level_errors
check("the live catalog's top-level keys are all ones a tool reads",
      _tle(_yaml3.safe_load((ROOT / "catalog" / "catalog.yaml").read_text())) == [],
      "add the key to TOP_LEVEL only if a tool reads it")
check("a top-level unverified: block is refused",
      any("['unverified']" in e for e in _tle({"agents": [], "unverified": [{"value": "x"}]})),
      "it passed the validator before, and nothing reads it")
check("a not_agents: list is refused: a catalog lists agents and nothing else (SPEC.md 3)",
      any("['not_agents']" in e for e in _tle({"agents": [], "not_agents": ["Model runner"]})))
_empty = _tle({"agents": [], "untested": None})
check("an EMPTY untested: is refused too, once, by its own message",
      len(_empty) == 1 and "`untested:`" in _empty[0], f"got {_empty}")

# --- the classifier LABELS a superseded match, and never withholds it --------------
#
# The catalog carries no superseded records, so every branch of the label is unexercised
# until the first real rename -- which is the worst moment to discover it drops findings
# instead of marking them. Driven here with a synthetic catalog instead.
#
# The assertion that matters is the first: the agent is STILL FOUND. A superseded
# identifier exists for the machines nothing else will match, so a label that filtered
# would produce an empty result on exactly the fleet the record was kept for.
_sup_cat = _yaml3.safe_load((ROOT / "catalog" / "catalog.yaml").read_text())
for _a in _sup_cat["agents"]:
    if _a["id"] == "openclaw":
        _a["superseded"] = [{"route": "npm", "value": "moltbot", "last_version": "0.1.0",
                             "last_proved": "2026-09-02", "by": "56-openclaw-retired-names",
                             "run": "33702118455"}]
with _tf3.NamedTemporaryFile("w", suffix=".yaml", delete=False) as _fh2:
    _yaml3.safe_dump(_sup_cat, _fh2)

_sup_rows = [{"kind": "npm", "id": "moltbot", "ver": "0.1.0", "loc": "/x", "extra": "", "perms": ""},
             {"kind": "npm", "id": "openclaw", "ver": "2026.9.1", "loc": "/y", "extra": "", "perms": ""}]
with _tf3.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh3:
    json.dump(_sup_rows, _fh3)

_out = subprocess.run([sys.executable, str(ROOT / "bin" / "classify"), _fh3.name,
                       "--json", "--catalog", _fh2.name],
                      capture_output=True, text=True, check=True)
_sup_found = {f["id"]: f for f in json.loads(_out.stdout)["findings"]}
_oc = _sup_found.get("openclaw", {})

check("a superseded match is still a FINDING, not filtered out", "openclaw" in _sup_found,
      "the machines a superseded identifier exists for are the ones nothing else matches")
check("both generations are still reported as evidence",
      {e["id"] for e in _oc.get("evidence", [])} == {"moltbot", "openclaw"},
      f"got {sorted(e['id'] for e in _oc.get('evidence', []))}")
check("the superseded identifier is named", _oc.get("superseded") == ["moltbot"],
      f"got {_oc.get('superseded')}")
check("a finding with a current match is NOT only_superseded",
      _oc.get("only_superseded") is False, f"got {_oc.get('only_superseded')}")
check("--json speaks with the current generation, though the replaced one came first",
      _oc.get("primary") == 1 and _oc.get("version") == "2026.9.1",
      f"got primary={_oc.get('primary')} version={_oc.get('version')}")

# The same catalog, a payload carrying ONLY the superseded generation.
with _tf3.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh4:
    json.dump([_sup_rows[0]], _fh4)
_only = subprocess.run([sys.executable, str(ROOT / "bin" / "classify"), _fh4.name,
                        "--json", "--catalog", _fh2.name],
                       capture_output=True, text=True, check=True)
_oc_only = {f["id"]: f for f in json.loads(_only.stdout)["findings"]}.get("openclaw", {})
check("a machine matched only on an earlier release says so",
      _oc_only.get("only_superseded") is True, f"got {_oc_only.get('only_superseded')}")

_txt = subprocess.run([sys.executable, str(ROOT / "bin" / "classify"), _fh4.name,
                       "--catalog", _fh2.name], capture_output=True, text=True, check=True)
check("...and the human-readable output says it too",
      "has not updated" in _txt.stdout and "earlier release" in _txt.stdout,
      _txt.stdout.strip()[-120:])
check("an unsuperseded finding carries no label at all",
      "superseded" not in {k for f in json.loads(_out.stdout)["findings"]
                           if f["id"] != "openclaw" for k in f},
      "the key is omitted rather than emitted false, so its absence is not a claim")

# --- the collect job's merge, which used to be unreachable ------------------------
#
# This was ~45 lines of Python inside a YAML heredoc: check_workflows saw a string, no test
# could reach it, and it is the step that decides what the committed record says. Two bugs
# were sitting in it, neither observable anywhere but main after a full matrix run.
_mspec = _ilu.spec_from_loader("merge_observations",
    _ilm.SourceFileLoader("merge_observations", str(ROOT / "tools" / "merge_observations.py")))
_mo = _ilu.module_from_spec(_mspec)
_mspec.loader.exec_module(_mo)


def _artifact(root, scen, os_ver, recs):
    d = pathlib.Path(root) / f"observed-{scen}--{os_ver}"
    d.mkdir(parents=True)
    (d / "observed.json").write_text(json.dumps({"scenario": scen, "identifiers": recs}))


def _rec(value, os_ver, run="1"):
    return {"agent": "openclaw", "route": "npm", "value": value, "agent_version": "1.0",
            "platform": "darwin", "os": os_ver, "arch": "arm64", "run": run}


# THE HARNESS JOBS UPLOAD ONE ARTIFACT PER IMAGE, holding an observed-<scenario>--<label>/
# observed.json for every scenario that passed, so those documents sit one directory
# deeper than a matrix cell's. Both shapes must be read, or a whole image's evidence
# vanishes from the merge and from the reported list while the run looks green.
with _tf2.TemporaryDirectory() as _d:
    _art = pathlib.Path(_d) / "art"
    _artifact(_art, "zz-merge", "15.7.9", [_rec("openclaw", "15.7.9")])
    _artifact(_art / "observed-debian-12", "zz-nested", "debian-12", [_rec("openclaw", "debian-12")])
    _seen = _mo.seen_scenarios(_art)
check("a harness job's nested observed.json files are read beside the matrix cells'",
      _seen == {"zz-merge", "zz-nested"}, f"got {sorted(_seen)}")


with _tf2.TemporaryDirectory() as _d:
    _art, _scen = pathlib.Path(_d) / "art", pathlib.Path(_d) / "scen"
    (_scen / "zz-merge").mkdir(parents=True)
    _committed = _scen / "zz-merge" / "observed.json"

    # A committed file carrying one live record and one ARCHIVED record.
    _committed.write_text(json.dumps({
        "scenario": "zz-merge",
        "identifiers": [_rec("openclaw", "15.7.9")],
        "archived": [_rec("moltbot", "14.8.9")]}, indent=2))

    # Two runners upload, and macos-14's still carries the archived record: the shape every
    # upload had while record() copied other keys' records in, and the shape a job re-run
    # after the supersede still has.
    _artifact(_art, "zz-merge", "15.7.9", [_rec("openclaw", "15.7.9")])
    _artifact(_art, "zz-merge", "14.8.9", [_rec("openclaw", "15.7.9"), _rec("moltbot", "14.8.9")])

    _mo.merge(_art, _scen)
    _after = json.loads(_committed.read_text())

_live = {r["value"] for r in _after.get("identifiers", [])}
_arch = {r["value"] for r in _after.get("archived", [])}

check("the merge carries the archived list through",
      _arch == {"moltbot"},
      "it rebuilt the document from scratch, so an archive survived until the next main run")
check("...and does NOT resurrect an archived record from another runner's upload",
      "moltbot" not in _live,
      "an upload carrying the archived key, and the union handed it straight back to "
      "identifiers")
check("a live record still merges normally", _live == {"openclaw"}, f"got {sorted(_live)}")

# The 26.0 artifact sorts LAST and carries a stale copy of the 15.7.9 record, as uploads
# did while record() copied other keys in. The 15.7.9 runner's own record must win.
with _tf2.TemporaryDirectory() as _d:
    _art, _scen = pathlib.Path(_d) / "art", pathlib.Path(_d) / "scen"
    (_scen / "zz-merge").mkdir(parents=True)
    _committed = _scen / "zz-merge" / "observed.json"
    _committed.write_text(json.dumps({
        "scenario": "zz-merge", "identifiers": [_rec("openclaw", "15.7.9", run="100")]}))
    _artifact(_art, "zz-merge", "15.7.9", [_rec("openclaw", "15.7.9", run="200")])
    _artifact(_art, "zz-merge", "26.0", [_rec("openclaw", "15.7.9", run="100"),
                                         _rec("openclaw", "26.0", run="200")])
    _mo.merge(_art, _scen)
    _runs = {r["os"]: r["run"] for r in json.loads(_committed.read_text())["identifiers"]}

check("a runner's fresh record beats the stale copy in an upload that sorts after it",
      _runs == {"15.7.9": "200", "26.0": "200"},
      f"got {_runs}: the last artifact won every key, so the other runner's record froze")

# THE COMMITTED FILE IS THE BASE. collect re-merges onto the current main after a rejected
# push, and by then main may hold what this run's uploads do not: a key a later collect
# added, or a newer run of a key these uploads carry an older copy of -- another runner's
# record is the first shape, and the second is any parallel run that finished first.
# Built from uploads alone, the merge erased the first and regressed the second, and the
# only thing that had kept that from happening was the push being rejected.
with _tf2.TemporaryDirectory() as _d:
    _art, _scen = pathlib.Path(_d) / "art", pathlib.Path(_d) / "scen"
    (_scen / "zz-merge").mkdir(parents=True)
    _committed = _scen / "zz-merge" / "observed.json"
    _vm = dict(_rec("openclaw", "debian-12", run="250"), platform="linux", arch="x86_64")
    _committed.write_text(json.dumps({
        "scenario": "zz-merge",
        "identifiers": [_rec("openclaw", "15.7.9", run="300"), _vm]}))
    _artifact(_art, "zz-merge", "15.7.9", [_rec("openclaw", "15.7.9", run="200"),
                                           _rec("openclaw", "26.0", run="200")])
    _mo.merge(_art, _scen)
    _got = {(r["os"], r.get("run")) for r in json.loads(_committed.read_text())["identifiers"]}

check("a re-merge keeps a committed record the uploads never carried",
      ("debian-12", "250") in _got, f"got {sorted(_got, key=str)}: the other record was erased")
check("...and keeps the committed copy when it is the newer run",
      ("15.7.9", "300") in _got and ("15.7.9", "200") not in _got,
      f"got {sorted(_got, key=str)}: an older upload regressed a newer committed record")
check("...while still adding what the uploads bring",
      ("26.0", "200") in _got, f"got {sorted(_got, key=str)}")

# AN UPLOAD CARRYING A RECORD WITH NO RUN is the old shape, a copy of the committed file from
# before its runless records were deleted, and merging it put 22 of them back on main (run
# 41675520427). It is refused and said, and the upload's provable records still merge.
import contextlib as _ctx, io as _io
with _tf2.TemporaryDirectory() as _d:
    _art, _scen = pathlib.Path(_d) / "art", pathlib.Path(_d) / "scen"
    (_scen / "zz-merge").mkdir(parents=True)
    _committed = _scen / "zz-merge" / "observed.json"
    _committed.write_text(json.dumps({"scenario": "zz-merge", "identifiers": []}))
    _local = _rec("openclaw", "26.0"); del _local["run"]
    _artifact(_art, "zz-merge", "15.7.9", [_rec("openclaw", "15.7.9", run="200"), _local])
    _mout = _io.StringIO()
    with _ctx.redirect_stdout(_mout):
        _mo.merge(_art, _scen)
    _got = {(r["os"], r.get("run")) for r in json.loads(_committed.read_text())["identifiers"]}

check("an uploaded record naming no run is refused, not merged",
      ("26.0", None) not in _got, f"got {sorted(_got, key=str)}")
check("...and the refusal is said, naming the scenario",
      "::warning::zz-merge: refused 1" in _mout.getvalue(), f"printed {_mout.getvalue()!r}")
check("...while the same upload's provable record still merges",
      _got == {("15.7.9", "200")}, f"got {sorted(_got, key=str)}")

# --- the coverage shrink guard is scoped per (platform, os, arch) -----------------
#
# THIS TEST EXISTS BECAUSE I MISREAD THE GUARD AND BLAMED IT. A CI job refused to record
# with `lost aider state_dirs:~/.aider` against a committed file whose records were all
# `arch=aarch64`, on a runner reporting `x86_64` -- so the filtered set looked like it had
# to be empty and the guard looked wrong.
#
# It was right. A `pull_request` job checks out the MERGE of the branch into main, not the
# branch, and MAIN's copy of that file already carried x86_64 records from an earlier run
# on main. The guard filtered to x86_64, found them, and correctly reported that the run
# proved one fewer. What was wrong was the forensics: comparing against `git show
# <branch>:...` when CI never read that file.
#
# The semantics are asserted here rather than reasoned about, because reasoning about them
# is exactly what failed. Both directions, and the two-key file is the real shape that
# caused the confusion.
import contextlib as _ctx, io as _io, shutil as _sh

def _observed(*recs):
    return {"scenario": "zz-fixture",
            "identifiers": [{"agent": a, "route": r, "value": v,
                             "platform": "linux", "os": "24.04", "arch": ar}
                            for a, r, v, ar in recs]}

# A payload that proves aider's pypi route and NOTHING else -- no ~/.aider.
_pypi_only = [{"kind": "file", "id": "/home/dana/.local/share/uv/tools/aider-chat/",
               "ver": "", "loc": "/home/dana/.local/share/uv/tools/aider-chat/",
               "extra": "", "perms": ""}]

def _try_record(arch, committed, dest="beside", allow_shrink=False):
    """Run record() against a committed file, in a fake scenarios root.

    (exit code, stdout, the committed document after, the run's own record or None).
    `dest` is where --out points: "beside" the run, "tree" for the committed file, or None.
    """
    tmp = pathlib.Path(_tf2.mkdtemp())
    try:
        scen = tmp / "scenarios" / "zz-fixture"
        scen.mkdir(parents=True)
        (scen / "observed.json").write_text(json.dumps(committed))
        art = tmp / "art.json"
        art.write_text(json.dumps(_pypi_only))
        run = {"beside": tmp / "run" / "observed.json", "tree": scen / "observed.json",
               None: None}[dest]
        old_root, _st.SCENARIOS = _st.SCENARIOS, tmp / "scenarios"
        out, rc = _io.StringIO(), 0
        try:
            with _ctx.redirect_stdout(out):
                _st.record(str(art), str(scen), "24.04", arch, "linux", out=run,
                           allow_shrink=allow_shrink)
        except SystemExit as e:
            rc = e.code or 0
        finally:
            _st.SCENARIOS = old_root
        after = json.loads((scen / "observed.json").read_text())
        own = (json.loads(run.read_text())
               if dest == "beside" and run.exists() else None)
        return rc, out.getvalue(), after, own
    finally:
        _sh.rmtree(tmp, ignore_errors=True)

# The two-key file: the same identifiers proved on two architectures.
_two_key = _observed(
    ("aider", "pypi", "aider-chat", "aarch64"),
    ("aider", "state_dirs", "~/.aider", "aarch64"),
    ("aider", "pypi", "aider-chat", "x86_64"),
    ("aider", "state_dirs", "~/.aider", "x86_64"))

_rc, _out, _after, _own = _try_record("x86_64", _two_key)
check("a run proving less on ITS OWN key is refused",
      _rc == 1 and "aider state_dirs:~/.aider" in _out,
      f"rc={_rc} out={_out.strip()[:160]!r}")
check("...and the refusal names the key it compared, and the file's keys",
      "'x86_64'" in _out and "keys in the committed file" in _out and "aarch64" in _out,
      "naming only WHAT was lost, and not which key it was compared against, is what sent "
      "me looking for a bug in the guard")

_rc, _out, _after, _own = _try_record("riscv64", _two_key)
check("a run on a DIFFERENT key is not judged against the others",
      _rc == 0, f"rc={_rc} out={_out.strip()[:160]!r}")

# --- only collect adds to the committed record ------------------------------------
#
# record() wrote into test/scenarios/ in place, so every local pass dirtied a committed file
# and every CI upload carried a copy of every other runner's records. It writes beside the run
# now, and only tools/merge_observations.py adds to the committed file.
check("a plain record leaves the committed file exactly as it was",
      _after == _two_key, f"got {_after}")
check("...and writes this run's records, and only those, beside the run",
      _own is not None and _own["scenario"] == "zz-fixture"
      and {r["arch"] for r in _own["identifiers"]} == {"riscv64"}
      and "archived" not in _own,
      f"got {_own}")

_rc, _out, _after, _own = _try_record("riscv64", _two_key, dest="tree")
check("an --out inside test/scenarios/ is refused",
      isinstance(_rc, str) and "refusing --out" in _rc and _after == _two_key,
      f"rc={_rc!r}")
_rc, _out, _after, _own = _try_record("riscv64", _two_key, dest=None)
check("a plain record with no --out is refused rather than written somewhere",
      isinstance(_rc, str) and "--out" in _rc and _after == _two_key, f"rc={_rc!r}")

# --allow-shrink is the other maintainer mode beside --supersede: it takes the lost records
# out of the committed file and keeps nothing of them. Without it, an identifier removed
# from a scenario would leave the shrink guard refusing that scenario's CI job for good.
_rc, _out, _after, _own = _try_record("x86_64", _two_key, allow_shrink=True)
_left = {(r["value"], r["arch"]) for r in _after["identifiers"]}
check("--allow-shrink drops what this run lost, on its own key only",
      _rc == 0 and ("~/.aider", "x86_64") not in _left and ("~/.aider", "aarch64") in _left
      and ("aider-chat", "x86_64") in _left,
      f"rc={_rc} left={sorted(_left)}")
check("...and archives none of it", not _after.get("archived"), f"got {_after.get('archived')}")

# --- superseding MOVES the evidence; --allow-shrink destroys it -------------------
#
# The guard fires whenever a run proves less than the committed record, and until now the
# only way past it was to forget what was lost -- so the observation that proved an
# identifier was destroyed by the same step that kept the identifier, and a catalog entry
# retained "for the machines that still carry it" had nothing behind it but a comment.
#
# This is the transition, and it only ever runs on a real vendor rename, which may be
# months away. Driven synthetically so it is not first exercised on the day it matters.
def _supersede_run(committed, run_date="2026-11-30"):
    tmp = pathlib.Path(_tf2.mkdtemp())
    try:
        scen = tmp / "scenarios" / "zz-fixture"
        scen.mkdir(parents=True)
        (scen / "observed.json").write_text(json.dumps(committed))
        art = tmp / "art.json"
        art.write_text(json.dumps(_pypi_only))
        old_root, _st.SCENARIOS = _st.SCENARIOS, tmp / "scenarios"
        # The run's date comes from GitHub; a fixture's run 111 has none to give.
        old_date, _st._run_date = _st._run_date, lambda run: run_date
        out = _io.StringIO()
        try:
            with _ctx.redirect_stdout(out):
                _st.record(str(art), str(scen), "24.04", "aarch64", "linux",
                           run_id="222", supersede=True)
        finally:
            _st.SCENARIOS = old_root
            _st._run_date = old_date
        return out.getvalue(), json.loads((scen / "observed.json").read_text())
    finally:
        _sh.rmtree(tmp, ignore_errors=True)


_one_key = _observed(("aider", "pypi", "aider-chat", "aarch64"),
                     ("aider", "state_dirs", "~/.aider", "aarch64"))
# A cask's version shape: the comma is what split the first real supersede's record.
for _r in _one_key["identifiers"]:
    _r["run"], _r["agent_version"] = "111", "0.90,4f1c2a"
_sup_out, _sup_after = _supersede_run(_one_key)
_sup_live = {r["value"] for r in _sup_after.get("identifiers", [])}
_sup_arch = {r["value"] for r in _sup_after.get("archived", [])}

check("superseding moves the lost record into `archived`", _sup_arch == {"~/.aider"},
      f"got {sorted(_sup_arch)}")
check("...and drops it from the live identifiers", "~/.aider" not in _sup_live,
      "an archived record that is also live would be handed back by the next merge")
check("...while what the run DID prove stays live", _sup_live == {"aider-chat"},
      f"got {sorted(_sup_live)}")
check("the archived record keeps the run that proved it",
      all(r.get("run") == "111" for r in _sup_after.get("archived", [])),
      "validate_catalog cross-checks the catalog record against exactly this field")
# PARSED, NOT GREPPED: the block is pasted into YAML. A substring check passed while the
# printed record parsed to `last_version: 3.32.10` plus a stray key.
def _pasted(out):
    blk = _yaml3.safe_load("\n".join(l for l in out.splitlines()
                                     if l.startswith(("  superseded:", "    - "))))
    return (blk or {}).get("superseded", [{}])[0]


_sup_rec = _pasted(_sup_out)
check("it prints a catalog block that parses back to the archived record and its run's date",
      _sup_rec == {"route": "state_dirs", "value": "~/.aider", "last_version": "0.90,4f1c2a",
                   "last_proved": "2026-11-30", "by": "zz-fixture", "run": "111"},
      f"got {_sup_rec}")
_nodate_out, _ = _supersede_run(_one_key, run_date=None)
check("...and a run whose date cannot be read prints `?` and warns, never today's date",
      _pasted(_nodate_out).get("last_proved") == "?" and "WARNING" in _nodate_out,
      _nodate_out.strip()[-200:])
check("...and says the value stays on its route",
      "never moves it" in _sup_out,
      "supersession marks a value; moving it off its route would stop it matching")

# A run that proves everything says so rather than silently writing an empty archive.
_full = _observed(("aider", "pypi", "aider-chat", "aarch64"))
for _r in _full["identifiers"]:
    _r["run"], _r["agent_version"] = "111", "0.90"
_noop_out, _noop_after = _supersede_run(_full)
check("--supersede on a run that lost nothing archives nothing",
      not _noop_after.get("archived") and "nothing to supersede" in _noop_out,
      _noop_out.strip()[:120])

# --- the other half of a rename: what arrived unclaimed ---------------------------
#
# Three guards fire when an identifier stops appearing and NOTHING fired when a new one
# arrived -- though a rename does both, in one run, on one machine, in one payload. The
# successor was computed on every scenario by assert.sh and thrown away.
_scspec = _ilu.spec_from_loader("successor_candidates",
    _ilm.SourceFileLoader("successor_candidates",
                          str(ROOT / "tools" / "successor_candidates.py")))
_sc = _ilu.module_from_spec(_scspec)
_scspec.loader.exec_module(_sc)

_sc_rows = [
    {"kind": "app", "id": "com.vendor.brandnew", "ver": "2.0",
     "loc": "/Applications/BrandNew.app", "extra": "", "perms": ""},
    {"kind": "app", "id": "com.apple.Safari", "ver": "18.0",
     "loc": "/Applications/Safari.app", "extra": "", "perms": ""},
    {"kind": "npm", "id": "unrelated-pkg", "ver": "1.0", "loc": "/x",
     "extra": "", "perms": ""},
]
# A bare machine shows Safari and nothing a scenario installed.
_sc_base = [_sc_rows[1]]

_cands = _sc.candidates(_sc_rows, {"app"})
check("candidates are narrowed to the lost route's kind",
      {c["id"] for c in _cands} == {"com.vendor.brandnew", "com.apple.Safari"},
      f"got {sorted(c['id'] for c in _cands)}")
check("...so a row of another kind is not offered as a successor",
      "unrelated-pkg" not in {c["id"] for c in _cands})

_narrowed = _sc.candidates(_sc_rows, {"app"}, baseline_rows=_sc_base)
check("subtracting the baseline removes the runner's own furniture",
      {c["id"] for c in _narrowed} == {"com.vendor.brandnew"},
      f"got {sorted(c['id'] for c in _narrowed)}")

check("the kind is resolved from the route, not typed",
      _sc.kinds_for(_st.ROUTES, {"bundle_ids"}) == {"app"},
      "routes.yaml already says which kind a route arrives on")

# AN EMPTY LIST IS A FINDING, not a blank. An AppImage replacing a .deb leaves no package
# record at all, so a lost value with no successor means the route went away.
check("no candidate says the route went away rather than printing nothing",
      "not a rename" in _sc.render([], "deb_packages:something"),
      _sc.render([], "x"))
check("a candidate list says an unclaimed row is not this agent's row",
      "not the same as this agent" in _sc.render(_narrowed, "bundle_ids:old"))

# And the guard itself reports both halves.
_g_committed = {"scenario": "zz-fixture", "identifiers": [
    {"agent": "chatgpt-desktop", "route": "bundle_ids", "value": "com.openai.chat",
     "agent_version": "1.2026.160", "platform": "linux", "os": "24.04",
     "arch": "aarch64", "run": "111"}]}
_tmp = pathlib.Path(_tf2.mkdtemp())
try:
    _s = _tmp / "scenarios" / "zz-fixture"
    _s.mkdir(parents=True)
    (_s / "observed.json").write_text(json.dumps(_g_committed))
    _a = _tmp / "art.json"
    _a.write_text(json.dumps(_sc_rows))
    _old_root, _st.SCENARIOS = _st.SCENARIOS, _tmp / "scenarios"
    _gout = _io.StringIO()
    try:
        with _ctx.redirect_stdout(_gout):
            _st.record(str(_a), str(_s), "24.04", "aarch64", "linux", run_id="222",
                       out=_tmp / "run.json")
    except SystemExit:
        pass
    finally:
        _st.SCENARIOS = _old_root
    _gtext = _gout.getvalue()
finally:
    _sh.rmtree(_tmp, ignore_errors=True)

check("the shrink guard reports what arrived, not only what was lost",
      "com.vendor.brandnew" in _gtext and "Lost: bundle_ids:com.openai.chat" in _gtext,
      _gtext.strip()[-200:])
check("...and offers --supersede beside --allow-shrink",
      "--supersede" in _gtext and "--allow-shrink" in _gtext,
      "the two exits differ: one keeps the evidence, one destroys it")

# COVERAGE COUNTS ONLY WHAT COULD BE PUBLISHED AS PROOF. A record with no run id is a local
# --record, and counting it made an identifier covered that tools/export.py --strict refused.
_cov_key = ("aider", "pypi", "aider-chat")


def _cov_state(scenarios):
    old, _st.SCENARIOS = _st.SCENARIOS, scenarios
    try:
        data = _st.collect()
    finally:
        _st.SCENARIOS = old
    return next(i["state"] for a in data["agents"] if a["id"] == _cov_key[0]
                for i in a["identifiers"] if (i["route"], str(i["value"])) == _cov_key[1:])


_tmp = pathlib.Path(_tf2.mkdtemp())
try:
    _sh.copytree(_st.SCENARIOS, _tmp / "scenarios")
    _cov_before = _cov_state(_tmp / "scenarios")
    for _p in (_tmp / "scenarios").glob("*/observed.json"):
        _d = json.loads(_p.read_text())
        for _r in _d.get("identifiers", []):
            if (_r["agent"], _r["route"], str(_r["value"])) == _cov_key:
                _r.pop("run", None)
        _p.write_text(json.dumps(_d))
    _cov_after = _cov_state(_tmp / "scenarios")
finally:
    _sh.rmtree(_tmp, ignore_errors=True)
check("an identifier observed only without a run id is not covered by CI",
      _cov_before in _st.COVERED_STATES and _cov_after not in _st.COVERED_STATES,
      f"before {_cov_before}, after {_cov_after}")

# NOR WITHOUT A PLATFORM. Every runner records one; tools/observations.py used to fill a
# missing one in from the scenario's expected.json, which credited proof to whatever the
# scenario declares now. A record without it is not proof.
_tmp = pathlib.Path(_tf2.mkdtemp())
try:
    _sh.copytree(_st.SCENARIOS, _tmp / "scenarios")
    for _p in (_tmp / "scenarios").glob("*/observed.json"):
        _d = json.loads(_p.read_text())
        for _r in _d.get("identifiers", []):
            if (_r["agent"], _r["route"], str(_r["value"])) == _cov_key:
                _r.pop("platform", None)
        _p.write_text(json.dumps(_d))
    _cov_noplat = _cov_state(_tmp / "scenarios")
finally:
    _sh.rmtree(_tmp, ignore_errors=True)
check("an identifier observed only without a platform is not covered by CI",
      _cov_noplat not in _st.COVERED_STATES, f"state {_cov_noplat}")

# EACH PLATFORM AN AGENT LISTS IS PROVED BY A RECORD FROM IT. Take an agent proved on every
# platform it lists, at least two, and retag its records from one of them as another
# platform's: it is unproven there, by the record's own `platform` and not by what its
# scenario declares, and the gate names it.
_ag = next(a for a in _st.collect()["agents"] if len(a["platforms"]) > 1 and not a["unproven"])
_drop = _ag["platforms"][-1]
_tmp = pathlib.Path(_tf2.mkdtemp())
try:
    _sh.copytree(_st.SCENARIOS, _tmp / "scenarios")
    for _p in (_tmp / "scenarios").glob("*/observed.json"):
        _d = json.loads(_p.read_text())
        for r in _d.get("identifiers", []):
            if r["agent"] == _ag["id"] and r.get("platform") == _drop:
                r["platform"] = "plan9"
        _p.write_text(json.dumps(_d))
    old, _st.SCENARIOS = _st.SCENARIOS, _tmp / "scenarios"
    try:
        _data = _st.collect()
    finally:
        _st.SCENARIOS = old
finally:
    _sh.rmtree(_tmp, ignore_errors=True)
_after = next(a for a in _data["agents"] if a["id"] == _ag["id"])
_bad, _ = _st._unproven(_data, [])
check("an agent listed on a platform no record of its own proves fails the gate",
      [u["platform"] for u in _after["unproven"]] == [_drop]
      and any(b.startswith(f"{_ag['id']} is listed on {_drop} ") for b in _bad),
      f"{_ag['id']} retagged off {_drop}: unproven {_after['unproven']}")

# --- running containers and vendor labels ------------------------------------------
# The two routes added beside `images`, and the reason both exist: a tag is chosen by
# whoever ran `docker tag`, a label is written by the vendor, and a running container says
# something no other route in this repo can say about anything.
#
# Rows are shaped exactly as osquery/queries/containers.sql emits them, and every id below was
# read off a real daemon (Docker 28.4.0 / osquery 5.23.1, 2026-09-11) rather than invented.


def _container(image, command="", cid="c0ffee"):
    return {"kind": "container", "id": image, "ver": "", "loc": cid,
            "extra": command, "perms": ""}


def _ilabel(value, img="deadbeef"):
    return {"kind": "ilabel", "id": value, "ver": "", "loc": img,
            "extra": "org.opencontainers.image.source", "perms": ""}


r = classify_json([_container("ghcr.io/block/goose:latest", command="sleep 600")])
check("a running container from a catalogued image is found",
      {f["id"] for f in r["findings"]} == {"goose"},
      f"got {[f['id'] for f in r['findings']]}; the container route reads `images:` "
      f"through values_from, and an empty index here means that alias is broken")

# THE ALIAS IS THE LOAD-BEARING PART, so prove it reaches a value the agent declares only
# once. goose has no `container_images:` key of its own; if build_index stopped honouring
# values_from, this is the assertion that goes red.
r = classify_json([_container("ghcr.io/openhands/openhands:latest")])
check("...for every agent, not just the first one indexed",
      {f["id"] for f in r["findings"]} == {"openhands"},
      f"got {[f['id'] for f in r['findings']]}")

# MUST NOT MATCH, and it is the same near-miss 79-linux-image runs as a real container.
# A container route matching on a prefix would claim this, and every positive assertion
# above would still pass.
r = classify_json([_container("paulgauthier/aider-fork:latest")])
check("a near-miss image is NOT claimed through the container route",
      not r["findings"] and "paulgauthier/aider-fork:latest" in unmatched_ids(r),
      "exact on the normalised repository, and visibly declined rather than dropped")

# THE `ext` GUARD, for the two new kinds. A kind absent from catalog/routes.yaml falls off
# the end of classify()'s loop -- DROPPED, not unmatched, invisible even under
# --show-unmatched. That cost this repo months once, so each new kind gets the assertion.
r = classify_json([_container("postgres:15"), _ilabel("https://github.com/BerriAI/litellm")])
check("an unclaimed container row is UNMATCHED, not dropped",
      "postgres:15" in unmatched_ids(r), "the kind must be registered in routes.yaml")
check("an unclaimed label row is UNMATCHED, not dropped",
      "https://github.com/BerriAI/litellm" in unmatched_ids(r),
      "a gateway is not an agent, and its source URL must be visibly declined")

# AN MCP SERVER ROW IS NOT EVIDENCE, even when its name is an agent's identifier (SPEC.md 5.3).
# The first row is a control: the same value on the npm route does find the agent, so the
# MCP server row below it is declined rather than never looked at.
_mcp_server = {"kind": "mcp", "id": "@anthropic-ai/claude-code", "ver": "",
               "loc": "/Users/u/.cursor/mcp.json", "extra": '{"client":"cursor"}', "perms": ""}
r = classify_json([{"kind": "npm", "id": "@anthropic-ai/claude-code", "ver": "1.0.0",
                    "loc": "", "extra": "", "perms": ""}])
check("the control: that value on the npm route is Claude Code",
      [f["id"] for f in r["findings"]] == ["claude-code"], f"got {r['findings']}")
r = classify_json([_mcp_server])
check("an MCP server row named like an agent's identifier finds no agent",
      not r["findings"], f"got {[f['id'] for f in r['findings']]}")
check("an MCP server row is reported as an MCP server row, unchanged",
      r.get("mcp_server_rows") == [_mcp_server] and r.get("mcp_servers") == [],
      f"got {r.get('mcp_server_rows')}, {r.get('mcp_servers')}")
check("an MCP server row is neither unmatched nor dropped",
      not r.get("unmatched") and "dropped" not in r, f"got {r}")

# WITHOUT THE EXTENSION'S MARKER, THE TEXT SAYS NO CONFIGURATION WAS READ, with no server
# found as well: a machine whose servers are all configured remote ones read, without it,
# exactly as one with none.
_unread = classify_rows([])
check("no MCP server found and no configuration read: the text says so",
      "MCP servers: no client's configuration was read" in _unread,
      f"got: {_unread.strip().splitlines()[-1:]}")
# The matcher reads rows from any collector, so the line names no binding.
check("...in the spec's words, naming no binding",
      "SPEC.md 5.3" in _unread and "osquery" not in _unread,
      f"got: {_unread.strip().splitlines()[-1:]}")
_read = classify_rows([{"kind": "scan", "id": "mcp", "ver": str(int(_time.time())),
                        "loc": "", "extra": "ok", "perms": ""}])
check("...and once the MCP branch ran, it does not",
      "configuration was read" not in _read, f"got: {_read.strip().splitlines()[-1:]}")
# A MARKER IS NAMED FOR ITS SOURCE (SPEC.md 5.2), and only the osquery binding names it `mcp`.
# Rows from a binding that names it otherwise were reported as no configuration read, with
# the configured server listed below that line.
_named = classify_rows([_mcp_server, {"kind": "scan", "id": "client-config",
                                      "ver": str(int(_time.time())), "loc": "",
                                      "extra": "ok", "perms": ""}])
check("...nor when MCP server rows arrive under a marker named for another source",
      "configuration was read" not in _named and "MCP servers configured (1)" in _named,
      f"got: {_named.strip().splitlines()[-4:]}")

r = classify_json([_ilabel("https://github.com/OpenHands/OpenHands"),
                   _ilabel("https://github.com/block/goose")])
check("a vendor-set OCI source label identifies its agent",
      {f["id"] for f in r["findings"]} == {"openhands", "goose"},
      f"got {[f['id'] for f in r['findings']]}")

# THE LABEL TRAP, and it is why the query emits `source` and nothing else. Measured on
# sweagent/swe-agent, whose only labels are org.opencontainers.image.ref.name=ubuntu and
# version=22.04, both inherited from its base image. If anyone widens containers.sql to
# emit `title` or `ref.name`, these rows start arriving and must still claim nothing.
r = classify_json([_ilabel("ubuntu"), _ilabel("22.04"), _ilabel("wolfi-base")])
check("an inherited base-image label claims nothing",
      not r["findings"] and {"ubuntu", "22.04", "wolfi-base"} <= unmatched_ids(r),
      "a label route keyed on `title` would offer Ubuntu as an agent's identity")

# A container is a SECOND witness, not a replacement: the image row and the container row
# describe the same agent and must fold into one finding rather than two.
r = classify_json([{"kind": "image", "id": "ghcr.io/block/goose:latest", "ver": "",
                    "loc": "d85a724ee487", "extra": "455000000", "perms": ""},
                   _container("ghcr.io/block/goose:latest", command="sleep 600"),
                   _ilabel("https://github.com/block/goose")])
check("three routes agreeing produce ONE agent, with all three as evidence",
      [f["id"] for f in r["findings"]] == ["goose"]
      and {e["kind"] for e in r["findings"][0]["evidence"]}
      == {"image", "container", "ilabel"},
      f"got {r['findings']}")

# --- the agents read off ai_tools' leads, and the lookalike each one arrived with -------
# Every identifier here was produced by a real install on 2026-10-07, and so was every
# lookalike: they sat in the same payloads, and they are what a substring match, a guessed
# package name or a generic filename would claim.
_c, _u = _claims(_kind("vscodeext", "rooveterinaryinc.roo-cline", "saoudrizwan.claude-dev",
                       "anthropic.claude-code", "openai.chatgpt", "openai.codex-audio",
                       extra="vscode"))
check("a Cline fork's id is NOT Cline's (rooveterinaryinc.roo-cline)",
      _c.get("rooveterinaryinc.roo-cline") == "roo-code"
      and _c.get("saoudrizwan.claude-dev") == "cline",
      f"got {_c}")
check("each vendor's editor extension lands on its own CLI's entry",
      _c.get("anthropic.claude-code") == "claude-code"
      and _c.get("openai.chatgpt") == "codex-cli", f"got {_c}")
check("Codex's companion extension claims nothing (openai.codex-audio)",
      "openai.codex-audio" in _u, "it installs beside openai.chatgpt and acts on nothing")

_c, _u = _claims(_kind("file", "/home/dana/.local/bin/cursor-agent",
                       "/home/dana/.local/bin/agent", "/home/dana/.local/bin/kiro-cli",
                       "/home/dana/.local/bin/kiro-cli-chat",
                       "/home/dana/.grok/", "/home/dana/.opencode/"))
check("the curl installers' paths resolve to their agents",
      _c == {"/home/dana/.local/bin/cursor-agent": "cursor",
             "/home/dana/.local/bin/kiro-cli": "kiro-cli",
             "/home/dana/.grok/": "grok", "/home/dana/.opencode/": "opencode"},
      f"got {_c}")
check("kiro-cli-chat, written beside kiro-cli, is evidence rather than a value",
      "/home/dana/.local/bin/kiro-cli-chat" in _u, f"got {_c}")
check("Cursor's generic ~/.local/bin/agent link claims nothing",
      "/home/dana/.local/bin/agent" in _u,
      "Cursor CLI and the Grok Build TUI both write an `agent`; a name that generic identifies nobody")

_c, _u = _claims(_kind("app", "com.amazon.codewhisperer", "dev.kiro.desktop",
                       "com.amazon.inputmethod.codewhisperer",
                       "com.electron.goose", "com.electron.other"))
check("Kiro CLI and Kiro the IDE are told apart by their real bundle ids",
      _c.get("com.amazon.codewhisperer") == "kiro-cli"
      and _c.get("dev.kiro.desktop") == "kiro", f"got {_c}")
# Kiro CLI.app/Contents/Helpers/CodeWhispererInputMethod.app, read off the 2.37.1 dmg.
check("the input-method helper nested in Kiro CLI.app claims nothing",
      "com.amazon.inputmethod.codewhisperer" in _u, f"got {_c}")
check("Electron's default id shape claims only goose's whole id",
      _c.get("com.electron.goose") == "goose" and "com.electron.other" in _u,
      "com.electron.<name> is the packager's pattern; a prefix match would claim every app")

_c, _u = _claims(_kind("npm", "@kilocode/cli", "kilocode", "opencode-ai"))
check("npm's unscoped `kilocode` is NOT Kilo Code",
      _c.get("@kilocode/cli") == "kilo-code" and "kilocode" in _u, f"got {_c}")

# OPENAI'S TWO CHROME EXTENSIONS, read off their CRX manifests in CI: "ChatGPT" drives tabs,
# "ChatGPT search" only sets the search engine.
_c, _u = _claims(_kind("ext", "hehggadaopoacecdllhhajmbjkdcmajg",
                       "ejcfepkfckglbgocfkanmcdngdijcgld"))
check("the ChatGPT extension is a browser agent and ChatGPT search is not",
      _c == {"hehggadaopoacecdllhhajmbjkdcmajg": "chatgpt-extension"}
      and "ejcfepkfckglbgocfkanmcdngdijcgld" in _u, f"got {_c}")

# DEEPSEEK HARNESS is its scoped package alone: the bin `dsh`, the ~/.dsh its first run writes
# and its dependency @deepseek-ai/dsh-subprocess-local, which shares its prefix, claim nothing.
# npm -g nests that dependency, so only an install of its own would produce the row.
_c, _u = _claims(_kind("npm", "@deepseek-ai/dsh", "dsh", "@deepseek-ai/dsh-subprocess-local")
                 + _kind("file", "/home/dana/.dsh/"))
check("DeepSeek Harness is @deepseek-ai/dsh, and its namesakes are declined",
      _c == {"@deepseek-ai/dsh": "deepseek-harness"}
      and {"dsh", "@deepseek-ai/dsh-subprocess-local", "/home/dana/.dsh/"} <= set(_u),
      f"got {_c}")

_c, _u = _claims(_kind("jbplugin", "gemini", "plugin-amazonq", "github-copilot-intellij",
                       "Sourcegraph", "sourcegraph", "aws-toolkit-jetbrains-standalone"))
check("the JetBrains plugin directories resolve to their agents",
      _c == {"gemini": "gemini-code-assist", "plugin-amazonq": "amazon-q",
             "github-copilot-intellij": "copilot-cli", "Sourcegraph": "cody"}
      and "aws-toolkit-jetbrains-standalone" in _u, f"got {_c}")
check("...and matched with the vendor's case (`sourcegraph` is not Cody's directory)",
      "sourcegraph" in _u, "exact means exact; a case-folded route would claim it")

# THE TERMINAL AGENTS ADDED 2026-10-28 have unscoped npm namesakes from unrelated maintainers,
# each the row a looser match would claim: `amp` (a 2013 messaging protocol), `crush` (a
# MediaCrush client), `jules` (a JSON tool) and `qwen-code` (a 0.0.5 whose bin is gemini.js).
_c, _u = _claims(_kind("npm", "@ampcode/cli", "@sourcegraph/amp", "amp", "@charmland/crush",
                       "crush", "@google/jules", "jules", "@qwen-code/qwen-code", "qwen-code",
                       "@factory/cli", "droid", "@jetbrains/junie", "@jetbrains/junie-cli"))
check("the new terminal agents' npm names resolve to them, both names where a scope moved",
      _c == {"@ampcode/cli": "amp", "@sourcegraph/amp": "amp", "@charmland/crush": "crush",
             "@google/jules": "jules", "@qwen-code/qwen-code": "qwen-code",
             "@factory/cli": "factory-droid", "droid": "factory-droid",
             "@jetbrains/junie": "junie", "@jetbrains/junie-cli": "junie"}, f"got {_c}")
check("...and their unscoped namesakes claim nothing (amp, crush, jules, qwen-code)",
      {"amp", "crush", "jules", "qwen-code"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("file", "/root/.local/bin/junie", "/home/dana/.local/bin/vibe",
                       "/home/dana/.local/share/uv/tools/mistral-vibe/",
                       "/home/dana/.local/share/uv/tools/vibe/", "/home/dana/.vibe/",
                       "/home/dana/.qwen/", "/home/dana/.factory/", "/home/dana/.jules/"))
check("Vibe is its tool directory and ~/.vibe; the short `vibe` binary is not a value",
      _c.get("/home/dana/.local/share/uv/tools/mistral-vibe/") == "mistral-vibe"
      and _c.get("/home/dana/.vibe/") == "mistral-vibe"
      and {"/home/dana/.local/bin/vibe", "/home/dana/.local/share/uv/tools/vibe/"} <= set(_u),
      f"got {_c}")
check("the new state directories and Junie's shim resolve to their agents",
      _c.get("/root/.local/bin/junie") == "junie" and _c.get("/home/dana/.qwen/") == "qwen-code"
      and _c.get("/home/dana/.factory/") == "factory-droid"
      and _c.get("/home/dana/.jules/") == "jules", f"got {_c}")

# THE AGENTS ADDED 2026-10-29, and the unrelated names beside them. On npm: `kimi-code` (a
# wrapper that runs Claude Code against Kimi), `kimi` (a state machine), `kimi-cli` (a
# front-end generator), `codebuddy` and `codebuddy-code` (a "Hello, World!"), `letta` (a
# promisify helper), Letta's TypeScript SDK, and `antigravity`, `antigravity-cli` and `agy`
# (placeholders). On PyPI: `kimi` (a tutoring library), `codebuddy` (a Stack Overflow search)
# and Letta's Python SDK. An SDK is a library an agent is built with, not the agent.
_c, _u = _claims(_kind("npm", "@moonshot-ai/kimi-code", "kimi-code", "kimi", "kimi-cli",
                       "@tencent-ai/codebuddy-code", "codebuddy", "codebuddy-code",
                       "@qoder-ai/qodercli", "@letta-ai/letta-code", "letta",
                       "@letta-ai/letta-client", "antigravity", "antigravity-cli", "agy"))
check("the 2026-10-29 agents' npm names resolve to them",
      _c == {"@moonshot-ai/kimi-code": "kimi-code",
             "@tencent-ai/codebuddy-code": "codebuddy",
             "@qoder-ai/qodercli": "qoder", "@letta-ai/letta-code": "letta"}, f"got {_c}")
check("...and their unscoped namesakes and Letta's SDK claim nothing",
      {"kimi-code", "kimi", "kimi-cli", "codebuddy", "codebuddy-code", "letta",
       "@letta-ai/letta-client", "antigravity", "antigravity-cli", "agy"} <= set(_u),
      f"got {_c}")
_c, _u = _claims(_kind("brew", "kimi-code", "letta-code", "antigravity-cli"))
check("the Homebrew tokens resolve to their agents",
      _c == {"kimi-code": "kimi-code", "letta-code": "letta",
             "antigravity-cli": "antigravity"}, f"got {_c}")
_c, _u = _claims(_kind("file", "/home/dana/.local/bin/agy", "/home/dana/.local/bin/agy-old",
                       "/home/dana/.kimi-code/", "/home/dana/.kimi/", "/home/dana/.codebuddy/",
                       "/home/dana/.local/share/uv/tools/kimi-cli/",
                       "/home/dana/.local/bin/qodercli", "/home/dana/.local/bin/qoder",
                       "/home/dana/.qoder/", "/home/dana/.local/bin/kimi",
                       "/home/dana/.local/share/uv/tools/kimi/",
                       "/home/dana/.local/share/uv/tools/codebuddy/",
                       "/home/dana/.local/share/uv/tools/letta/", "/home/dana/.letta/",
                       "/home/dana/.local/share/uv/tools/letta-client/"))
check("the installers' paths, the state directories and the Kimi and Letta tool directories "
      "resolve to their agents",
      _c == {"/home/dana/.local/bin/agy": "antigravity", "/home/dana/.kimi-code/": "kimi-code",
             "/home/dana/.kimi/": "kimi-code", "/home/dana/.codebuddy/": "codebuddy",
             "/home/dana/.local/share/uv/tools/kimi-cli/": "kimi-code",
             "/home/dana/.local/bin/qodercli": "qoder", "/home/dana/.qoder/": "qoder",
             "/home/dana/.local/share/uv/tools/letta/": "letta", "/home/dana/.letta/": "letta"},
      f"got {_c}")
# ~/.local/bin/kimi is what both Kimi generations name their command, and uv writes it for
# kimi-cli.
check("...while agy-old, the generic `kimi` and `qoder`, PyPI's unrelated `kimi` and "
      "`codebuddy`, and Letta's Python SDK claim nothing",
      {"/home/dana/.local/bin/agy-old", "/home/dana/.local/bin/qoder",
       "/home/dana/.local/bin/kimi", "/home/dana/.local/share/uv/tools/kimi/",
       "/home/dana/.local/share/uv/tools/codebuddy/",
       "/home/dana/.local/share/uv/tools/letta-client/"} <= set(_u),
      f"got {_c}")
# KIMI DESKTOP, the app that carries Kimi Work, added 2026-12-21. Its installer app and its
# share extension extend its bundle id; Homebrew's `kimis` is someone else's; Kimi Code keeps
# `kimi-code` and ~/.kimi; and ~/.kimi-webbridge, which the app's WebBridge writes, is not a
# value. Each route in its own call, because _claims keys by id.
_c, _u = _claims(_kind("app", "com.moonshot.kimichat", "com.moonshot.kimichat.installer",
                       "com.moonshot.kimichat.share"))
check("Kimi Desktop resolves by its bundle id, and its installer and share extension do not",
      _c == {"com.moonshot.kimichat": "kimi-desktop"}
      and {"com.moonshot.kimichat.installer", "com.moonshot.kimichat.share"} <= set(_u),
      f"got {_c}, unmatched {_u}")
_c, _u = _claims(_kind("brew", "kimi", "kimi-code", "kimis"))
check("Homebrew's `kimi` cask is Kimi Desktop, `kimi-code` stays Kimi Code, `kimis` neither",
      _c == {"kimi": "kimi-desktop", "kimi-code": "kimi-code"} and "kimis" in _u,
      f"got {_c}, unmatched {_u}")
_c, _u = _claims(_kind("file", "/Users/dana/.kimi-work/", "C:\\Users\\dana\\.kimi-work\\",
                       "C:\\Users\\dana\\.kimi\\", "C:\\Users\\dana\\.kimi-webbridge\\"))
check("~/.kimi-work resolves to Kimi Desktop on macOS and Windows, ~/.kimi stays Kimi Code",
      _c == {"/Users/dana/.kimi-work/": "kimi-desktop",
             "C:\\Users\\dana\\.kimi-work\\": "kimi-desktop",
             "C:\\Users\\dana\\.kimi\\": "kimi-code"}, f"got {_c}")
check("...and ~/.kimi-webbridge claims nothing",
      "C:\\Users\\dana\\.kimi-webbridge\\" in _u, f"got {_c}, unmatched {_u}")
_c, _u = _claims(_kind("proc", "C:\\Users\\dana\\AppData\\Local\\Programs\\Kimi\\Kimi.exe",
                       "C:\\Users\\dana\\AppData\\Local\\Programs\\Kimi Code\\Kimi Code.exe"))
check("a running Kimi.exe under Programs\\Kimi is Kimi Desktop, and Programs\\Kimi Code is not",
      _c == {"C:\\Users\\dana\\AppData\\Local\\Programs\\Kimi\\Kimi.exe": "kimi-desktop"},
      f"got {_c}, unmatched {_u}")
import uuid as _uuid_kimi
_kd = next(a for a in _cat["agents"] if a["id"] == "kimi-desktop")
check("Kimi's key is electron-builder's UUIDv5 of its appId, com.moonshot.kimichat",
      _kd["uninstall_keys"] == [str(_uuid_kimi.uuid5(
          _uuid_kimi.UUID("50e065bc-3134-11e6-9bab-38c9862bdaf3"), "com.moonshot.kimichat"))],
      f"got {_kd['uninstall_keys']}")
# Letta's two repositories, and Docker Hub's neatlyhealth/letta, a fork of the server under
# someone else's name: the route compares whole repository names, so it is declined. The
# 2024 repository names only the server, so it lands on the server's own entry.
_c, _u = _claims([*_kind("image", "letta/letta:latest", "lettaai/letta:0.5.1",
                         "neatlyhealth/letta:latest"),
                  _ilabel("https://github.com/letta-ai/letta-code")])
check("Letta's images and its OCI source label resolve to it, and the server's to the server",
      _c == {"letta/letta:latest": "letta", "lettaai/letta:0.5.1": "letta-server",
             "https://github.com/letta-ai/letta-code": "letta"}, f"got {_c}")
check("...while a fork's repository claims nothing",
      "neatlyhealth/letta:latest" in _u, f"got {_c}")
# THE AGENTS HERDR RUNS, added 2026-11-02. Each has a namesake a looser match would claim:
# Pi's own package beside its fork's, npm placeholders and unrelated unscoped names, the
# renamed Windsurf cask beside Devin CLI's, and the two curl-installer leftovers that are
# evidence rather than values.
_c, _u = _claims(_kind("npm", "@oh-my-pi/pi-coding-agent", "@earendil-works/pi-coding-agent",
                       "omp", "oh-my-pi", "devin", "devin-cli", "mastracode", "command-code"))
check("Oh My Pi and Pi are told apart by package, though one forks the other",
      _c.get("@oh-my-pi/pi-coding-agent") == "oh-my-pi"
      and _c.get("@earendil-works/pi-coding-agent") == "pi", f"got {_c}")
check("...and the herdr agents' npm names resolve to them",
      _c.get("devin") == "devin-cli" and _c.get("mastracode") == "mastracode"
      and _c.get("command-code") == "command-code", f"got {_c}")
check("npm's `omp`, `oh-my-pi` and `devin-cli` claim nothing",
      {"omp", "oh-my-pi", "devin-cli"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("brew", "devin-cli", "devin-desktop", "maki"))
check("Devin CLI's cask is not Windsurf's devin-desktop",
      _c == {"devin-cli": "devin-cli", "devin-desktop": "windsurf", "maki": "maki"}, f"got {_c}")
_c, _u = _claims(_kind("file", "/home/dana/.local/bin/devin", "/home/dana/.local/bin/maki",
                       "/home/dana/.local/bin/prime-agent", "/home/dana/.local/bin/omp",
                       "/home/dana/.omp/", "/home/dana/.prime/", "/home/dana/.commandcode/",
                       "/home/dana/.local/bin/cmd", "/home/dana/.local/bin/devinx"))
check("the curl installers' paths and the state directories resolve to their agents",
      _c == {"/home/dana/.local/bin/devin": "devin-cli", "/home/dana/.local/bin/maki": "maki",
             "/home/dana/.local/bin/prime-agent": "prime-agent",
             "/home/dana/.omp/": "oh-my-pi", "/home/dana/.commandcode/": "command-code"},
      f"got {_c}")
check("~/.local/bin/omp, ~/.prime and Command Code's `cmd` are evidence, not values",
      {"/home/dana/.local/bin/omp", "/home/dana/.prime/", "/home/dana/.local/bin/cmd"} <= set(_u),
      "three letters, a vendor directory shared with Prime Intellect's other CLI, and a "
      "command name every shell user knows")

# THE 2026-11-23 DISCOVERY PASS, read off probe runs 45238894100 and 45468880057. Momentic's
# curl installer writes ~/.local/bin/qa, two letters that name no product, so only npm's `qa`
# is a value; npm's `octomind` is someone else's package; Codewhale's `codew` alias is a hard
# link its installers write beside it, evidence rather than a value; and `deepseek-tui` is
# Codewhale's name from before its rename, on npm and in its tap, which DeepSeek's own
# harness must not be read as.
_c, _u = _claims(_kind("npm", "qa", "codewhale", "deepseek-tui", "@deepseek-ai/dsh", "octomind",
                       "deepseek", "@momentic/qa-linux-x64"))
check("npm's `qa`, `codewhale` and `deepseek-tui` resolve to their agents, and dsh to its own",
      _c == {"qa": "momentic-qa", "codewhale": "codewhale", "deepseek-tui": "codewhale",
             "@deepseek-ai/dsh": "deepseek-harness"}, f"got {_c}")
check("...and npm's `octomind`, a bare `deepseek` and Mo's platform package claim nothing",
      {"octomind", "deepseek", "@momentic/qa-linux-x64"} <= set(_u), f"got {_c}")
# A `proc` row's id is the package a process runs from, so npm's values name it running too.
# `qa-runner` is a name `qa` prefixes.
_c, _u = _claims(_kind("proc", "qa", "codewhale", "qa-runner"))
check("a process running from npm's `qa` or `codewhale` is that agent running",
      _c == {"qa": "momentic-qa", "codewhale": "codewhale"}, f"got {_c}")
check("...and one from a package `qa` prefixes claims nothing", "qa-runner" in _u, f"got {_c}")
_c, _u = _claims(_kind("brew", "codewhale", "deepseek-tui", "octomind", "craft-agents",
                       "craft", "codew", "deepseek"))
check("the Homebrew tokens resolve to their agents, the tap's old formula to Codewhale",
      _c == {"codewhale": "codewhale", "deepseek-tui": "codewhale", "octomind": "octomind",
             "craft-agents": "craft-agents"}, f"got {_c}")
check("...and `craft`, `codew` and a bare `deepseek` claim nothing",
      {"craft", "codew", "deepseek"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("app", "com.lukilabs.craft-agent", "com.lukilabs.craft-agent.helper",
                       "com.lukilabs.craft"))
check("Craft Agents is its bundle id",
      _c == {"com.lukilabs.craft-agent": "craft-agents"}, f"got {_c}")
check("...and an id it prefixes, and one that prefixes it, claim nothing",
      {"com.lukilabs.craft-agent.helper", "com.lukilabs.craft"} <= set(_u), f"got {_c}")
# ~/.craft is a directory Craft Agents' name extends, and ~/.deepseek the one Codewhale's CLI
# from before the rename names for its key, which no install produced.
_c, _u = _claims(_kind("file", "/home/dana/.local/bin/codewhale", "/home/dana/.local/bin/codew",
                       "/home/dana/.codewhale/", "/home/dana/.local/bin/octomind",
                       "/home/dana/.local/bin/qa", "/home/dana/.local/bin/craft-agents",
                       "/home/dana/.craft-agent/", "/home/dana/.craft/",
                       "/home/dana/.deepseek/"))
check("the curl installers' paths and state directories resolve to their agents",
      _c == {"/home/dana/.local/bin/codewhale": "codewhale", "/home/dana/.codewhale/": "codewhale",
             "/home/dana/.local/bin/octomind": "octomind",
             "/home/dana/.local/bin/craft-agents": "craft-agents",
             "/home/dana/.craft-agent/": "craft-agents"}, f"got {_c}")
check("~/.local/bin/qa, `codew`, ~/.craft and ~/.deepseek are evidence, not values",
      {"/home/dana/.local/bin/qa", "/home/dana/.local/bin/codew", "/home/dana/.craft/",
       "/home/dana/.deepseek/"} <= set(_u), f"got {_c}")
# WINDOWS. The lookalikes are the same file name under another directory, a file renamed
# aside beside one, and the executable Craft Agents' installer writes, which no value names.
_W = "C:\\Users\\dana\\AppData\\Local\\"
_c, _u = _claims(_kind("file", _W + "Craft Agents\\bin\\craft-agents.cmd",
                       _W + "Craft\\bin\\craft-agents.cmd",
                       _W + "octomind\\bin\\octomind.exe", _W + "octomind\\bin\\octomind.exe.old",
                       _W + "Programs\\CodeWhale\\Uninstall.exe",
                       _W + "Programs\\CodeWhale\\Uninstall.exe.old",
                       _W + "Programs\\CodeWhale Beta\\Uninstall.exe",
                       _W + "Programs\\@craft-agentelectron\\Craft Agents.exe",
                       "C:\\Users\\dana\\.craft-agent\\", "C:\\Users\\dana\\.codewhale\\"))
check("the Windows installers' launchers, uninstaller and state directories resolve to their agents",
      _c == {_W + "Craft Agents\\bin\\craft-agents.cmd": "craft-agents",
             _W + "octomind\\bin\\octomind.exe": "octomind",
             _W + "Programs\\CodeWhale\\Uninstall.exe": "codewhale",
             "C:\\Users\\dana\\.craft-agent\\": "craft-agents",
             "C:\\Users\\dana\\.codewhale\\": "codewhale"}, f"got {_c}")
check("...and the same file names under other directories, or renamed aside, claim nothing",
      {_W + "Craft\\bin\\craft-agents.cmd", _W + "octomind\\bin\\octomind.exe.old",
       _W + "Programs\\CodeWhale\\Uninstall.exe.old",
       _W + "Programs\\CodeWhale Beta\\Uninstall.exe",
       _W + "Programs\\@craft-agentelectron\\Craft Agents.exe"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("uninstall", "61dc82ee-e3b9-557b-98c4-20b9178a0f78", "CodeWhale",
                       "HunterBown.CodeWhale_Microsoft.Winget.Source_8wekyb3d8bbwe",
                       "Craft Agents 0.16.0", "CodeWhale 0.10.4", "HunterBown.CodeWhale"))
check("Craft Agents' key, and the keys Codewhale's setup and winget write, resolve to them",
      _c == {"61dc82ee-e3b9-557b-98c4-20b9178a0f78": "craft-agents", "CodeWhale": "codewhale",
             "HunterBown.CodeWhale_Microsoft.Winget.Source_8wekyb3d8bbwe": "codewhale"},
      f"got {_c}")
check("...and a display name with its version, or winget's id without its source, claims nothing",
      {"Craft Agents 0.16.0", "CodeWhale 0.10.4", "HunterBown.CodeWhale"} <= set(_u), f"got {_c}")
# Antigravity's CLI on Windows: install.ps1's agy.exe and winget's key. The lookalikes are the
# installer's staging copy, a renamed binary, winget's generic Links alias, and the key's
# display name and bare package id.
_c, _u = _claims([*_kind("file", _W + "agy\\bin\\agy.exe", _W + "agy\\bin\\agy-old.exe",
                         _W + "antigravity\\staging\\agy.exe",
                         _W + "Microsoft\\WinGet\\Links\\agy.exe"),
                  *_kind("uninstall", "Google.AntigravityCLI_Microsoft.Winget.Source_8wekyb3d8bbwe",
                         "Google.AntigravityCLI", "Antigravity CLI 1.5.20")])
check("install.ps1's agy.exe and winget's key for the Antigravity CLI resolve to antigravity",
      _c == {_W + "agy\\bin\\agy.exe": "antigravity",
             "Google.AntigravityCLI_Microsoft.Winget.Source_8wekyb3d8bbwe": "antigravity"},
      f"got {_c}")
check("...while a renamed or staged agy.exe, winget's alias, the bare id and the display name "
      "claim nothing",
      {_W + "agy\\bin\\agy-old.exe", _W + "antigravity\\staging\\agy.exe",
       _W + "Microsoft\\WinGet\\Links\\agy.exe", "Google.AntigravityCLI",
       "Antigravity CLI 1.5.20"} <= set(_u), f"got {_c}")
# ...and through mise: the tool directory under its registry name or its alias, on either
# home root. The lookalikes are a name either one starts, the bare binary name the desktop
# editions' launcher shares, another backend's spelling, and the shims, links to mise itself.
_M = "/.local/share/mise/"
_c, _u = _claims(_kind("file", "/home/dana" + _M + "installs/antigravity-cli/",
                       "/Users/dana" + _M + "installs/agy/",
                       "/home/dana" + _M + "installs/antigravity-cli-nightly/",
                       "/home/dana" + _M + "installs/agy-tools/",
                       "/home/dana" + _M + "installs/antigravity/",
                       "/home/dana" + _M + "installs/aqua-google-antigravity-antigravity-cli/",
                       "/home/dana" + _M + "shims/agy", "/home/dana" + _M + "shims/antigravity"))
check("mise's antigravity-cli and agy tool directories resolve to antigravity",
      _c == {"/home/dana" + _M + "installs/antigravity-cli/": "antigravity",
             "/Users/dana" + _M + "installs/agy/": "antigravity"}, f"got {_c}")
check("...while a longer name, the bare binary name, another backend's spelling and the "
      "shims claim nothing",
      {"/home/dana" + _M + "installs/antigravity-cli-nightly/",
       "/home/dana" + _M + "installs/agy-tools/", "/home/dana" + _M + "installs/antigravity/",
       "/home/dana" + _M + "installs/aqua-google-antigravity-antigravity-cli/",
       "/home/dana" + _M + "shims/agy", "/home/dana" + _M + "shims/antigravity"} <= set(_u),
      f"got {_c}")
# Both of Codewhale's repositories and each one's own `source` label, and Octomind's, which
# sets no label. The lookalikes are a local build's bare name and repositories a value prefixes.
_c, _u = _claims([*_kind("image", "ghcr.io/codewhale-hq/codewhale:latest",
                         "ghcr.io/hmbown/codewhale:v0.10.0", "ghcr.io/muvon/octomind:latest",
                         "codewhale:latest", "ghcr.io/hmbown/codewhale-dev:latest",
                         "ghcr.io/muvon/octomind-tap:latest"),
                  _ilabel("https://github.com/codewhale-hq/Codewhale"),
                  _ilabel("https://github.com/Hmbown/Codewhale"),
                  _ilabel("https://github.com/muvon/octomind")])
check("Codewhale's two repositories and their labels, and Octomind's image, resolve to them",
      _c == {"ghcr.io/codewhale-hq/codewhale:latest": "codewhale",
             "ghcr.io/hmbown/codewhale:v0.10.0": "codewhale",
             "ghcr.io/muvon/octomind:latest": "octomind",
             "https://github.com/codewhale-hq/Codewhale": "codewhale",
             "https://github.com/Hmbown/Codewhale": "codewhale"}, f"got {_c}")
check("...while a local build, repositories a value prefixes and Octomind's repository URL "
      "claim nothing",
      {"codewhale:latest", "ghcr.io/hmbown/codewhale-dev:latest",
       "ghcr.io/muvon/octomind-tap:latest", "https://github.com/muvon/octomind"} <= set(_u),
      f"got {_c}")

# THE 2026-11-30 DISCOVERY PASS, read off probe runs 46485669897 and 46487616191. Vibe
# Desktop's cask sits beside the CLI's formula and keeps Le Chat's bundle id; winget's keys
# carry the package and its source, and the ACP package's id extends the CLI's. Pinvou's
# values carry its generation, `3`, which the bare name and its binary's name do not.
_c, _u = _claims(_kind("brew", "mistral-vibe-app", "mistral-vibe", "mistral", "vibe",
                       "mistral-vibe-app-beta"))
check("Vibe Desktop's cask and the CLI's formula both resolve to Mistral Vibe",
      _c == {"mistral-vibe-app": "mistral-vibe", "mistral-vibe": "mistral-vibe"}, f"got {_c}")
check("...and `mistral`, `vibe` and a token the cask's prefixes claim nothing",
      {"mistral", "vibe", "mistral-vibe-app-beta"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("app", "ai.mistral.lechat.desktop", "ai.mistral.lechat",
                       "ai.mistral.lechat.desktop.helper", "com.pinvou.pinvou3",
                       "com.pinvou.pinvou", "com.pinvou.pinvou3.helper"))
check("Vibe Desktop and Pinvou Agent are their bundle ids",
      _c == {"ai.mistral.lechat.desktop": "mistral-vibe", "com.pinvou.pinvou3": "pinvou-agent"},
      f"got {_c}")
check("...and ids they prefix, or that prefix them, claim nothing",
      {"ai.mistral.lechat", "ai.mistral.lechat.desktop.helper", "com.pinvou.pinvou",
       "com.pinvou.pinvou3.helper"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("uninstall", "102a3a1f-fbe2-52e4-bb21-8e6b977cc08e",
                       "MistralAI.MistralVibe_Microsoft.Winget.Source_8wekyb3d8bbwe",
                       "MistralAI.MistralVibe.ACP_Microsoft.Winget.Source_8wekyb3d8bbwe",
                       "pinvou3", "MistralAI.MistralVibe", "Vibe 1.6.0", "pinvou", "pinvou3 1.0.2"))
check("Vibe Desktop's key, winget's two Mistral Vibe keys and Pinvou's key resolve to them",
      _c == {"102a3a1f-fbe2-52e4-bb21-8e6b977cc08e": "mistral-vibe",
             "MistralAI.MistralVibe_Microsoft.Winget.Source_8wekyb3d8bbwe": "mistral-vibe",
             "MistralAI.MistralVibe.ACP_Microsoft.Winget.Source_8wekyb3d8bbwe": "mistral-vibe",
             "pinvou3": "pinvou-agent"}, f"got {_c}")
check("...and winget's id without its source, a display name and a bare `pinvou` claim nothing",
      {"MistralAI.MistralVibe", "Vibe 1.6.0", "pinvou", "pinvou3 1.0.2"} <= set(_u), f"got {_c}")
import uuid as _uuid_mv
_mv = next(a for a in _cat["agents"] if a["id"] == "mistral-vibe")
check("Vibe Desktop's GUID key is electron-builder's UUIDv5 of the bundle id Mistral Vibe lists",
      {k for k in _mv["uninstall_keys"] if "_" not in k and "." not in k} == {
          str(_uuid_mv.uuid5(_uuid_mv.UUID("50e065bc-3134-11e6-9bab-38c9862bdaf3"), b))
          for b in _mv["bundle_ids"]}, f"got {_mv['uninstall_keys']}")
_c, _u = _claims(_kind("deb", "pinvou3", "pinvou", "pinvou3-tauri")
                 + _kind("desktop", "pinvou3.desktop", "pinvou3-tauri.desktop", "pinvou.desktop"))
check("Pinvou's package and .desktop entry resolve to it",
      _c == {"pinvou3": "pinvou-agent", "pinvou3.desktop": "pinvou-agent"}, f"got {_c}")
check("...and its binary's name, or the bare name, claim nothing on either route",
      {"pinvou", "pinvou3-tauri", "pinvou3-tauri.desktop", "pinvou.desktop"} <= set(_u),
      f"got {_c}")
_c, _u = _claims(_kind("file", "/home/dana/.pinvou3/", "C:\\Users\\dana\\.pinvou3\\",
                       "/home/dana/.pinvou/", "/home/dana/.vibe/", "C:\\Users\\dana\\.vibe\\",
                       "/home/dana/.local/share/com.pinvou.pinvou3/"))
check("~/.pinvou3 and ~/.vibe resolve to their agents on Linux and Windows",
      _c == {"/home/dana/.pinvou3/": "pinvou-agent", "C:\\Users\\dana\\.pinvou3\\": "pinvou-agent",
             "/home/dana/.vibe/": "mistral-vibe", "C:\\Users\\dana\\.vibe\\": "mistral-vibe"},
      f"got {_c}")
check("...and ~/.pinvou and Pinvou's Tauri data directory are evidence, not values",
      {"/home/dana/.pinvou/", "/home/dana/.local/share/com.pinvou.pinvou3/"} <= set(_u),
      f"got {_c}")

# REASONIX AND MINIMAX CODE, the pass of 2026-12-07. Reasonix's Studio names itself three ways:
# the package, the .desktop entry its Electron binary is named for, and the bare product name,
# which only the first two claim. MiniMax Code ships as `mcode`, a name npm gives to someone
# else's package, beside MiniMax's mmx-cli, a tool an agent calls.
_c, _u = _claims(_kind("npm", "reasonix", "dsnix", "@reasonix/cli-linux-x64", "@minimax-ai/code",
                       "mmx-cli", "mcode", "@hmbown/minimax-cli")
                 + _kind("desktop", "reasonix-studio-electron.desktop", "reasonix.desktop",
                         "reasonix-studio.desktop"))
check("Reasonix's npm name, Studio's .desktop entry and MiniMax Code's npm name resolve",
      _c == {"reasonix": "reasonix", "reasonix-studio-electron.desktop": "reasonix",
             "@minimax-ai/code": "minimax-code"}, f"got {_c}")
check("...and the alias, a nested platform binary, mmx-cli, npm's `mcode`, a third party's "
      "MiniMax CLI, and the bare and package names as .desktop entries claim nothing",
      {"dsnix", "@reasonix/cli-linux-x64", "mmx-cli", "mcode", "@hmbown/minimax-cli",
       "reasonix.desktop", "reasonix-studio.desktop"} <= set(_u),
      f"got {_c}, unmatched {_u}")
# One call per package route: _claims keys by id, and npm, deb and rpm share these names, so
# rows of two routes in one call would let a match on one stand in for the other.
for _k in ("deb", "rpm"):
    _c, _u = _claims(_kind(_k, "reasonix-studio", "reasonix", "reasonix-studio-electron"))
    check(f"Studio's {_k} package resolves to Reasonix, and the bare and binary names do not",
          _c == {"reasonix-studio": "reasonix"}
          and {"reasonix", "reasonix-studio-electron"} <= set(_u),
          f"got {_c}, unmatched {_u}")
# C:\Users\dana\.minimax-code\ is what install.ps1 left when it failed while unpacking (135's
# known_gaps).
_c, _u = _claims(_kind("file", "/home/dana/.reasonix/", "C:\\Users\\dana\\.reasonix\\",
                       "/home/dana/.minimax-code/", "C:\\Users\\dana\\.minimax-code\\",
                       "/home/dana/.minimax-code-install-logs/",
                       "/home/dana/.minimax/", "/home/dana/.reasonix-studio/"))
check("~/.reasonix and ~/.minimax-code resolve to their agents on Linux and Windows",
      _c == {"/home/dana/.reasonix/": "reasonix", "C:\\Users\\dana\\.reasonix\\": "reasonix",
             "/home/dana/.minimax-code/": "minimax-code",
             "C:\\Users\\dana\\.minimax-code\\": "minimax-code"}, f"got {_c}")
check("...and the installer's log directory and MiniMax's unwritten data directory do not",
      {"/home/dana/.minimax-code-install-logs/", "/home/dana/.minimax/",
       "/home/dana/.reasonix-studio/"} <= set(_u), f"got {_c}")
import uuid as _uuid_rx
_rx = next(a for a in _cat["agents"] if a["id"] == "reasonix")
check("Reasonix Studio's key is electron-builder's UUIDv5 of its appId, io.reasonix.studio",
      _rx["uninstall_keys"] == [str(_uuid_rx.uuid5(
          _uuid_rx.UUID("50e065bc-3134-11e6-9bab-38c9862bdaf3"), "io.reasonix.studio"))],
      f"got {_rx['uninstall_keys']}")

# DECEPTICON AND RUFLO, added 2026-12-09. npm's `decepticon` is another publisher's 2015
# package; the PyPI package's own commands sit beside the installer's launcher in
# ~/.local/bin and must not be read as it; Ruflo's dependency @claude-flow/cli is not
# its package.
_c, _u = _claims(_kind("file", "/home/dana/.local/bin/decepticon", "/home/dana/.decepticon/",
                       "C:\\Users\\dana\\.decepticon\\", "/home/dana/.local/bin/decepticon-cli",
                       "/home/dana/.local/share/uv/tools/decepticon/"))
check("Decepticon's launcher, its home and its uv tool directory resolve to it",
      _c == {"/home/dana/.local/bin/decepticon": "decepticon",
             "/home/dana/.decepticon/": "decepticon",
             "C:\\Users\\dana\\.decepticon\\": "decepticon",
             "/home/dana/.local/share/uv/tools/decepticon/": "decepticon"}, f"got {_c}")
check("...and the PyPI package's decepticon-cli is evidence, not a value",
      "/home/dana/.local/bin/decepticon-cli" in _u, f"got {_c}")
_c, _u = _claims(_kind("npm", "ruflo", "claude-flow", "@claude-flow/cli", "decepticon"))
check("Ruflo's two npm names resolve to it",
      _c == {"ruflo": "ruflo", "claude-flow": "ruflo"}, f"got {_c}")
check("...and its dependency and npm's unrelated `decepticon` claim nothing",
      {"@claude-flow/cli", "decepticon"} <= set(_u), f"got {_c}")

# MANUS AND ATLAS, read off CI run 40914014884. Atlas is not an agent (the considered block
# in catalog.yaml) and shares ChatGPT's com.openai. namespace, and each app's helpers extend
# its id, so exact means Atlas, its helper and Manus's helper claim nothing.
_c, _u = _claims(_kind("app", "com.openai.atlas", "com.openai.chat", "com.openai.codex",
                       "com.openai.atlas.update-helper", "im.manus.desktop",
                       "im.manus.desktop.computer-use"))
check("ChatGPT and Manus are told apart by their bundle ids",
      _c == {"com.openai.chat": "chatgpt-desktop", "com.openai.codex": "chatgpt-desktop",
             "im.manus.desktop": "manus"}, f"got {_c}")
check("...and Atlas, and an id one of them prefixes, claim nothing",
      {"com.openai.atlas", "com.openai.atlas.update-helper",
       "im.manus.desktop.computer-use"} <= set(_u), f"got {_c}")

# OPERA NEON, read off probe run 42675163069, and its bundled helper's id off run 44776625750.
# Opera's other browsers share its namespace and its installer extends the name. Neon's
# Uninstall key carries its version. The Windows lookalikes are the directories Opera and
# Opera GX would take beside Neon's under ~\AppData\Local\Programs; neither is installed in
# a scenario.
_c, _u = _claims(_kind("app", "com.operasoftware.OperaNeon", "com.operasoftware.Opera",
                       "com.operasoftware.OperaGX", "com.operasoftware.OperaAir",
                       "com.operasoftware.Installer.OperaNeon",
                       "com.operasoftware.Opera.helper"))
check("Opera Neon is its bundle id",
      _c == {"com.operasoftware.OperaNeon": "opera-neon"}, f"got {_c}")
check("...and Opera, Opera GX, Opera Air, Neon's installer and its helper claim nothing",
      {"com.operasoftware.Opera", "com.operasoftware.OperaGX", "com.operasoftware.OperaAir",
       "com.operasoftware.Installer.OperaNeon",
       "com.operasoftware.Opera.helper"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("proc",
                       r"C:\Users\dana\AppData\Local\Programs\Opera Neon\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera Neon\139.0.6053.39\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera GX\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera Neon Beta\opera.exe"))
check("a running Opera Neon is found from its launcher and its versioned build",
      _c == {r"C:\Users\dana\AppData\Local\Programs\Opera Neon\opera.exe": "opera-neon",
             r"C:\Users\dana\AppData\Local\Programs\Opera Neon\139.0.6053.39\opera.exe":
             "opera-neon"}, f"got {_c}")
check("...while Opera, Opera GX and a directory Neon's name prefixes claim nothing",
      {r"C:\Users\dana\AppData\Local\Programs\Opera\opera.exe",
       r"C:\Users\dana\AppData\Local\Programs\Opera GX\opera.exe",
       r"C:\Users\dana\AppData\Local\Programs\Opera Neon Beta\opera.exe"} <= set(_u),
      f"got {_c}")
_c, _u = _claims(_kind("file",
                       r"C:\Users\dana\AppData\Local\Programs\Opera Neon\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera GX\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera Neon Beta\opera.exe",
                       r"C:\Users\dana\AppData\Local\Programs\Opera Neon\opera.exe.old"))
check("an idle Opera Neon is found by the launcher its installer writes",
      _c == {r"C:\Users\dana\AppData\Local\Programs\Opera Neon\opera.exe": "opera-neon"},
      f"got {_c}")
check("...while Opera's and Opera GX's launchers, and names Neon's prefix, claim nothing",
      {r"C:\Users\dana\AppData\Local\Programs\Opera\opera.exe",
       r"C:\Users\dana\AppData\Local\Programs\Opera GX\opera.exe",
       r"C:\Users\dana\AppData\Local\Programs\Opera Neon Beta\opera.exe",
       r"C:\Users\dana\AppData\Local\Programs\Opera Neon\opera.exe.old"} <= set(_u),
      f"got {_c}")
_c, _u = _claims(_kind("uninstall", "Opera Neon 139.0.6053.39",
                       extra="Opera Neon Stable 139.0.6053.39"))
check("Neon's versioned Uninstall key is declined, not dropped",
      not _c and "Opera Neon 139.0.6053.39" in _u, f"got {_c}, unmatched {_u}")

# GROK BOT, read off probe run 43928980619. Anysphere builds it and Grok Build (formerly
# Cursor), and the Grok name is on those two and the Grok Build TUI, so each keeps its own values. `sand` is the name the deb and
# the rpm Provide and nothing installed; the Windows DisplayName and the updater carry no value.
_c, _u = _claims(_kind("app", "com.anysphere.sand", "com.anysphere.sand.helper",
                       "com.todesktop.230313mzl4w4u92")
                 + _kind("deb", "grok-bot", "sand", "grok", "cursor")
                 + _kind("desktop", "grok-bot.desktop", "cursor.desktop", "grok.desktop")
                 + _kind("uninstall", "8db316bb-b3e2-5dd2-9554-ecccb62be362", "Grok Bot 1.1.0")
                 + _kind("proc", "C:\\Users\\dana\\AppData\\Local\\Programs\\Grok Bot\\Grok Bot.exe",
                         "C:\\Users\\dana\\AppData\\Local\\sand-updater\\installer.exe",
                         "C:\\Users\\dana\\AppData\\Local\\Programs\\cursor\\Cursor.exe")
                 + _kind("file", "/home/dana/.grok/"))
check("Grok Bot, Grok Build and the Grok Build TUI are told apart on every route",
      _c == {"com.anysphere.sand": "grok-bot", "com.todesktop.230313mzl4w4u92": "cursor",
             "grok-bot": "grok-bot", "cursor": "cursor", "grok-bot.desktop": "grok-bot",
             "cursor.desktop": "cursor", "8db316bb-b3e2-5dd2-9554-ecccb62be362": "grok-bot",
             "C:\\Users\\dana\\AppData\\Local\\Programs\\Grok Bot\\Grok Bot.exe": "grok-bot",
             "C:\\Users\\dana\\AppData\\Local\\Programs\\cursor\\Cursor.exe": "cursor",
             "/home/dana/.grok/": "grok"}, f"got {_c}")
check("...and its helper id, `sand`, a bare `grok`, its versioned name and its updater claim nothing",
      {"com.anysphere.sand.helper", "sand", "grok", "grok.desktop", "Grok Bot 1.1.0",
       "C:\\Users\\dana\\AppData\\Local\\sand-updater\\installer.exe"} <= set(_u), f"got {_c}")
# The rpm's and the cask's rows carry the deb's ids, and _claims keys by id, so each is asked
# on its own.
_c, _u = _claims(_kind("rpm", "grok-bot", "sand", "cursor"))
check("...and its rpm is its own, while an rpm named `sand` claims nothing",
      _c == {"grok-bot": "grok-bot", "cursor": "cursor"} and "sand" in _u, f"got {_c}")
_c, _u = _claims(_kind("brew", "grok-bot", "sand", "cursor"))
check("...and so is its cask",
      _c == {"grok-bot": "grok-bot", "cursor": "cursor"} and "sand" in _u, f"got {_c}")
# GROK BUILD'S CASK IS `grok-build-app`, renamed from `cursor` on 2026-12-01, one suffix from
# `grok-build`, the Grok Build TUI's cask; homebrew-core's `grok` is a regex tool.
_c, _u = _claims(_kind("brew", "grok-build-app", "grok-build", "grok"))
check("the desktop app's cask, renamed from `cursor`, is the cursor entry's",
      _c.get("grok-build-app") == "cursor", f"got {_c}")
check("...while the TUI's grok-build cask is not, and homebrew-core's grok claims nothing",
      _c.get("grok-build") != "cursor" and "grok" in _u, f"got {_c}, unmatched {_u}")
# THE UNINSTALL KEY IS DERIVED, NOT ONE RELEASE'S NUMBER: electron-builder's NSIS installer
# writes UUIDv5(its fixed namespace, appId), and the appId is the bundle id macOS reports. The
# key moves only when the bundle id does. Each key against ANY bundle id listed, because a
# superseded bundle id stays on its route beside the new one.
import uuid as _uuid
for _eb in ("grok-bot", "craft-agents", "capy"):
    _gb = next(a for a in _cat["agents"] if a["id"] == _eb)
    check(f"{_eb}'s Uninstall key is electron-builder's UUIDv5 of a bundle id it lists",
          set(_gb["uninstall_keys"]) <= {
              str(_uuid.uuid5(_uuid.UUID("50e065bc-3134-11e6-9bab-38c9862bdaf3"), b))
              for b in _gb["bundle_ids"]}, f"got {_gb['uninstall_keys']}")

# THE 2026-12-09 PASS: OpenWorker, Capy, Dew and the Qoder IDE, read off probe runs
# 48375103651 and 48376146950. Each value resolves to its entry; an id it prefixes, another
# vendor's id of the same shape, a display name and the tap cask left out claim nothing.
_c, _u = _claims(_kind("app", "com.openworker.desktop", "ai.capy.desktop",
                       "com.dewbrowser.macos", "com.qoder.app", "com.qodercn.app",
                       "ai.capy.desktop.helper", "com.qoder.app.helper", "com.openworker",
                       "com.dewbrowser"))
check("OpenWorker's, Capy's, Dew's and both Qoder editions' bundle ids resolve to them",
      _c == {"com.openworker.desktop": "openworker", "ai.capy.desktop": "capy",
             "com.dewbrowser.macos": "dew", "com.qoder.app": "qoder",
             "com.qodercn.app": "qoder"}, f"got {_c}")
check("...and an id one of them prefixes, or that prefixes one, claims nothing",
      {"ai.capy.desktop.helper", "com.qoder.app.helper", "com.openworker",
       "com.dewbrowser"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("brew", "openworker", "capy", "qoder", "qoder-cn", "dew", "capybara"))
check("the casks openworker, capy, qoder and qoder-cn resolve; the tap's dew is not a value",
      _c == {"openworker": "openworker", "capy": "capy", "qoder": "qoder",
             "qoder-cn": "qoder"} and {"dew", "capybara"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("uninstall", "OpenWorker", "d89e4b24-4483-56ca-99a8-66fce4abd5aa",
                       "{943D6004-554E-4B49-A1D5-52F999A1B3C9}_is1",
                       "{5D8EA147-6C69-472E-B958-C37C7EFE95A2}_is1",
                       "Capy 0.11.1", "Qoder IDE (User)", "Scrapybara.Capy",
                       "AndrewNg.OpenWorker"))
check("OpenWorker's, Capy's and both Qoder IDE keys resolve to them",
      _c == {"OpenWorker": "openworker", "d89e4b24-4483-56ca-99a8-66fce4abd5aa": "capy",
             "{943D6004-554E-4B49-A1D5-52F999A1B3C9}_is1": "qoder",
             "{5D8EA147-6C69-472E-B958-C37C7EFE95A2}_is1": "qoder"}, f"got {_c}")
check("...and a display name or a bare winget id claims nothing",
      {"Capy 0.11.1", "Qoder IDE (User)", "Scrapybara.Capy", "AndrewNg.OpenWorker"}
      <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("deb", "capy", "capybara")
                 + _kind("desktop", "capy.desktop", "capybara.desktop"))
check("Capy's package and .desktop entry resolve to it, and capybara's claim nothing",
      _c == {"capy": "capy", "capy.desktop": "capy"}
      and {"capybara", "capybara.desktop"} <= set(_u), f"got {_c}")
_c, _u = _claims(_kind("file", "/home/dana/.capy/", "C:\\Users\\dana\\.capy\\",
                       "C:\\Users\\dana\\.qoder-cn\\", "/home/dana/.capybara/",
                       "C:\\Users\\dana\\OpenWorker\\"))
check("~/.capy and ~/.qoder-cn resolve to Capy and Qoder",
      _c == {"/home/dana/.capy/": "capy", "C:\\Users\\dana\\.capy\\": "capy",
             "C:\\Users\\dana\\.qoder-cn\\": "qoder"}, f"got {_c}")
check("...and ~/.capybara and OpenWorker's workspace folder are evidence, not values",
      {"/home/dana/.capybara/", "C:\\Users\\dana\\OpenWorker\\"} <= set(_u), f"got {_c}")

# HARK, read off probe run 48349117558. The macOS id carries a `.mac` suffix, so the bare
# com.harklabs.hark is not it. The Windows key is the product's name, matched exactly; the
# install directory is not Programs\Hark. npm's and PyPI's `hark` are other people's.
_c, _u = _claims(_kind("app", "com.harklabs.hark.mac", "com.harklabs.hark")
                 + _kind("uninstall", "Hark", "Hark 0.1.12", "Harken")
                 + _kind("proc", "C:\\Users\\dana\\AppData\\Local\\Hark\\hark-desktop.exe",
                         "C:\\Users\\dana\\AppData\\Local\\Programs\\Hark\\Hark.exe",
                         "C:\\Users\\dana\\AppData\\Local\\Harken\\harken.exe")
                 + _kind("npm", "hark") + _kind("pip", "hark"))
check("Hark is its bundle id, its Uninstall key and a process under ~\\AppData\\Local\\Hark",
      _c == {"com.harklabs.hark.mac": "hark", "Hark": "hark",
             "C:\\Users\\dana\\AppData\\Local\\Hark\\hark-desktop.exe": "hark"}, f"got {_c}")
check("...while the bare id, a versioned or longer key, a neighbouring directory and npm's and "
      "PyPI's `hark` claim nothing",
      {"com.harklabs.hark", "Hark 0.1.12", "Harken", "hark",
       "C:\\Users\\dana\\AppData\\Local\\Programs\\Hark\\Hark.exe",
       "C:\\Users\\dana\\AppData\\Local\\Harken\\harken.exe"} <= set(_u)
      and "hark" not in _c,  # both registry rows are id `hark`, so one unmatched hides the other
      f"got {_c}, unmatched {_u}")

# META'S TWO MUSE PRODUCTS, read off real installs on 2026-10-19 and told apart by route: a
# bundle id for the desktop agent, a ~/.local/bin launcher for the coding agent. The launcher
# fetches the binary beside it under a versioned name, and the launcher alone finds it.
_c, _u = _claims(_kind("file", "/Users/dana/.local/bin/muse",
                       "/home/dana/.local/bin/muse-bin-1.4.10-R6427.1",
                       "/home/dana/.local/bin/amuse", "/home/dana/.muse/",
                       "/home/dana/.local/bin/musescore",
                       "/home/dana/.local/bin/museum"))
check("Muse Code is its launcher; the versioned binary beside it is evidence, not a value",
      _c.get("/Users/dana/.local/bin/muse") == "muse-code"
      and "/home/dana/.local/bin/muse-bin-1.4.10-R6427.1" in _u, f"got {_c}")
check("the anchor is the front: `amuse` claims nothing, and ~/.muse is not a value",
      "/home/dana/.local/bin/amuse" in _u and "/home/dana/.muse/" in _u,
      "~/.muse appears on first run, which no scenario does, so it stays evidence")
# `binaries` names the path itself, so a MuseScore alias is not Muse Code.
check("...and neither a `musescore` alias nor a tool named `museum` is claimed",
      {"/home/dana/.local/bin/musescore", "/home/dana/.local/bin/museum"} <= set(_u),
      f"got {_c}")
_c, _u = _claims(_kind("app", "com.meta.endo", "org.sparkle-project.Sparkle.Updater"))
check("Muse for Mac is its bundle id and not the coding agent",
      _c == {"com.meta.endo": "muse-desktop"}, f"got {_c}")
check("the updater bundled inside it claims nothing",
      "org.sparkle-project.Sparkle.Updater" in _u,
      "Sparkle ships inside Muse.app; a nested bundle is not a second agent")

# WARP, KILO AND OPEN WEBUI, from uber/ADR's catalog. Warp is one entry for its app and its
# Agent CLI; the lookalikes are a longer name beside each path value and ~/.warp, which is not
# one (catalog/catalog.yaml says why). Arc is declined, and Dia, from Arc's vendor, is not.
_c, _u = _claims(_kind("file", "/home/dana/.local/bin/warp", "/Users/dana/.local/bin/warp",
                       "C:\\Users\\dana\\AppData\\Local\\Warp\\bin\\warp.cmd",
                       "C:\\Users\\dana\\AppData\\Local\\warp\\bin\\warp.cmd",
                       "/home/dana/.kilo/", "C:\\Users\\dana\\.kilo\\",
                       "/home/dana/.local/share/uv/tools/open-webui/",
                       "C:\\Users\\dana\\AppData\\Roaming\\uv\\tools\\open-webui\\",
                       "/home/dana/.warp/", "/home/dana/.kilo-dev/",
                       "/home/dana/.local/bin/warp-cli", "/home/dana/.local/bin/warp-terminal",
                       "C:\\Users\\dana\\AppData\\Local\\Warp\\bin\\warp-preview.cmd",
                       "/home/dana/.local/share/uv/tools/open-webui-pipelines/"))
check("Warp's launchers, Kilo's installer directory and Open WebUI's tool dir resolve",
      _c == {"/home/dana/.local/bin/warp": "warp", "/Users/dana/.local/bin/warp": "warp",
             "C:\\Users\\dana\\AppData\\Local\\Warp\\bin\\warp.cmd": "warp",
             "C:\\Users\\dana\\AppData\\Local\\warp\\bin\\warp.cmd": "warp",
             "/home/dana/.kilo/": "kilo-code", "C:\\Users\\dana\\.kilo\\": "kilo-code",
             "/home/dana/.local/share/uv/tools/open-webui/": "open-webui",
             "C:\\Users\\dana\\AppData\\Roaming\\uv\\tools\\open-webui\\": "open-webui"},
      f"got {_c}")
check("...and ~/.warp and a longer name beside each claim nothing",
      {"/home/dana/.warp/", "/home/dana/.kilo-dev/", "/home/dana/.local/bin/warp-cli",
       "/home/dana/.local/bin/warp-terminal",
       "C:\\Users\\dana\\AppData\\Local\\Warp\\bin\\warp-preview.cmd",
       "/home/dana/.local/share/uv/tools/open-webui-pipelines/"} <= set(_u), f"got {_u}")
_c, _u = _claims(_kind("brew", "warp", "warp-agent-cli", "kilo", "open-webui", "kilo-code"))
check("Warp's two casks, Kilo's tap formula and Open WebUI's cask resolve; `kilo-code` does not",
      _c == {"warp": "warp", "warp-agent-cli": "warp", "kilo": "kilo-code",
             "open-webui": "open-webui"} and "kilo-code" in _u, f"got {_c}")
_c, _u = _claims(_kind("app", "dev.warp.Warp-Stable", "com.openwebui.desktop",
                       "company.thebrowser.Browser", "company.thebrowser.dia"))
check("the Warp and Open WebUI apps resolve, Arc claims nothing, and Dia is still Dia",
      _c == {"dev.warp.Warp-Stable": "warp", "com.openwebui.desktop": "open-webui",
             "company.thebrowser.dia": "dia"}
      and "company.thebrowser.Browser" in _u, f"got {_c}")
_c, _u = _claims(_kind("uninstall", "warp-agent-cli-stable_is1", "warp-terminal-stable_is1",
                       "9ff447fd-c978-5e9a-bd5b-350e7a68afc0"))
check("Warp's two Inno Setup keys and Open WebUI Desktop's key resolve",
      _c == {"warp-agent-cli-stable_is1": "warp", "warp-terminal-stable_is1": "warp",
             "9ff447fd-c978-5e9a-bd5b-350e7a68afc0": "open-webui"}, f"got {_c}")
_c, _u = _claims(_kind("deb", "warp-terminal", "open-webui", "warp"))
check("Warp's and Open WebUI Desktop's Linux packages resolve; a bare `warp` does not",
      _c == {"warp-terminal": "warp", "open-webui": "open-webui"} and "warp" in _u,
      f"got {_c}")

# --- an extension's provenance is read from `extra`, after the browser ---------------
_cspec = _ilu.spec_from_loader("classify",
    _ilm.SourceFileLoader("classify", str(ROOT / "bin" / "classify")))
_cl = _ilu.module_from_spec(_cspec)
_cspec.loader.exec_module(_cl)


def _x(extra, kind="ext"):
    return {"kind": kind, "id": "x", "extra": extra}


check("provenance reads `unreferenced` after the browser",
      _cl.provenance(_x("chrome,unreferenced")) == "unreferenced")
check("...and `sideloaded:` with its hash",
      _cl.provenance(_x("brave,sideloaded:ab12")) == "sideloaded:ab12")
check("...only whole: a token that merely begins with `unreferenced` is not one",
      _cl.provenance(_x("chrome,unreferenced-extra")) == "")
check("...never the browser itself, and nothing from an empty or missing `extra`",
      _cl.provenance(_x("chrome")) == "" and _cl.provenance(_x("")) == ""
      and _cl.provenance({"kind": "ext"}) == "")
check("...and only on an ext row",
      _cl.provenance(_x("x,unreferenced", kind="container")) == "")

# That PROVENANCE names exactly the tokens the osquery binding's browser.sql emits is checked
# in osquery/test/lint.sh: the binding reads the matcher, and not the other way round.

_ext = {"kind": "ext", "id": "fcoeoabgfenejglbffodgkkbkcdhcgfn", "ver": "1.0.94",
        "loc": "/Users/x/Library/Application Support/Google/Chrome/Default",
        "extra": "chrome,unreferenced", "perms": "tabs"}
with _tf2.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh5:
    json.dump([_ext], _fh5)
_ptxt = subprocess.run([sys.executable, str(ROOT / "bin" / "classify"), _fh5.name],
                       capture_output=True, text=True, check=True).stdout
check("the text report marks an unreferenced extension on its row",
      "fcoeoabgfenejglbffodgkkbkcdhcgfn  1.0.94   <- unreferenced" in _ptxt, _ptxt)

# --- a value under a route that borrows another's is never read ----------------------
_reg = _vc.load_routes()
_bre = _vc.borrowed_route_errors
check("validate_catalog refuses a value listed under a `values_from` route",
      any("bundle_ids" in e for e in _bre("probe", {"running_apps": ["com.x"]}, _reg)),
      str(_bre("probe", {"running_apps": ["com.x"]}, _reg)))
check("...and passes the same value under the route it borrows from",
      _bre("probe", {"bundle_ids": ["com.x"]}, _reg) == [])
check("...and refuses the key empty too: present, it says the route is declared here",
      any("bundle_ids" in e for e in _bre("probe", {"running_apps": []}, _reg)))

# --- the registry, made true: each rule refuses its case and passes its control -------
_rve = _vc.route_value_errors
check("validate_catalog refuses a bare string where a list belongs, which iterates by letter",
      any("non-empty list" in e for e in _rve("probe", {"npm": "openclaw"}, _reg)))
check("...and an empty list, a route that claims nothing",
      any("non-empty list" in e for e in _rve("probe", {"npm": []}, _reg)))
check("...and passes a list of strings", _rve("probe", {"npm": ["openclaw"]}, _reg) == [])
check("a retired route may carry no values",
      any("retired" in e for e in _rve("probe", {"ports": ["18789"]}, _reg)))
_ie = _vc.image_errors
check("an images value must be written as the matcher normalises it",
      any("normalises" in e for e in _ie("probe", {"images": ["docker.io/paulgauthier/aider"]},
                                         _cl.image_repo, ["images"])))
check("...and the normalised form passes",
      _ie("probe", {"images": ["paulgauthier/aider"]}, _cl.image_repo, ["images"]) == [])
_oe = _vc.overlap_errors
check("a home-prefix value that claims another agent's path is refused",
      bool(_oe([{"id": "a", "binaries": ["~/.local/bin/kiro"]},
                {"id": "b", "binaries": ["~/.local/bin/kiro/x"]}], _reg)))
check("...but not a sibling name, which home-prefix does not claim",
      _oe([{"id": "a", "binaries": ["~/.local/bin/kiro"]},
           {"id": "b", "binaries": ["~/.local/bin/kiro-cli"]}], _reg) == [])
_pe = _vc.path_errors
check("a `~/` value written with `\\` is refused, and one without `~/` too",
      len(_pe("a", {"state_dirs": ["~/.agent\\sub", ".agent"]}, ["state_dirs"])) == 2
      and _pe("a", {"state_dirs": ["~/.agent/sub"]}, ["state_dirs"]) == [])
check("a launchd prefix covering another agent's label is refused",
      bool(_oe([{"id": "a", "launchd_prefixes": ["ai."]},
                {"id": "b", "launchd_prefixes": ["ai.openclaw."]}], _reg)))
check("...and within one agent it is allowed",
      _oe([{"id": "a", "launchd_prefixes": ["ai.", "ai.openclaw."]}], _reg) == [])
check("an exact value equal to another agent's on a different route of the same kind is refused",
      bool(_oe([{"id": "a", "bundle_ids": ["com.example.agent"]},
                {"id": "b", "npm": ["com.example.agent"]}], _reg)))
check("...and distinct exact values on those routes pass",
      _oe([{"id": "a", "bundle_ids": ["com.example.agent"]},
           {"id": "b", "npm": ["example-agent"]}], _reg) == [])
# COMPARED AS THE INDEX KEYS THEM: build_index files both of each pair under one key, and the
# later entry takes it.
check("two spellings of one PyPI name on two entries are refused",
      bool(_oe([{"id": "a", "uv": ["acme-mcp"]}, {"id": "b", "uv": ["acme.mcp"]}], _reg)))
check("...and two tags of one image repository",
      bool(_oe([{"id": "a", "images": ["ghcr.io/acme/tool:1"]},
                {"id": "b", "images": ["ghcr.io/acme/tool:2"]}], _reg)))
check("...while two PyPI names that differ after normalising pass",
      _oe([{"id": "a", "uv": ["acme-mcp"]}, {"id": "b", "uv": ["acme-mcp-two"]}], _reg) == [])
check("a path that claims another agent's pipx or uv directory is refused",
      bool(_oe([{"id": "a", "binaries": ["~/.local/share/uv/"]},
                {"id": "b", "pypi": ["agent-chat"]}], _reg)))
_lse = _vc.live_superseded_errors
check("a superseded value a run still observes is refused: it is current",
      bool(_lse("a", {"superseded": [{"route": "npm", "value": "x"}]},
                {("a", "npm", "x"): {"21-cli-agents-homebrew"}})))
check("...and one no run observes passes",
      _lse("a", {"superseded": [{"route": "npm", "value": "x"}]}, {}) == [])
_ve = _vc.version_errors
check("the catalog version must equal bin/classify's",
      bool(_ve({"version": 1}, 2)) and _ve({"version": 2}, 2) == [])
_vr = _vc.validate_registry
check("a route with no binding is refused: nothing would collect its rows",
      any("no binding" in e for e in _vr({"platforms": ["darwin"], "routes": {
          "x": {"platform": "darwin", "kind": "app", "match": "exact"}}})))
check("...and a binding missing a field",
      any("exactly" in e for e in _vr({"platforms": ["darwin"], "routes": {
          "x": {"platform": "darwin", "kind": "app", "match": "exact",
                "osquery": {"table": "apps"}}}})))
check("the real registry binds every route", _vr(_reg) == [], str(_vr(_reg)))
for _flag in ("live", "retired"):
    check(f"`{_flag}` must be a boolean: the string 'false' is true when read",
          any(f".{_flag} must be true or false" in e for e in _vr({"platforms": ["darwin"], "routes": {
              "x": {"platform": "darwin", "kind": "proc", "match": "exact", _flag: "false",
                    "osquery": {"table": "processes", "min_osquery": "5.10.0"}}}})))
_ce = _vc.classification_errors
check("a classification is a name AND a definition: a bare name is refused",
      bool(_ce({"classifications": ["Coding agent"]})))
check("...and one declared twice",
      bool(_ce({"classifications": [{"name": "A", "definition": "x"},
                                     {"name": "A", "definition": "y"}]})))
check("...and the real catalog's pass", _ce(_yaml3.safe_load(
      (ROOT / "catalog" / "catalog.yaml").read_text())) == [])
check("a trailing `*` is refused: an exact route matches exactly",
      any("`*`" in e for e in _rve("probe", {"npm": ["@modelcontextprotocol/*"]}, _reg)))

# --- the scenario contract: tools/scenarios.py --------------------------------------------
# Each rule is broken once and passed once: a rule whose control fails refuses everything,
# and one with no refused case refuses nothing.
import copy as _copy  # noqa: E402
import tempfile as _tempfile  # noqa: E402
_sc = _vc.scenarios
_BASE = {"description": "d", "platform": "linux", "why": "w", "counts": {"file": ">=0"},
         "classified": {"must_find": []}}


def _exp(classified=None, **top):
    e = _copy.deepcopy(_BASE)
    e["classified"].update(classified or {})
    e.update(top)
    return e


def _se(exp, req=None):
    return _sc.shape_errors("s", exp, req)


check("a scenario with every required key passes", _se(_exp()) == [], str(_se(_exp())))
_top_claim = _exp()
_top_claim["must_not_claim_text"] = ["/home/dana/.dsh/"]
check("must_not_claim_text at the top level is refused, and told where it is read",
      any("belongs under `classified`" in e for e in _se(_top_claim)), str(_se(_top_claim)))
check("...and a misspelled key under `classified`", bool(_se(_exp({"must_finds": ["a"]}))))
_nocls = _exp()
del _nocls["classified"]
check("a scenario with no `classified` block is refused, not skipped", bool(_se(_nocls)))
_nomf = _exp()
del _nomf["classified"]["must_find"]
check("...and one with no must_find, which says nothing about what it finds", bool(_se(_nomf)))
# Each refused case counts the kinds it names, so only the rule it is about can refuse it:
# a kind the scenario does not count is refused on its own, which hid the others.
_kinds = {"deb": ">=0", "ext": ">=0"}
for _label, _rows in (("a field outside the six columns", [{"kind": "deb", "name": "nano"}]),
                      ("a list, compared as its own text", [{"kind": "ext", "extra": ["a"]}]),
                      ("a tail_of form", [{"ver": {"tail_of": "loc"}}]),
                      ("a spec naming no field", [{}]),
                      ("an empty string", [{"id": ""}])):
    check(f"must_not_contain_row refuses {_label}, which matches no row and passes",
          bool(_se(_exp(counts=_kinds, must_not_contain_row=_rows))))
check("...and passes an exact field",
      _se(_exp(counts={"deb": ">=0"},
               must_not_contain_row=[{"kind": "deb", "id": "nano"}])) == [])
for _label, _rows in (("an empty string, a substring of everything", [{"id": ""}]),
                      ("an empty list, all() of nothing", [{"perms": []}]),
                      ("a spec naming no field", [{}]),
                      ("a tail_of naming no column", [{"ver": {"tail_of": "path"}}])):
    check(f"must_contain_row refuses {_label}",
          bool(_se(_exp(counts=_kinds, must_contain_row=_rows))))
check("...and passes a substring, a list of them and a tail_of",
      _se(_exp(counts={"ext": ">=0"}, must_contain_row=[{"kind": "ext", "perms": ["a", "b"],
                                                         "ver": {"tail_of": "loc"}}])) == [])
check("a count that is neither exact nor a floor is refused",
      bool(_se(_exp(counts={"file": "5"}))) and bool(_se(_exp(counts={"file": True}))))
check("...and both forms pass", _se(_exp(counts={"file": 3, "app": ">=1"})) == [])
check("`deep: false` is refused: absent is false, and one meaning gets one spelling",
      bool(_se(_exp(deep=False))) and _se(_exp(deep=True)) == [])
check("requires.json on a Linux scenario is refused, as is one with no floor",
      bool(_se(_exp(), {"min_macos": 15, "why": "x"}))
      and bool(_se(_exp(platform="darwin"), {"why": "x"})))
check("...and a darwin floor passes",
      _se(_exp(platform="darwin"), {"min_macos": 15, "why": "x"}) == [])
check("a floor the shell's -lt cannot compare is refused: false, null, 15.5 and '15' alike",
      all(_se(_exp(platform="darwin"), {"min_macos": v, "why": "x"})
          for v in (False, None, 15.5, "15")))

_AG = [{"id": "e1", "platforms": ["linux"], "extension_ids": ["aaaa"]},
       {"id": "e2", "platforms": ["linux", "windows"], "extension_ids": ["bbbb"]},
       {"id": "cli", "platforms": ["linux", "windows"]}]
_PL = ["darwin", "linux", "windows"]


def _ce(docs, name="s", where=None):
    return _sc.catalog_errors(name, docs, _AG, _PL, where or ROOT / "no-such-dir")


check("a must_find naming no catalog id is refused", bool(_ce({"s": _exp({"must_find": ["x"]})})))
check("...and an agent both found and a lookalike",
      bool(_ce({"s": _exp({"must_find": ["cli"], "lookalikes": ["cli"]})})))
check("...and a passing scenario passes", _ce({"s": _exp({"must_find": ["cli"]})}) == [])
check("every_extension derives the platform's extension agents and no other's",
      _sc.must_find("s", {"s": _exp({"every_extension": True}, platform="windows")}.__getitem__,
                    _AG) == {"e2"})
check("every_extension where the catalog matches no extension is refused, not vacuously green",
      bool(_ce({"s": _exp({"every_extension": True}, platform="darwin")})))
with _tempfile.TemporaryDirectory() as _d:
    _w = pathlib.Path(_d)
    (_w / "s").mkdir()
    _docs = {"s": _exp({"every_extension": True})}
    check("every_extension with no extension-ids.txt is refused", bool(_ce(_docs, where=_w)))
    (_w / "s" / _sc.EXTENSIONS).write_text(_sc.extensions_text(_AG, "linux"))
    check("...and with the generated one passes", _ce(_docs, where=_w) == [])
    (_w / "s" / _sc.EXTENSIONS).write_text(_sc.extensions_text(_AG[:1], "linux"))
    check("...and one the catalog has outgrown is refused", bool(_ce(_docs, where=_w)))
    check("...and one beside a scenario without every_extension is refused",
          bool(_ce({"s": _exp()}, where=_w)))
_comp = {"a": _exp({"must_find": ["e1"]}), "b": _exp({"must_find": ["cli"]}),
         "d": _exp(composes=["a", "b"])}
check("composes finds what each composed scenario finds",
      _sc.must_find("d", _comp.__getitem__, _AG) == {"e1", "cli"} and _ce(_comp, "d") == [])
check("...and refuses a sibling that does not exist, or another platform's",
      bool(_ce(dict(_comp, d=_exp(composes=["a", "zz"])), "d"))
      and bool(_ce(dict(_comp, w=_exp(platform="windows"), d=_exp(composes=["w"])), "d")))
check("a control may not find anything",
      bool(_ce({"s": _exp({"must_find": ["cli"]}, control=True)}))
      and _ce({"s": _exp(control=True)}) == [])


def _r(kind, **f):
    return dict({"kind": kind, "id": "", "ver": "", "loc": "", "extra": "", "perms": ""}, **f)


_rows = [_r("deb", id="nano-tiny"), _r("rpm", id="bash"),
         _r("ext", ver="1.2", loc="/x/1.2", extra=",s")]
_n = {"deb+rpm": 2, "ext": 1}


def _cv(**k):
    return _sc.counts_verdict(_rows, _exp(**k))[1]


check("a `+` count sums its kinds", _cv(counts=_n))
check("...a kind no count names fails", not _cv(counts={"deb+rpm": 2}))
check("...and an exact count is exact", not _cv(counts={"deb+rpm": 3, "ext": 1}))
check("must_contain_text's list means any of these",
      _cv(counts=_n, must_contain_text=[["absent", "nano-tiny"]])
      and not _cv(counts=_n, must_contain_text=["absent"]))
check("must_not_contain_row is exact: a substring of a row's id does not trip it",
      _cv(counts=_n, must_not_contain_row=[{"kind": "deb", "id": "nano"}])
      and not _cv(counts=_n, must_not_contain_row=[{"kind": "deb", "id": "nano-tiny"}]))
check("must_contain_row's tail_of equals the field's last path component, on the same row",
      _cv(counts=_n, must_contain_row=[{"kind": "ext", "ver": {"tail_of": "loc"}}])
      and not _cv(counts=_n, must_contain_row=[{"kind": "deb", "ver": {"tail_of": "loc"}}]))

_found = {"findings": [{"id": "cli", "evidence": [{"id": "libxcli1"}]}]}


def _vd(want, **cls):
    return _sc.classified_verdict(_found, _exp(cls), set(want))


check("every must_find agent must be found", not _vd(["cli", "e1"])[1] and _vd(["cli"])[1])
_extra = _vd([], lookalikes=["cli"])
check("an agent found beyond must_find fails, named as the lookalike it was declared",
      not _extra[1] and any("cli (a declared lookalike)" in l for l in _extra[0]), str(_extra[0]))
check("a must_not_claim_text string in a finding's evidence fails, whichever agent claimed it",
      not _vd(["cli"], must_not_claim_text=["libxcli"])[1]
      and _vd(["cli"], must_not_claim_text=["zz"])[1])
_two = {"findings": [{"id": "e1", "evidence": [{"kind": "ext", "id": "aaaa"}]}]}
check("every_extension wants each id as evidence for its agent, not one id per agent",
      _sc.evidence_wanted(_exp({"every_extension": True}), _AG + [
          {"id": "e1", "platforms": ["linux"], "extension_ids": ["zzzz"]}]) == [
          ("e1", "aaaa"), ("e2", "bbbb"), ("e1", "zzzz")]
      and _sc.classified_verdict(_two, _exp(), {"e1"}, [("e1", "aaaa")])[1]
      and not _sc.classified_verdict(_two, _exp(), {"e1"}, [("e1", "aaaa"), ("e1", "zzzz")])[1])
_win = {"findings": [{"id": "cli", "evidence": [{"kind": "npm", "loc": "C:\\Users\\dana\\npm"}]}]}
check("...a Windows path among them, which the evidence's JSON text would have escaped",
      not _sc.classified_verdict(_win, _exp({"must_not_claim_text": ["C:\\Users\\dana"]}),
                                 {"cli"})[1])
check("a harness reads a field's default where the scenario is silent, and its value where it says",
      _sc.field("00-baseline", "deep") is False and _sc.field("79-linux-image", "deep") is True)
def _raises(exc, fn):
    """True when fn raises exc. A RecursionError is not a ValueError, so it reads False."""
    try:
        fn()
    except exc:
        return True
    except Exception:  # noqa: BLE001 -- any other exception is the failure being tested
        return False
    return False


check("a row spec's kind must be one the scenario counts: any other fails the run as unexpected",
      bool(_se(_exp(must_not_contain_row=[{"kind": "debb", "id": "nano"}])))
      and bool(_se(_exp(must_contain_row=[{"kind": "debb", "id": "nano"}])))
      and _se(_exp(must_not_contain_row=[{"kind": "file", "id": "nano"}])) == [])
check("a scenario that composes itself is a ValueError, not a RecursionError past every gate",
      _raises(ValueError, lambda: _sc.must_find(
          "s", {"s": _exp(composes=["s"])}.__getitem__, _AG)))
_AGS = _AG + [{"id": "e3", "platforms": ["linux"], "extension_ids": ["cccc", "dddd"],
               "superseded": [{"route": "extension_ids", "value": "cccc"}]}]
check("a superseded extension id is not installed: the store no longer serves it",
      ("dddd", "e3") in _sc.extension_ids(_AGS, "linux")
      and ("cccc", "e3") not in _sc.extension_ids(_AGS, "linux"))
with _tempfile.TemporaryDirectory() as _d:
    _root = pathlib.Path(_d)
    (_root / "catalog").mkdir()
    (_root / "catalog" / "routes.yaml").write_text(
        "routes:\n  extension_ids: {purl: chrome-extension}\n  edge_ids: {purl: edge}\n"
        "  store_ids: {purl: chrome-extension}\n")
    check("the Web Store routes are read off routes.yaml by their purl, not named",
          _sc.store_routes(_root) == ("extension_ids", "store_ids"), str(_sc.store_routes(_root)))
with _tempfile.TemporaryDirectory() as _d:
    _w = pathlib.Path(_d)

    def _put(name, exp, req=None, file="expected.json"):
        (_w / name).mkdir(exist_ok=True)
        (_w / name / file).write_text(json.dumps(exp))
        if req:
            (_w / name / "requires.json").write_text(json.dumps(req))

    _put("a", _exp({"must_find": ["claude-code"]}, platform="darwin"),
         {"min_macos": 15, "why": "a needs Sequoia"})
    _put("d", _exp(composes=["a"], platform="darwin"))
    check("a scenario inherits the macOS floor of what it composes, with the reason",
          _sc.field("d", "requires.min_macos", _w) == 15
          and _sc.field("d", "requires.why", _w).startswith("a: "))
    _put("b", _exp({"must_find": "claude-code"}, platform="darwin"))
    _put("c", _exp(composes=["b"], platform="darwin"))
    check("load() refuses a composed scenario whose files are malformed, not spell its letters",
          _raises(ValueError, lambda: _sc.load(_w / "c" / "expected.json")))
    _put("a", _exp({"must_find": ["codex-cli"]}, platform="darwin"), file="other.json")
    check("load() reads the file it is given, not whatever expected.json sits beside it",
          _sc.load(_w / "a" / "other.json")[1] == {"codex-cli"})
check("every scenario in the tree passes the contract",
      _sc.check(*_sc.catalog()) == [], str(_sc.check(*_sc.catalog())[:3]))

# --- what the matcher takes from the registry rather than from itself ------------------
_mini = {"platforms": ["darwin"], "routes": {
    "a": {"platform": "darwin", "kind": "app", "match": "exact"},
    "b": {"platform": "darwin", "kind": "proc", "match": "exact", "live": True},
    "c": {"platform": "darwin", "kind": "file", "match": "tool-dir"}}}
check("live kinds are the kinds of routes marked `live`, and only those",
      _cl.Registry(_mini).live_kinds == {"proc"}, str(_cl.Registry(_mini).live_kinds))
check("the tool-dir bridge names the tool-dir routes and no npm route",
      _cl.Registry(_mini).bridged() == ["c"]
      and _cl.Registry(_reg).bridged() == ["pypi"], str(_cl.Registry(_reg).bridged()))
# The authoring path reads routes.yaml with no JSON Schema step, so these refusals are the
# registry's own (SPEC.md 4.3): the schema holds a catalog document to the same rules.
_srv = lambda **r: {"platforms": ["darwin"], "routes": {"x": {"platform": "darwin", **r}}}
check("the registry refuses `reads` on another kind, whatever its value",
      _raises(ValueError, lambda: _cl.Registry(_srv(kind="npm", match="exact", reads="bogus")))
      and _raises(ValueError, lambda: _cl.Registry(
          _srv(kind="npm", match="exact", reads="package", managers=["npx"]))))
check("the registry refuses `managers` beside reads other than package",
      _raises(ValueError, lambda: _cl.Registry(
          _srv(kind="mcp", match="exact", reads="endpoint-host", managers=["npx"]))))
check("the registry refuses an endpoint-host route that matches other than exactly",
      all(_raises(ValueError, lambda m=m: _cl.Registry(
          _srv(kind="mcp", match=m, reads="endpoint-host")))
          for m in ("pypi-normalised", "exact-normalised"))
      and not _raises(ValueError, lambda: _cl.Registry(
          _srv(kind="mcp", match="exact", reads="endpoint-host"))))

# --- the row that speaks for a finding ----------------------------------------------
# One rule for every consumer, so each one does not pick its own. Rows are the real shapes:
# dpkg's row off an apt install of Claude Code (Ubuntu 22.04), osquery's chrome_extensions
# rows, and a node process running an npm global.
_rank = _cl.kind_rank(_cl.load_routes())


def _r(kind, ident, ver="", loc="", extra=""):
    return {"kind": kind, "id": ident, "ver": ver, "loc": loc, "extra": extra, "perms": ""}


_claude_deb = [_r("file", "/home/u/.claude/", loc="/home/u/.claude/"),
               _r("deb", "claude-code", "2.1.292-1")]
check("an install record speaks before a state directory declared ahead of it",
      _cl.describe(_claude_deb, _rank) == {"primary": 1, "version": "2.1.292-1"},
      str(_cl.describe(_claude_deb, _rank)))
check("...the order this rule overrides: `file` is declared ahead of `deb`",
      _rank["file"] < _rank["deb"], str(_rank))
_live = [_r("proc", "@openai/codex", loc="/usr/bin/node"),
         _r("npm", "@openai/codex", "0.150.1", "/usr/lib/node_modules/@openai/codex")]
check("presence speaks before liveness, and a running row's path is never the install's",
      _cl.describe(_live, _rank)
      == {"primary": 1, "version": "0.150.1", "path": "/usr/lib/node_modules/@openai/codex"},
      str(_cl.describe(_live, _rank)))
_native = [_r("proc", "/home/u/.local/share/claude/versions/2.1.292",
              loc="/home/u/.local/share/claude/versions/2.1.292"),
           _r("file", "/home/u/.local/bin/claude", loc="/home/u/.local/bin/claude")]
check("...and when neither carries a version and `proc` is declared ahead of `file`",
      _cl.primary(_native, _rank) == 1 and _rank["proc"] < _rank["file"], str(_rank))
_profile = "/Users/x/Library/Application Support/Google/Chrome/Default"
_exts = [_r("ext", "fcoeoabgfenejglbffodgkkbkcdhcgfn", "1.0.90", _profile, "chrome,unreferenced"),
         _r("ext", "fcoeoabgfenejglbffodgkkbkcdhcgfn", "1.0.94", _profile, "chrome")]
check("a loaded extension speaks before a leftover version directory",
      _cl.primary(_exts, _rank) == 1)
_brew = _r("brew", "claude", "1.2.3", "/opt/homebrew/Caskroom/claude")
_app = _r("app", "com.anthropic.claudefordesktop", "", "/Applications/Claude.app")
check("the KIND decides: a bundle that declares no version still speaks before its cask",
      _cl.describe([_brew, _app], _rank)
      == {"primary": 1, "path": "/Applications/Claude.app"},
      str(_cl.describe([_brew, _app], _rank)))
check("...and between two install records, kind_rank: the bundle id before the cask",
      _cl.primary([_brew, dict(_app, ver="1.2.3")], _rank) == 1 and _rank["app"] < _rank["brew"])
_loaded_blank = _r("ext", "fcoeoabgfenejglbffodgkkbkcdhcgfn", "", _profile, "chrome")
check("a loaded copy speaks before a leftover even when only the leftover has a version",
      _cl.primary([_exts[0], _loaded_blank], _rank) == 1)
_old_new = [_r("app", "com.clawdbot.mac", "2026.1.1", "/Applications/Clawdbot.app"),
            _r("app", "ai.openclaw.mac", "2026.7.1", "/Applications/OpenClaw.app")]
check("a current identifier speaks before one the vendor replaced, whichever is newer",
      _cl.primary(_old_new, _rank, [True, False]) == 1
      and _cl.primary(_old_new, _rank, [False, True]) == 0)
check("...but a replaced identifier still speaks when it is the only install record",
      _cl.primary([_r("file", "/Users/u/.openclaw/"), _old_new[0]], _rank, [False, True]) == 1)
check("ties keep evidence order",
      _cl.primary([_r("file", "/home/u/.a/"), _r("file", "/home/u/.b/")], _rank) == 0)
# A Mac running four versions of Claude Code, in the path order osquery lists them.
_running = [_r("proc", f"/Users/u/.local/share/claude/versions/{v}", v,
               f"/Users/u/.local/share/claude/versions/{v}")
            for v in ("2.1.306", "2.1.312", "2.1.317", "2.1.314")]
check("among rows otherwise tied, the newest release speaks",
      _cl.primary(_running, _rank) == 2)
check("...compared as numbers, so 2.1.100 is newer than 2.1.99",
      _cl.primary([dict(_running[0], ver="2.1.99"), dict(_running[1], ver="2.1.100")],
                  _rank) == 1)
check("...and a suffix ties its numbers rather than being guessed newer or older",
      _cl.release_key("2.1.292-1") == (2, 1, 292)
      and _cl.primary([dict(_running[0], ver="2.0.0-beta2"), dict(_running[1], ver="2.0.0")],
                      _rank) == 0)
check("...and at most 16 components of 18 digits are read; the rest is not compared",
      _cl.release_key("1." * 100000 + "1") == (1,) * 16
      and _cl.release_key("2.1." + "9" * 19) == (2, 1)
      and _cl.release_key("9" * 4301) == ())
check("...so a version that is one long number carries no release, and raises nothing",
      _cl.primary([dict(_running[0], ver="9" * 4301), _running[1]], _rank) == 1)
_shim = [_r("file", "/Users/u/.claude/", loc="/Users/u/.claude/"),
         _r("file", "/Users/u/.local/bin/claude", "2.1.317", "/Users/u/.local/bin/claude")]
check("a shim that carries its release speaks before a state directory listed ahead of it",
      _cl.describe(_shim, _rank)
      == {"primary": 1, "version": "2.1.317", "path": "/Users/u/.local/bin/claude"},
      str(_cl.describe(_shim, _rank)))
check("...and the release never outranks the kind: a running newer version stays behind it",
      _cl.primary(_shim + [dict(_running[2], ver="2.1.320")], _rank) == 1)
check("every kind that is an install record or carries a path is a registered kind",
      (_cl.INSTALL_KINDS | _cl.PATH_KINDS) <= set(_rank),
      str(sorted((_cl.INSTALL_KINDS | _cl.PATH_KINDS) - set(_rank))))
with _tf2.NamedTemporaryFile("w", suffix=".json", delete=False) as _fh6:
    json.dump(_claude_deb, _fh6)
_pj = json.loads(subprocess.run(
    [sys.executable, str(ROOT / "bin" / "classify"), _fh6.name, "--json"],
    capture_output=True, text=True, check=True).stdout)
_pf = {f["id"]: f for f in _pj["findings"]}.get("claude-code", {})
check("--json names the primary row and carries its version",
      _pf.get("primary") == 1 and _pf.get("version") == "2.1.292-1" and "path" not in _pf,
      json.dumps(_pf))

print()
if failures:
    print(f"matcher: FAIL ({len(failures)})")
    sys.exit(1)
print("matcher: PASS")
