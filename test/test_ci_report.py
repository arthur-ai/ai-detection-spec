#!/usr/bin/env python3
"""Tests for tools/ci_report.py: which issue a job's conclusion opens, updates or closes.

plan() is pure, so GitHub is not asked. The cases that matter are the ones that must do
NOTHING: a job the run did not hold may not close an issue, and an unknown conclusion may
not read as a pass.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ci_report  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)
        if detail:
            print(f"        {detail}")


def job(name, conclusion):
    return {"name": name, "conclusion": conclusion, "url": f"https://example.test/job/{name}"}


def acts(jobs, issues=()):
    return [(a, t) for a, t, _ in ci_report.plan(jobs, list(issues), "https://example.test/run")]


P = ci_report.PREFIX
A, B = "21-cli-agents-homebrew on macos-26", "Linux scenarios on debian-12"
OPEN_A = {"number": 7, "title": P + A}

print("a job that did not pass")
got = ci_report.plan([job(A, "failure")], [], "https://example.test/run")
check("opens an issue titled by the job", [(a, t) for a, t, _ in got] == [("open", P + A)], str(got))
check("and the body carries the job's link and its conclusion",
      "https://example.test/job/" + A in got[0][2] and "`failure`" in got[0][2], got[0][2])
check("comments on the issue already open, and opens no second one",
      acts([job(A, "failure")], [OPEN_A]) == [("comment", 7)], str(acts([job(A, "failure")], [OPEN_A])))
for word in ("cancelled", "timed_out", "startup_failure", "a-word-nobody-knows"):
    check(f"`{word}` is not a pass", acts([job(A, word)]) == [("open", P + A)])

print("a job that passed")
check("closes its open issue", acts([job(A, "success")], [OPEN_A]) == [("close", 7)])
check("and says nothing when none is open", acts([job(A, "success")]) == [])

print("what must do nothing")
check("a skipped job does not close an issue", acts([job(A, "skipped")], [OPEN_A]) == [])
check("a job still running does not", acts([job(A, None)], [OPEN_A]) == [])
check("a job the run did not hold does not", acts([job(B, "success")], [OPEN_A]) == [])
check("an issue this file did not open is left alone",
      acts([job(A, "success")], [{"number": 3, "title": "about " + A}]) == [])

print("one answer per job")
check("the same name twice speaks once, and the failure wins",
      acts([job(A, "success"), job(A, "failure")], [OPEN_A]) == [("comment", 7)],
      str(acts([job(A, "success"), job(A, "failure")], [OPEN_A])))
check("two open issues with one title: the older takes the comment",
      acts([job(A, "failure")], [{"number": 9, "title": P + A}, OPEN_A]) == [("comment", 7)])
check("each job gets its own",
      acts([job(B, "failure"), job(A, "failure")]) == [("open", P + A), ("open", P + B)])

print()
if failures:
    print(f"ci_report: FAIL ({len(failures)})")
    sys.exit(1)
print("ci_report: PASS")
