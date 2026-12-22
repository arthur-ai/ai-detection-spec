#!/usr/bin/env python3
"""Open, update or close an issue for each job of a Scenarios run on main.

    python3 tools/ci_report.py <run-id> [--dry-run]

A RED RUN ON MAIN REACHED NOBODY. The scheduled run 50822640171 failed on
21-cli-agents-homebrew thirteen hours before a pull request met the same failure, and it
was that pull request's author who found out. A scheduled run has no author to tell.

One open issue per job, titled by the job's name. A job that did not pass opens it, or
comments on the one already open. A job that passed closes it. A job the run did not hold,
scoped out or skipped, says nothing either way, so a scoped push never closes an issue it
did not test.

EVERY CONCLUSION BUT `success` AND `skipped` IS NOT PASSING, `cancelled` among them: a job
killed at its timeout reports `cancelled`, and a word this file does not know must not read
as a pass.

Run by the `report` job of scenarios.yml. test/test_ci_report.py holds plan() to this.
"""
import json
import subprocess
import sys

PREFIX = "failing on main: "
# Nothing to say: a job that did not run, and one still running, which is the job running
# this file.
QUIET = ("skipped", None, "")

OPENED = """`{name}` did not pass on main: `{conclusion}`.

- job: {url}
- run: {run_url}

If the cause is upstream, a vendor or a packager having moved, renamed or withdrawn
something, `docs/identifier-lifecycle.md` has the triage.

Opened by `tools/ci_report.py`. It comments here while the job keeps failing, and closes
this issue on the first run in which the job passes."""


def plan(jobs, open_issues, run_url):
    """What to do, as [(action, target, text)]: ("open", title, body), ("comment", number,
    text) or ("close", number, text). Pure, so the test can hold it without GitHub.

    `jobs` are {name, conclusion, url}; `open_issues` are {number, title}.
    """
    numbers = {}
    for issue in sorted(open_issues, key=lambda i: i["number"]):
        numbers.setdefault(issue["title"], issue["number"])
    actions, seen = [], set()
    # A name twice is one job under two attempts' records. The one that did not pass speaks.
    for job in sorted(jobs, key=lambda j: (j["name"], j["conclusion"] == "success")):
        name, conclusion = job["name"], job["conclusion"]
        if conclusion in QUIET or name in seen:
            continue
        seen.add(name)
        number = numbers.get(PREFIX + name)
        if conclusion == "success":
            if number is not None:
                actions.append(("close", number, f"Passed: {job['url']} (run {run_url})."))
        elif number is not None:
            actions.append(("comment", number,
                            f"Still not passing, `{conclusion}`: {job['url']} (run {run_url})."))
        else:
            actions.append(("open", PREFIX + name,
                            OPENED.format(name=name, conclusion=conclusion, url=job["url"],
                                          run_url=run_url)))
    return actions


def gh(*args):
    res = subprocess.run(["gh", *args], capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"ci-report: FAIL -- gh {' '.join(args[:2])}: {res.stderr.strip()[-300:]}")
    return res.stdout


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    if len(args) != 1 or not args[0].isdigit():
        sys.exit(__doc__)
    run = "repos/{owner}/{repo}/actions/runs/" + args[0]
    run_url = gh("api", run, "--jq", ".html_url").strip()
    # filter=latest: one record per job, from its last attempt.
    jobs = [json.loads(line) for line in gh(
        "api", "--paginate", run + "/jobs?per_page=100&filter=latest",
        "--jq", ".jobs[] | {name, conclusion, url: .html_url}").splitlines() if line.strip()]
    if not jobs:
        sys.exit(f"ci-report: FAIL -- run {args[0]} lists no job, which is not a run that passed")
    issues = [i for i in json.loads(gh("issue", "list", "--state", "open", "--limit", "5000",
                                       "--json", "number,title"))
              if i["title"].startswith(PREFIX)]
    actions = plan(jobs, issues, run_url)
    for action, target, text in actions:
        print(f"{action}: {target}")
        if "--dry-run" in sys.argv:
            continue
        if action == "open":
            gh("issue", "create", "--title", target, "--body", text)
        elif action == "comment":
            gh("issue", "comment", str(target), "--body", text)
        else:
            gh("issue", "close", str(target), "--comment", text)
    failed = sum(1 for j in jobs if j["conclusion"] not in QUIET and j["conclusion"] != "success")
    print(f"ci-report: {len(jobs)} jobs, {failed} not passing, {len(actions)} issue action(s)"
          + (", none taken (--dry-run)" if "--dry-run" in sys.argv else ""))


if __name__ == "__main__":
    main()
