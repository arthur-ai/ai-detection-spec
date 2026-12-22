#!/usr/bin/env python3
"""Tests for tools/ci_report.py: which issue a job's conclusion opens, updates or closes.

plan() is pure, so GitHub is not asked. The cases that matter are the ones that must NOT
close: a job the run did not hold, a pass from a run older than the failure, a pass of a
job that was handed some of its scenarios, and a conclusion nobody knows.
"""
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ci_report  # noqa: E402
import ci_scope  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)
        if detail:
            print(f"        {detail}")


RUNS = "https://example.test/actions/runs/"
P = ci_report.PREFIX
ONE, IMAGE = "21-cli-agents-homebrew on macos-26", "Linux scenarios on debian-12"
SCENARIOS = {"21-cli-agents-homebrew", "30-linux-cli"}


def job(name, conclusion):
    return {"name": name, "conclusion": conclusion, "url": f"{RUNS}0/job/{name}"}


def issue(number, name, *runs):
    """An open issue for `name`, whose text names each of `runs` as a report does."""
    return {"number": number, "title": P + name,
            "text": "\n".join(f"- job: {RUNS}{r}/job/1\n- run: {RUNS}{r}" for r in runs)}


def acts(jobs, issues=(), run=100, whole=False):
    return [(a, t) for a, t, _ in
            ci_report.plan(jobs, list(issues), run, f"{RUNS}{run}", SCENARIOS, whole)]


print("a job that did not pass")
got = ci_report.plan([job(ONE, "failure")], [], 100, RUNS + "100", SCENARIOS)
check("opens an issue titled by the job", [(a, t) for a, t, _ in got] == [("open", P + ONE)], str(got))
check("and the body names the job, its conclusion and the run, as a later pass will read it",
      job(ONE, "")["url"] in got[0][2] and "`failure`" in got[0][2]
      and "100" in ci_report.RUN.findall(got[0][2]), got[0][2])
got = ci_report.plan([job(ONE, "failure")], [issue(7, ONE, 90)], 100, RUNS + "100", SCENARIOS)
check("comments on the issue already open, and opens no second one",
      [(a, t) for a, t, _ in got] == [("comment", 7)], str(got))
check("and the comment names the run too", "100" in ci_report.RUN.findall(got[0][2]), got[0][2])
for word in ("cancelled", "timed_out", "startup_failure", "a-word-nobody-knows"):
    check(f"`{word}` is not a pass", acts([job(ONE, word)]) == [("open", P + ONE)])

print("a pass of a job of one scenario")
check("closes its issue", acts([job(ONE, "success")], [issue(7, ONE, 90)]) == [("close", 7)])
check("on a scoped run too", acts([job(ONE, "success")], [issue(7, ONE, 90)], whole=False) == [("close", 7)])
check("and says nothing when none is open", acts([job(ONE, "success")]) == [])
check("but never from a run older than the one the issue names",
      acts([job(ONE, "success")], [issue(7, ONE, 90, 120)], run=100, whole=True) == [("keep", 7)],
      str(acts([job(ONE, "success")], [issue(7, ONE, 90, 120)], run=100, whole=True)))

print("a pass of a job that runs what it is handed")
check("leaves the issue open on a scoped run: it may not have run what failed",
      acts([job(IMAGE, "success")], [issue(8, IMAGE, 90)]) == [("keep", 8)],
      str(acts([job(IMAGE, "success")], [issue(8, IMAGE, 90)])))
check("closes it on a run in which no job was handed a list",
      acts([job(IMAGE, "success")], [issue(8, IMAGE, 90)], whole=True) == [("close", 8)])
check("closes it on a rerun of the run that failed, which was handed the same",
      acts([job(IMAGE, "success")], [issue(8, IMAGE, 90, 100)], run=100) == [("close", 8)])
check("a name that only starts like a scenario is not one scenario",
      acts([job("21-cli-agents-homebrew-all on x", "success")],
           [issue(9, "21-cli-agents-homebrew-all on x", 90)]) == [("keep", 9)])

print("what must do nothing")
OPEN = issue(7, ONE, 90)
check("a skipped job does not close an issue", acts([job(ONE, "skipped")], [OPEN], whole=True) == [])
check("a job still running does not", acts([job(ONE, None)], [OPEN], whole=True) == [])
check("a job the run did not hold does not", acts([job(IMAGE, "success")], [OPEN], whole=True) == [])
check("an issue this file did not open is left alone",
      acts([job(ONE, "success")], [{"number": 3, "title": "about " + ONE, "text": ""}], whole=True) == [])

print("one answer per job, and issues that share a title are one issue")
check("the same name twice speaks once, and the failure wins",
      acts([job(ONE, "success"), job(ONE, "failure")], [OPEN]) == [("comment", 7)])
TWO = [issue(9, ONE, 95), issue(7, ONE, 90)]
check("the older takes the comment", acts([job(ONE, "failure")], TWO) == [("comment", 7)])
check("a pass closes both", acts([job(ONE, "success")], TWO) == [("close", 7), ("close", 9)],
      str(acts([job(ONE, "success")], TWO)))
check("and the runs they name are read together: a pass older than either closes neither",
      acts([job(ONE, "success")], TWO, run=93) == [("keep", 7), ("keep", 9)],
      str(acts([job(ONE, "success")], TWO, run=93)))
check("each job gets its own",
      acts([job(IMAGE, "failure"), job(ONE, "failure")]) == [("open", P + ONE), ("open", P + IMAGE)])

print("whether a run was handed lists, read off the scope job's outputs")
check("nobody said: not a whole run", ci_report.whole(None) is False)
check("the weekly run, which writes one output: whole", ci_report.whole('{"runtime": "true"}') is True)
check("a scope job with no output: whole", ci_report.whole("{}") is True and ci_report.whole("null") is True)
check("a job handed names: not whole",
      ci_report.whole('{"runtime": "true", "run_scenario_linux_container": "a b"}') is False)
check("a job handed nothing, and every other output: whole",
      ci_report.whole('{"run_scenario_linux_container": "", "skip_scenario": "false", '
                      '"exclude_scenario": "[{\\"scenario\\":\\"a\\"}]"}') is True)
for bad in ("not json", "[1]", '"text"'):
    try:
        ci_report.whole(bad)
        check(f"--scope {bad!r} fails", False, "returned")
    except SystemExit as exc:
        check(f"--scope {bad!r} fails, and reads as neither", "FAIL" in str(exc), str(exc))

# WHAT THIS FILE READS OFF scenarios.yml WITHOUT PARSING IT: the spelling of the output that
# hands a job its scenarios, and the shape of a one-scenario job's name. Either could change
# there and leave every case above passing while the reporter closed what it should keep.
print("scenarios.yml, as the reporter reads it")
WF = yaml.safe_load((ROOT / ci_scope.SCENARIOS_WORKFLOW).read_text())
HARNESS = ci_scope.harness_jobs(WF)
OUTPUTS = WF["jobs"]["scope"]["outputs"]
check("a job that runs what it is handed exists, or the cases above test nothing real", bool(HARNESS))
for name in HARNESS:
    key = ci_scope.output_key("run", name)
    check(f"{name} is handed its scenarios through an output HANDED matches",
          key.startswith(ci_report.HANDED) and key in OUTPUTS, key)
for name in sorted(set(ci_scope.job_scenarios(WF)) - set(HARNESS)):
    check(f"{name} is named `<scenario> on <runner>`",
          str(WF["jobs"][name].get("name", "")).startswith("${{ matrix.scenario }} on "),
          str(WF["jobs"][name].get("name")))
check("no scenario's name holds ` on `, which splits the job's name",
      not [s for s in ci_scope.job_scenarios(WF).values() for n in s if " on " in n])
REPORT = [s for j in WF["jobs"].values() for s in j.get("steps", [])
          if ci_scope.REPORTER in str(s.get("run", ""))]
check("the report job passes the scope job's outputs, whole",
      len(REPORT) == 1 and '--scope "$SCOPE"' in REPORT[0]["run"]
      and REPORT[0].get("env", {}).get("SCOPE") == "${{ toJSON(needs.scope.outputs) }}", str(REPORT))

print()
if failures:
    print(f"ci_report: FAIL ({len(failures)})")
    sys.exit(1)
print("ci_report: PASS")
