#!/usr/bin/env python3
"""Open, update or close an issue for each job of a Scenarios run on main.

    python3 tools/ci_report.py <run-id> [--scope <the scope job's outputs, as JSON>] [--dry-run]

A RED RUN ON MAIN REACHED NOBODY. The scheduled run 50822640171 failed on
21-cli-agents-homebrew thirteen hours before a pull request met the same failure, and it
was that pull request's author who found out. A scheduled run has no author to tell.

One issue per job, titled by the job's name. A job that did not pass opens it, or comments
on the one already open. A job the run did not hold, scoped out or skipped, says nothing.

A PASS CLOSES THE ISSUE ONLY WHEN IT TESTED WHAT FAILED. Three rules, and a pass that meets
none of them leaves the issue open and prints why:

  * Never from an older run. Runs on main overlap, and one that started before the failure
    can finish after it. Every report names its run, and a run older than the newest one
    the issue names closes nothing.
  * A job of one scenario, named `<scenario> on <runner>`, closes on any pass that is not
    older.
  * Any other job runs the scenarios it is handed, and on a scoped push that is some of
    them: a Linux image job passes when the three it was handed pass. Its pass closes the
    issue on a rerun of the run that failed, or on a run in which no job was handed a list.
    A push that happens to select every scenario is handed the whole list and still waits;
    the weekly run closes it.

TWO REPORTS THAT OVERLAP CAN EACH OPEN THE ISSUE. Serializing them would cancel the one left
waiting, and drop its report. So issues that share a title are read as one: the oldest takes
the comments, the runs they name are read together, and a pass closes them all.

EVERY CONCLUSION BUT `success` AND `skipped` IS NOT PASSING, `cancelled` among them: a job
killed at its timeout reports `cancelled`, and a word this file does not know must not read
as a pass.

Run by the `report` job of scenarios.yml. Standard library only: it runs after the weekly
suite, and a missing module there would be a failure nobody is told of.
test/test_ci_report.py holds plan() to this.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PREFIX = "failing on main: "
# Nothing to say: a job that did not run, and one still running, which is the job running
# this file.
QUIET = ("skipped", None, "")
# How every report names its run, and so how an issue's text says which runs it has seen.
RUN = re.compile(r"/actions/runs/(\d+)")
# The scope job's output that hands a job its scenarios: tools/ci_scope.py's
# output_key("run", job). Empty or unset, the job runs every scenario it has.
# test/test_ci_report.py holds this spelling to that function.
HANDED = "run_"

OPENED = """`{name}` did not pass on main: `{conclusion}`.

- job: {url}
- run: {run_url}

If the cause is upstream, a vendor or a packager having moved, renamed or withdrawn
something, `docs/identifier-lifecycle.md` has the triage.

Opened by `tools/ci_report.py`. It comments here while the job keeps failing, and closes
this issue on a pass that tested what failed: for a job of one scenario the next pass, for
a job of several the next run of all of them."""


def whole(scope):
    """Whether no job of the run was handed a list. `scope` is the scope job's outputs as
    JSON, or None when nobody said, which is not a whole run."""
    if scope is None:
        return False
    try:
        outputs = json.loads(scope) or {}
        return not any(key.startswith(HANDED) and str(value or "").strip()
                       for key, value in outputs.items())
    except (ValueError, AttributeError):
        sys.exit("ci-report: FAIL -- --scope is not a JSON object, so this run cannot be "
                 "told from a scoped one")


def plan(jobs, open_issues, run_id, run_url, scenarios=frozenset(), whole=False):
    """What to do, as [(action, target, text)]: ("open", title, body), ("comment", number,
    text), ("close", number, text), or ("keep", number, why), which is printed and does
    nothing. Pure, so the test can hold it without GitHub.

    `jobs` are {name, conclusion, url}; `open_issues` are {number, title, text}, text being
    the body and every comment; `scenarios` are the scenario names on disk.
    """
    held = {}
    for issue in sorted(open_issues, key=lambda i: i["number"]):
        held.setdefault(issue["title"], []).append(issue)
    actions, seen = [], set()
    # A name twice is one job under two attempts' records. The one that did not pass speaks.
    for job in sorted(jobs, key=lambda j: (j["name"], j["conclusion"] == "success")):
        name, conclusion = job["name"], job["conclusion"]
        if conclusion in QUIET or name in seen:
            continue
        seen.add(name)
        issues = held.get(PREFIX + name, [])
        if conclusion != "success":
            if issues:
                actions.append(("comment", issues[0]["number"],
                                f"Still not passing, `{conclusion}`: {job['url']} (run {run_url})."))
            else:
                actions.append(("open", PREFIX + name,
                                OPENED.format(name=name, conclusion=conclusion, url=job["url"],
                                              run_url=run_url)))
            continue
        if not issues:
            continue
        newest = max((int(n) for i in issues for n in RUN.findall(i["text"])), default=0)
        if run_id < newest:
            why = f"run {run_id} is older than run {newest}, which the issue names"
        elif whole or run_id == newest or name.split(" on ")[0] in scenarios:
            why = None
        else:
            why = "this job was handed some of its scenarios, and may not have run the one that failed"
        for issue in issues:
            actions.append(("keep", issue["number"], f"`{name}` passed, and the issue stays open: {why}")
                           if why else
                           ("close", issue["number"], f"Passed: {job['url']} (run {run_url})."))
    return actions


def gh(*args):
    res = subprocess.run(["gh", *args], capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"ci-report: FAIL -- gh {' '.join(args[:2])}: {res.stderr.strip()[-300:]}")
    return res.stdout


def lines(out):
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def open_issues():
    """Every open issue this file titled, with its comments. Paginated to the end: a list
    cut short would open a second issue for a job that has one."""
    issues = lines(gh("api", "--paginate", "repos/{owner}/{repo}/issues?state=open&per_page=100",
                      "--jq", ".[] | select(.pull_request | not) | select(.title | startswith("
                      + json.dumps(PREFIX) + ")) | {number, title, body}"))
    for issue in issues:
        said = lines(gh("api", "--paginate",
                        f"repos/{{owner}}/{{repo}}/issues/{issue['number']}/comments?per_page=100",
                        "--jq", ".[] | {body}"))
        issue["text"] = "\n".join([issue.pop("body") or ""] + [c["body"] or "" for c in said])
    return issues


def main():
    args, dry, scope = sys.argv[1:], False, None
    if "--dry-run" in args:
        args.remove("--dry-run")
        dry = True
    if "--scope" in args:
        at = args.index("--scope")
        if at + 1 >= len(args):
            sys.exit(__doc__)
        scope = args[at + 1]
        del args[at:at + 2]
    if len(args) != 1 or not args[0].isdigit():
        sys.exit(__doc__)
    run = "repos/{owner}/{repo}/actions/runs/" + args[0]
    run_url = gh("api", run, "--jq", ".html_url").strip()
    # filter=latest: one record per job, from its last attempt.
    jobs = lines(gh("api", "--paginate", run + "/jobs?per_page=100&filter=latest",
                    "--jq", ".jobs[] | {name, conclusion, url: .html_url}"))
    if not jobs:
        sys.exit(f"ci-report: FAIL -- run {args[0]} lists no job, which is not a run that passed")
    scenarios = {p.name for p in (ROOT / "test" / "scenarios").iterdir() if p.is_dir()}
    if not scenarios:
        sys.exit("ci-report: FAIL -- no scenario on disk, so no job could be told to be one scenario's")
    actions = plan(jobs, open_issues(), int(args[0]), run_url, scenarios, whole(scope))
    for action, target, text in actions:
        print(f"{action}: {target}" + (f" -- {text}" if action == "keep" else ""))
        if dry or action == "keep":
            continue
        if action == "open":
            gh("issue", "create", "--title", target, "--body", text)
        elif action == "comment":
            gh("issue", "comment", str(target), "--body", text)
        else:
            gh("issue", "close", str(target), "--comment", text)
    failed = sum(1 for j in jobs if j["conclusion"] not in QUIET and j["conclusion"] != "success")
    print(f"ci-report: {len(jobs)} jobs, {failed} not passing, "
          f"{sum(1 for a in actions if a[0] != 'keep')} issue action(s)"
          + (", none taken (--dry-run)" if dry else ""))


if __name__ == "__main__":
    main()
