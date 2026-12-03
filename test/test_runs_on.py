#!/usr/bin/env python3
"""Regression tests for tools/runs_on.py: the two pinned macOS routes, the proof that they
route as docs/macos-runners.md says, and the lint's hold on every job's text.

THREE THINGS, EACH SHOWN ABLE TO FAIL. The forms pass the proof, and routes that were each
wrong in a way #187 met fail it. The lint accepts a form however it is laid out, and
rejects any other text. The evaluator refuses what the forms do not use.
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


def refused(label, fn):
    try:
        fn()
        check(label, False, "accepted")
    except ValueError:
        check(label, True)


KEY = "needs.scope.outputs.self_hosted_scenario"
OPTIONS = ["variable", "hosted", "self-hosted", "split"]
SC = "${{ " + runs_on.SCENARIO.replace("<SPLIT>", KEY) + " }}"
CI = "${{ " + runs_on.RUNTIME.replace("<OS>", "macos-15") + " }}"
LAB15 = "fromJSON('[\"self-hosted\",\"arthur-macos-15\"]')"
FORK = "!github.event.pull_request.head.repo.fork"
VAR = "vars.MACOS_SCENARIO_RUNNERS == 'self-hosted'"


def prove(expr, os_label="macos-15", options=(), splits=False):
    return runs_on.route_problem(expr, os_label, options, KEY, splits)


def prove_sc(expr, os_label="macos-26"):
    return prove(expr, os_label, OPTIONS, True)


print("the pinned forms route as the docs say, in every state")
for os_label in ("macos-15", "macos-26"):
    rt = "${{ " + runs_on.RUNTIME.replace("<OS>", os_label) + " }}"
    check(f"RUNTIME on {os_label}", prove(rt, os_label) is None, prove(rt, os_label))
    check(f"SCENARIO on {os_label}", prove_sc(SC, os_label) is None, prove_sc(SC, os_label))

print()
print("the proof fails a route that was wrong in a way #187 met")
RED = [
    ("GitHub's label alone", prove("macos-15")),
    ("the fork guard on the hosted branch",
     prove(f"${{{{ {VAR} && {LAB15} || {FORK} && 'macos-15' || 'macos-15' }}}}")),
    ("a variable test that picks GitHub's",
     prove(f"${{{{ {VAR} && 'macos-15' || {FORK} && {LAB15} || 'macos-15' }}}}")),
    ("a || between the guard and the lab",
     prove(f"${{{{ {VAR} && {FORK} && fromJSON('[\"macos-15\"]') || {LAB15} }}}}")),
    ("self-hosted with no arthur- label",
     prove(CI.replace('"self-hosted","arthur-macos-15"', '"self-hosted"'))),
    ("the lab whatever the variable says", prove(f"${{{{ {FORK} && {LAB15} || 'macos-15' }}}}")),
    ("a lab label for another OS", prove(CI.replace("arthur-macos-15", "arthur-macos-26"))),
    ("no GitHub fallback", prove(CI.replace(" || 'macos-15'", ""))),
    ("a hosted dispatch sent to the lab",
     prove_sc(SC.replace("(inputs.runners == 'self-hosted'", "(inputs.runners == 'hosted'"))),
    ("a split list that is read but ignored", prove_sc(SC.replace("matrix.scenario))", "'x'))"))),
    ("a scenario job that dropped its split list",
     prove_sc(SC.replace(f" || contains(fromJSON({KEY} || '[]'), matrix.scenario))", ")"))),
    ("a matrix job's lab label fixed to one OS",
     prove_sc(SC.replace("format('[\"self-hosted\",\"arthur-{0}\"]', matrix.os)",
                         "'[\"self-hosted\",\"arthur-macos-15\"]'"))),
    ("the lab for one matrix OS only",
     prove_sc(SC.replace(f"&& {FORK}", f"&& {FORK} && matrix.os == 'macos-26'"), "macos-15")),
    ("a scenario job with no fork guard", prove_sc(SC.replace(f"&& {FORK} ", ""))),
    # Only a fork whose split list names it reaches the lab here, so the proof must try
    # forks with the list set as well as unset.
    ("a split branch outside the fork guard",
     prove_sc(SC.replace(f"&& {FORK} ", "").replace(f"&& {VAR})", f"&& {VAR} && {FORK})")
              .replace("(inputs.runners == 'self-hosted'",
                       f"(inputs.runners == 'self-hosted' && {FORK}"))),
]
for label, p in RED:
    check(label, p is not None, "passed the proof")

print()
print("the lint holds every macOS job to its form, token for token")
fp = runs_on.form_problem
check("RUNTIME passes", fp(CI, False, KEY) is None, fp(CI, False, KEY))
check("RUNTIME for another label passes",
      fp(CI.replace("macos-15", "macos-26"), False, KEY) is None)
check("SCENARIO passes", fp(SC, True, KEY) is None, fp(SC, True, KEY))
check("layout is free: line breaks and spacing",
      fp(SC.replace(" && ", "\n          &&  ").replace("(", "( "), True, KEY) is None)
for label, p in [
        ("GitHub's label alone", fp("macos-15", False, KEY)),
        ("any branch added in front",
         fp(CI.replace("${{ ", f"${{{{ github.event_name == 'push' && {LAB15} || "), False, KEY)),
        ("labels that differ across the two sides",
         fp(CI.replace("arthur-macos-15", "arthur-macos-26"), False, KEY)),
        ("the fork guard moved",
         fp(f"${{{{ {VAR} && {LAB15} || {FORK} && 'macos-15' }}}}", False, KEY)),
        ("a scenario job given the runtime form", fp(CI, True, KEY)),
        ("a runtime job given the scenario form", fp(SC, False, KEY)),
        ("another job's split list", fp(SC.replace(KEY, KEY + "_x"), True, KEY)),
        ("a string's case changed", fp(CI.replace("'self-hosted'", "'Self-Hosted'"), False, KEY))]:
    check(f"rejects {label}", p is not None, "accepted")

print()
print("the evaluator reads what the forms use and refuses the rest")


def ev(expr, **ctx):
    return runs_on.evaluate(runs_on.parse(expr), ctx)


check("&& and || return an operand", ev("a && 'x' || 'y'", a="1") == "x"
      and ev("a && 'x' || 'y'", a="") == "y")
check("strings compare ignoring case", ev("a == 'Self-Hosted'", a="self-hosted") is True)
check("null is not a word", ev("a == 'hosted'", a=None) is False)
check("null equals ''", ev("a == ''", a=None) is True)
check("format() fills {0}", ev("format('a-{0}', 'b')") == "a-b")
check("contains() on an array ignores case", ev("contains(fromJSON('[\"S\"]'), 's')") is True)
# (!a) == b compares a boolean, which is refused; !(a == b) would evaluate.
refused("! binds tighter than ==", lambda: ev("!a == b", a="x", b="x"))
refused("refuses a context path it does not model", lambda: ev("github.event_name == 'x'"))
refused("refuses == between a boolean and a string", lambda: ev("a == '1'", a=True))
refused("refuses == between null and a number-like string", lambda: ev("a == '0_1'", a=None))
refused("refuses a format() brace other than {0}", lambda: ev("format('{{0}}', 'x')"))
refused("refuses contains() matching a number against a string", lambda: ev(
    "contains(fromJSON('[1]'), a)", a="1"))
for bad, why in [("a >= 'x'", "an unsupported operator"),
                 ("format('{0}' a)", "arguments with no comma"),
                 ("fromJSON('[]',)", "a trailing comma"),
                 ("fromJSON('[]', 'x')", "too many arguments"),
                 ("startsWith(a, 'x')", "an unsupported function"),
                 ("a == true", "a literal the forms do not use"),
                 ("a b", "two operands with no operator")]:
    refused(f"refuses {why}", lambda bad=bad: runs_on.parse(bad))

print()
print("the workflows as they stand: their form, and the proof on their own text")
if yaml is None:
    print("  SKIP  pyyaml not installed; tools/check_workflows.py checks the forms in lint")
else:
    for f, job, scenario_job in (("ci.yml", "query-runs", False),
                                 ("scenarios.yml", "scenario", True)):
        doc = yaml.safe_load((ROOT / ".github" / "workflows" / f).read_text())
        spec = doc["jobs"][job]
        on = doc.get("on") or doc.get(True) or {}
        opts = (((on.get("workflow_dispatch") or {}).get("inputs") or {}).get("runners")
                or {}).get("options") or []
        check(f"{f} {job} is its form", fp(spec["runs-on"], scenario_job, KEY) is None,
              fp(spec["runs-on"], scenario_job, KEY))
        labels = ((spec.get("strategy") or {}).get("matrix") or {}).get("os") or ["macos-15"]
        for label in labels:
            p = prove(spec["runs-on"], label, opts, scenario_job)
            check(f"{f} {job} on {label} routes as the docs say", p is None, p)

print()
if failures:
    print(f"runs_on: FAIL ({len(failures)})")
    sys.exit(1)
print("runs_on: PASS")
