#!/usr/bin/env python3
"""Regression tests for tools/runs_on.py, which proves each macOS job's `runs-on` routes as
docs/macos-runners.md says.

EVERY CASE BELOW WAS ONCE A WAY TO PASS IT. The first two rounds of #187's check matched
text, and CodeRabbit wrote a misrouting expression that passed each, then eight that
passed the first evaluator. Each is kept here, asserted red, beside the workflows as they
stand, asserted green: a check nothing breaks is a check nobody knows still works.
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import runs_on  # noqa: E402

try:
    import yaml
except ImportError:
    yaml = None

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)
        if detail:
            print(f"        {detail}")


def ev(expr, **ctx):
    return runs_on.evaluate(runs_on.parse(expr), ctx)


print("the evaluator, against GitHub's documented semantics")
check("&& and || return an operand", ev("a && 'x' || 'y'", a=True) == "x"
      and ev("a && 'x' || 'y'", a="") == "y")
# (!true) == 'x' is false; !(true == 'x') would be true. Booleans alone cannot tell them apart.
check("! binds tighter than ==", ev("!a == b", a=True, b="x") is False)
check("strings compare ignoring case", ev("a == 'Self-Hosted'", a="self-hosted") is True)
check("mixed types compare as numbers: true == '1'", ev("a == '1'", a=True) is True)
check("mixed types compare as numbers: null == ''", ev("a == ''", a=None) is True)
check("text against a number is NaN: 'x' != false", ev("a == false", a="x") is False)
check("format() substitutes by index", ev("format('a-{0}-{1}', 'b', 'c')") == "a-b-c")
check("contains() on an array ignores case", ev("contains(fromJSON('[\"S\"]'), 's')") is True)
for bad, why in [
        ("a >= 'x'", "an unsupported operator"),
        ("format('{0}' a)", "arguments with no comma"),
        ("fromJSON('[]',)", "a trailing comma"),
        ("fromJSON('[]', 'x')", "too many arguments"),
        ("startsWith(a, 'x')", "an unsupported function"),
        ("a b", "two operands with no operator")]:
    try:
        runs_on.parse(bad)
        check(f"refuses {why}", False, f"{bad!r} parsed")
    except ValueError:
        check(f"refuses {why}", True)
try:
    ev("github.event_name == 'push'", **{"vars.X": 1})
    check("refuses a context path it does not model", False)
except ValueError:
    check("refuses a context path it does not model", True)

KEY = "needs.scope.outputs.self_hosted_scenario"
OPTIONS = ["variable", "hosted", "self-hosted", "split"]
LAB15 = "fromJSON('[\"self-hosted\",\"arthur-macos-15\"]')"
FORK = "!github.event.pull_request.head.repo.fork"
VAR = "vars.MACOS_SCENARIO_RUNNERS == 'self-hosted'"
CI = f"${{{{ {VAR} && {FORK} && {LAB15} || 'macos-15' }}}}"
SC = ("${{ (inputs.runners == 'self-hosted' || (inputs.runners != 'hosted' && "
      f"inputs.runners != 'split' && {VAR}) || contains(fromJSON({KEY} || '[]'), "
      f"matrix.scenario)) && {FORK} && fromJSON(format('[\"self-hosted\",\"arthur-{{0}}\"]', "
      "matrix.os)) || matrix.os }}")


def problem(expr, os_label=None, options=()):
    return runs_on.route_problem(expr, os_label, options, KEY)


print()
print("the routes this repository uses, written out, pass")
check("ci.yml's shape", problem(CI) is None, problem(CI))
for os_label in ("macos-26", "macos-15"):
    check(f"scenarios.yml's shape on {os_label}", problem(SC, os_label, OPTIONS) is None,
          problem(SC, os_label, OPTIONS))

print()
print("each way a route has been wrong is red")
RED = [
    ("GitHub's label alone", "macos-15", None, ()),
    ("the fork guard on the hosted branch (CodeRabbit, round 1)",
     f"${{{{ {VAR} && {LAB15} || {FORK} && 'macos-15' || 'macos-15' }}}}", None, ()),
    ("a variable test that picks GitHub's (round 2)",
     f"${{{{ {VAR} && 'macos-15' || {FORK} && {LAB15} || 'macos-15' }}}}", None, ()),
    ("a || between the guard and the lab",
     f"${{{{ {VAR} && {FORK} && fromJSON('[\"macos-15\"]') || {LAB15} }}}}", None, ()),
    ("a second, unguarded lab label",
     f"${{{{ {VAR} && {FORK} && {LAB15} || fromJSON('[\"self-hosted\",\"arthur-macos-26\"]') }}}}",
     None, ()),
    ("self-hosted with no arthur- label", CI.replace('"arthur-macos-15"', '"x"').replace(
        '\"self-hosted\",\"x\"', '\"self-hosted\"'), None, ()),
    ("the lab whatever the variable says", f"${{{{ {FORK} && {LAB15} || 'macos-15' }}}}", None, ()),
    ("an unmodelled context, github.event_name (round 3)",
     CI.replace("${{ ", f"${{{{ github.event_name == 'pull_request' && {LAB15} || "), None, ()),
    ("fork == '1', true on GitHub (round 3)",
     CI.replace("${{ ", f"${{{{ github.event.pull_request.head.repo.fork == '1' && {LAB15} || "),
     None, ()),
    ("a hosted dispatch sent to the lab (round 3)",
     SC.replace("(inputs.runners == 'self-hosted'", "(inputs.runners == 'hosted'"), "macos-26",
     OPTIONS),
    ("a split list that names the scenario but is ignored (round 3)",
     SC.replace("matrix.scenario))", "'nothing'))"), "macos-26", OPTIONS),
    ("a lab label for another OS (round 3)", CI.replace("arthur-macos-15", "arthur-macos-26"),
     None, ()),
    ("a matrix job's lab label fixed to one OS (round 3)",
     SC.replace("format('[\"self-hosted\",\"arthur-{0}\"]', matrix.os)",
                "'[\"self-hosted\",\"arthur-macos-15\"]'"), "macos-26", OPTIONS),
    ("no GitHub fallback (round 3)", CI.replace(" || 'macos-15'", ""), None, ()),
    ("the lab for one matrix OS only (round 3)",
     SC.replace(f"&& {FORK}", f"&& {FORK} && matrix.os == 'macos-26'"), "macos-15", OPTIONS),
    ("scenarios.yml with no fork guard", SC.replace(f"&& {FORK} ", ""), "macos-26", OPTIONS),
    # Only a fork whose split list names it reaches the lab here, so forks must be tried
    # with the list set as well as unset.
    ("a split branch outside the fork guard",
     SC.replace(f"&& {FORK} ", "").replace(f"&& {VAR})", f"&& {VAR} && {FORK})")
       .replace("(inputs.runners == 'self-hosted'", f"(inputs.runners == 'self-hosted' && {FORK}"),
     "macos-26", OPTIONS),
]
for label, expr, os_label, options in RED:
    p = problem(expr, os_label, options)
    check(label, p is not None, "passed")

print()
print("the workflows as they stand")
if yaml is None:
    print("  SKIP  pyyaml not installed; tools/check_workflows.py runs them in lint")
else:
    for f, job in (("ci.yml", "query-runs"), ("scenarios.yml", "scenario")):
        doc = yaml.safe_load((ROOT / ".github" / "workflows" / f).read_text())
        spec = doc["jobs"][job]
        on = doc.get("on") or doc.get(True) or {}
        opts = (((on.get("workflow_dispatch") or {}).get("inputs") or {}).get("runners")
                or {}).get("options") or []
        for label in ((spec.get("strategy") or {}).get("matrix") or {}).get("os") or [None]:
            p = problem(spec["runs-on"], label, opts)
            check(f"{f} {job}{f' on {label}' if label else ''}", p is None, p)

print()
if failures:
    print(f"runs_on: FAIL ({len(failures)})")
    sys.exit(1)
print("runs_on: PASS")
