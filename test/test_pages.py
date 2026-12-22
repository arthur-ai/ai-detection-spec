#!/usr/bin/env python3
"""Tests for the pages main writes: docs/agents.md, docs/limits.md and README's generated
fields, in tools/agent_status.py.

A pull request leaves them alone and main rewrites them, so three things have to hold and
each is shown able to fail: only README's marked line is rewritten, a stale page is named,
and --pages-untouched refuses a change to any of them and nothing else.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_loader = importlib.machinery.SourceFileLoader("agent_status", str(ROOT / "tools" / "agent_status.py"))
status = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_status", _loader))
_loader.exec_module(status)

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)
        if detail:
            print(f"        {detail}")


def entry(n_identifiers):
    return {"identifiers": [{"state": "ci-install"}] * n_identifiers}


DATA = {"agents": [entry(2), entry(1)], "agent_frameworks": [entry(1)], "mcp_servers": []}
MARK = status.COUNTS_MARK
BADGE = "badge/identifiers_covered_by_a_CI_test-9%2F9-2E7D57"
OLD = "**7 agents, 7 agent frameworks, 7 MCP servers and 7 identifiers**"
README = f"[![Coverage]({BADGE})]\n| catalog | {OLD}{MARK}, to the spec |\nprose: {OLD}\n"

print("README's generated fields")
out = status.rewrite_readme(DATA, README).split("\n")
check("the marked line gets each list's count, singular where it is one",
      "**2 agents, 1 agent framework, 0 MCP servers and 4 identifiers**" + MARK in out[1], out[1])
check("a line without the marker is a person's, and is left alone", out[2] == f"prose: {OLD}", out[2])
check("the badge is rewritten with it", "test-4%2F4-" in out[0], out[0])
check("a README without the marker carries no counts field",
      status.generated_fields(README.replace(MARK, ""))["README.md's counts"] is None)

print("a stale page is named")
with tempfile.TemporaryDirectory() as tmp:
    page = pathlib.Path(tmp) / "docs" / "agents.md"
    page.parent.mkdir()
    page.write_text("old\n")
    kept = status.ROOT, status.README, status.PAGES
    status.ROOT, status.README = pathlib.Path(tmp), pathlib.Path(tmp) / "README.md"
    status.PAGES = ((page, lambda data: "new\n"),)
    try:
        status.README.write_text(README)
        check("a page that differs from its render, and the README",
              status.stale_outputs(DATA) == ["README.md's badge or counts", "docs/agents.md"],
              str(status.stale_outputs(DATA)))
        page.write_text("new\n")
        status.README.write_text(status.rewrite_readme(DATA, README))
        check("nothing, once both are written", status.stale_outputs(DATA) == [],
              str(status.stale_outputs(DATA)))
    finally:
        status.ROOT, status.README, status.PAGES = kept

print("--pages-untouched")


def repo(base_readme, head_readme, head_page="page\n"):
    """A two-commit repository, and what pages_untouched says of HEAD against HEAD^1."""
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)

        def git(*args):
            subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.com",
                            "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)
        git("init", "-q")
        (root / "docs").mkdir()
        (root / "docs" / "agents.md").write_text("page\n")
        (root / "README.md").write_text(base_readme)
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        (root / "docs" / "agents.md").write_text(head_page)
        (root / "README.md").write_text(head_readme)
        (root / "other.txt").write_text("x\n")
        git("add", "-A")
        git("commit", "-q", "-m", "head")
        kept = status.ROOT, status.PAGES
        status.ROOT, status.PAGES = root, ((root / "docs" / "agents.md", None),)
        try:
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                try:
                    rc = status.pages_untouched(REF[0])
                except SystemExit as exc:
                    rc = f"exit {exc.code}"
            return rc, said.getvalue()
        finally:
            status.ROOT, status.PAGES = kept


REF = ["HEAD^1"]
rc, said = repo(README, README.replace("prose:", "new prose:"))
check("a change to README's own prose passes", rc == 0, said)
rc, said = repo(README, README, head_page="regenerated\n")
check("a regenerated page fails, by name", rc == 1 and "docs/agents.md" in said, said)
rc, said = repo(README, README.replace(OLD + MARK, OLD.replace("7 agents", "8 agents") + MARK))
check("a changed count on the marked line fails", rc == 1 and "README.md's counts" in said, said)
rc, said = repo(README, README.replace("9%2F9", "8%2F9"))
check("a changed badge fails", rc == 1 and "coverage badge" in said, said)
rc, said = repo(README.replace(MARK, ""), README)
check("the commit that introduces the marker passes", rc == 0, said)
REF[0] = "no-such-ref"
rc, said = repo(README, README)
check("a base that cannot be read fails, and never reads as untouched",
      rc == "exit 1" and "cannot compare" in said, f"{rc} {said}")

# THE RELEASE SKILL BLANKS THE SAME TWO FIELDS before it diffs README across the bot's
# commits, with sed, so it keeps a copy of both patterns. A copy that matched more would
# hide a hand edit beside the counts; one that matched less would report the bot's own
# commit as a person's.
print("the release skill's copy of the two patterns")
SKILL = (ROOT / ".claude" / "skills" / "release" / "SKILL.md").read_text()


def as_sed(pattern):
    """A pattern of agent_status.py as sed -E writes it: no groups, and no \\d."""
    return pattern.replace("(", "").replace(")", "").replace("\\d", "[0-9]")


check("its badge expression is BADGE", f"s/{as_sed(status.BADGE.pattern)}/" in SKILL,
      as_sed(status.BADGE.pattern))
check("its counts expression is COUNTS, on the marked line alone",
      f"/{MARK}/s/{as_sed(status.COUNTS.pattern)}/" in SKILL, as_sed(status.COUNTS.pattern))

print()
if failures:
    print(f"pages: FAIL ({len(failures)})")
    sys.exit(1)
print("pages: PASS")
