#!/usr/bin/env python3
"""Parse every workflow file; assert it declares a name and jobs, and that the repo files
its steps invoke actually exist.

A workflow that does not parse does not fail CI: it disappears from the checks list
entirely, so the pull request shows every remaining check green. That is worse than a
red build, and it is how a performance gate shipped without running. GitHub falls back
to displaying the filename when it cannot read `name`, which is the visible symptom.

THE SECOND CHECK EXISTS BECAUSE NOT EVERY WORKFLOW RUNS PER PULL REQUEST. scenarios.yml
runs on dispatch and on a schedule, so a step of it can reference a file that a pull
request deleted while every check on that pull request stays green. That happened:
tools/measure_payload.py was removed, scenarios.yml still called it, CI was green, and the
next scheduled matrix failed on "[Errno 2] No such file or directory" -- caught only
because the release checklist says to read the last Scenarios run before tagging.

A checklist catches that once. This catches it every time.
"""
import pathlib
import re
import sys

try:
    import yaml
except ImportError:
    print("skip: pyyaml not installed, cannot validate workflows")
    sys.exit(0)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ci_scope import (HARNESS, HARNESS_ENV, harness_jobs, job_scenarios, output_key,  # noqa: E402
                      runner_platform)
from runs_on import form_problem  # noqa: E402
import scenarios  # noqa: E402

# EVERY JOB DECLARES A BOUND, AND NO BOUND IS NEAR THE DEFAULT. GitHub's is 360 minutes,
# and an unbounded job that hangs does not fail -- it bills until the limit. 50-autonomous
# on macos-26 did that four times between 2026-10-15 and 10-18, at the macOS rate. The
# slowest job that ever succeeded here took 44 minutes (2026-09-29), so 60 is a ceiling a
# real run has room under and a hang cannot hide in. A job that calls a reusable workflow
# (`uses:`) may not declare one, so it must call one in this tree, whose own jobs are held
# to this; a remote one would inherit the default out of reach of this check.
MAX_TIMEOUT = 60

failed = False
root = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"
for path in sorted(root.glob("*.y*ml")):
    try:
        doc = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark else ""
        print(f"FAIL: {path.name} does not parse{where}: {getattr(exc, 'problem', exc)}")
        failed = True
        continue
    if not doc.get("name"):
        print(f"FAIL: {path.name} declares no name, so it lists by filename")
        failed = True
    if not doc.get("jobs"):
        print(f"FAIL: {path.name} declares no jobs, so it silently does nothing")
        failed = True
    for _name, _spec in (doc.get("jobs") or {}).items():
        if not isinstance(_spec, dict):
            continue
        if "uses" in _spec:
            if not str(_spec["uses"]).startswith("./"):
                print(f"FAIL: {path.name} job {_name!r} calls {_spec['uses']!r}, a workflow "
                      f"outside this tree, whose jobs no timeout check here reaches.")
                failed = True
            continue
        _limit = _spec.get("timeout-minutes")
        # type(), not isinstance: YAML's `true` is a bool, and a bool is an int equal to 1.
        if type(_limit) is not int or not 0 < _limit <= MAX_TIMEOUT:
            print(f"FAIL: {path.name} job {_name!r} has timeout-minutes {_limit!r}. Every "
                  f"job needs one of at most {MAX_TIMEOUT}; without it a hang bills for "
                  f"six hours instead of failing.")
            failed = True

    # Every repo-relative script a `run:` block invokes must exist. Deliberately narrow:
    # only paths under directories this repo owns, and skipped where the step is plainly
    # creating the file rather than running it.
    repo = root.parent.parent
    owned = r"(?:osquery|tools|test|bin|dist|queries|catalog)"
    steps = [s for job in doc.get("jobs", {}).values() for s in job.get("steps", [])]
    for step in steps:
        run = step.get("run", "") or ""
        for match in re.finditer(rf"(?<![\w./-])({owned}/[\w./*-]*)", run):
            ref = match.group(1).rstrip(".,;:\"'")
            # A DIRECTORY OR A GLOB MUST EXIST TOO. Both used to be skipped, so a diff over
            # `dist/` kept passing once dist/ had moved: a pathspec that matches nothing has
            # no diff.
            if ref.endswith("/") or "*" in ref:
                if not (list(repo.glob(ref.rstrip("/"))) if "*" in ref else (repo / ref).is_dir()):
                    print(f"FAIL: {path.name} step {step.get('name', '?')!r} names {ref}, "
                          f"which matches nothing, so the step reads an empty set and passes.")
                    failed = True
                continue
            if re.search(rf"(?:>|>>|-o|--output|cp\s+\S+\s+){re.escape(ref)}", run):
                continue
            if not (repo / ref).exists():
                print(f"FAIL: {path.name} step {step.get('name', '?')!r} invokes {ref}, "
                      f"which does not exist. A workflow that does not run per pull "
                      f"request fails on a schedule instead.")
                failed = True

# EVERY SCENARIO DIRECTORY IS EITHER IN THE CI MATRIX OR EXPLICITLY EXCLUDED.
#
# The matrix names scenarios as strings, and the step that runs them is templated --
# `test/scenarios/${{ matrix.scenario }}/setup.sh` -- so the path check above cannot see
# them. That gap let a DELETED scenario sit in the matrix, where CI would have failed
# trying to run it, and let a scenario exist with no CI coverage at all. The second is the
# worse one: it looked tested, because a local VM run had passed it.
EXCLUDED = {
    "90-demo-fleet": "a demo fleet, not a regression test: it installs the whole catalogue "
                     "to populate a walkthrough, and asserts breadth rather than an identifier",
}
# The recording step must pass --platform, --os and --arch. Without them the step still
# succeeds and still writes an observation -- just one that cannot say which platform
# produced it, which is the entire reason the os matrix axis exists. That is exactly how it shipped: the edit
# adding the flags aborted, the matrix edit landed, and eleven CI runs recorded no platform
# at all while looking perfectly healthy.
#
# EVERY RECORDING STEP, not the first one. This checked `_sc.index("--record")` -- the
# first occurrence only -- while three jobs record: macOS, Linux and Fedora. A flag dropped
# from the second or third was invisible to it, which is the same shape as the bug it was
# written for. Anchored on the invocation rather than the bare flag, because the commit
# message at the foot of the collect job also contains the words "--record".
_repo = root.parent.parent
# The harness scripts record too, from inside the container, so their text is held to the
# same three flags as the workflow's own steps.
_sc = "\n".join([(root / "scenarios.yml").read_text()]
                + [(_repo / h).read_text() for h in HARNESS.values() if (_repo / h).exists()])
# A QUOTED OUTPUT PATH COUNTS TOO. `\S+\.json` alone could not span the Windows step's
# "$(cygpath -u "$RUNNER_TEMP")/out.json", so that step was never checked and dropping its
# --platform passed. The .json argument stays required: without it, the commit message
# above and run-linux.sh's comment "agent_status.py --record writes" would match.
_steps = [m.end() for m in re.finditer(
    r'agent_status\.py --record (?:"[^\n]*?\.json"|\S+\.json)', _sc)]
if not _steps:
    print("FAIL: scenarios.yml records no observations at all. Coverage would freeze at "
          "whatever is committed, while every run looked green.")
    failed = True
for _n, _at in enumerate(_steps, 1):
    _step = _sc[_at:][:400]
    # --platform last of the four: the macOS step omitted it for months, and
    # tools/observations.py filled it in from the scenario until a record had to carry it.
    for _flag in ("--os", "--arch", "--run-id", "--platform"):
        if _flag not in _step:
            print(f"FAIL: scenarios.yml recording step {_n} of {len(_steps)} omits "
                  f"{_flag}. The step succeeds and writes a record that cannot say which "
                  f"platform or which run produced it -- which is the whole point of the "
                  f"os matrix axis, and of being able to prove an identifier was once "
                  f"real after CI stops reproducing it.")
            failed = True
    # --out, and never into test/scenarios/: only collect adds to the committed record.
    # agent_status refuses both at run time; this says so before a matrix is spent on it.
    # The rest of the line, not one word: Windows quotes a path that holds a space.
    _out = re.search(r'--out ([^\n]+)', _step)
    if not _out or "test/scenarios" in _out.group(1):
        print(f"FAIL: scenarios.yml recording step {_n} of {len(_steps)} "
              f"{'writes into test/scenarios/' if _out else 'omits --out'}. A run's record "
              f"goes beside the run and is uploaded; only collect adds to the committed one.")
        failed = True

_doc = yaml.safe_load((root / "scenarios.yml").read_text())

# AN UPLOAD FROM test/scenarios/ SHIPS THE COMMITTED FILE, not this run's record. That was
# the old shape, and every upload then carried a copy of every other runner's records.
for _job, _spec in _doc["jobs"].items():
    for _s in _spec.get("steps", []):
        if "upload-artifact" in str(_s.get("uses", "")) \
                and "test/scenarios" in str((_s.get("with") or {}).get("path", "")):
            print(f"FAIL: scenarios.yml job {_job!r} uploads {_s['with']['path']}, the "
                  f"committed record. Upload the --out file the recording step wrote.")
            failed = True

# EVERY JOB'S MATRIX, NOT ONE NAMED JOB.
#
# This used to read jobs.scenario.strategy.matrix.scenario and nothing else. The moment a
# second job existed -- and Linux needs two, because `container:` applies per job -- every
# scenario under them would have been invisible to the on-disk check below. That is the
# direction this comment already calls "the worse one": it looks tested.
#
# READ BY ci_scope.job_scenarios, the function the scope job uses to decide which jobs get
# outputs, so the two cannot disagree about which jobs run scenarios. A HARNESS JOB LISTS
# NONE: it declares `env: SCENARIO_PLATFORM:` and runs that platform's whole tree through
# the harness, so its set here is read off the tree, and every check below that holds a
# matrix job to its list holds a harness job to the tree.
_jobs = {_job: set(_names) for _job, _names in job_scenarios(_doc).items()}
_harness = harness_jobs(_doc)
_matrix = set().union(*_jobs.values()) if _jobs else set()
for _job, _plat in sorted(_harness.items()):
    _script = HARNESS.get(_plat)
    _runs = " ".join(str(_s.get("run", "") or "") for _s in _doc["jobs"][_job].get("steps", []))
    if not _script or _script not in _runs:
        print(f"FAIL: scenarios.yml job {_job!r} declares {HARNESS_ENV}={_plat!r} but no step "
              f"runs {_script or 'a harness for that platform'}. The scope job would hand it "
              f"names it never runs.")
        failed = True
for _name in sorted(set(EXCLUDED) & _matrix):
    print(f"FAIL: {_name} is EXCLUDED by name and a job runs it anyway: {EXCLUDED[_name]}")
    failed = True

# A DISPATCH THAT NAMES SCENARIOS MUST REACH THE SCOPE TOOL. The input is declared under
# `on:` and consumed by the scope step's --only; declared without being consumed, a
# dispatch with names would silently run everything, which is the shape of failure this
# file exists for.
_trig = _doc.get("on") or _doc.get(True) or {}
_inputs = ((_trig.get("workflow_dispatch") or {}).get("inputs") or {})
_scope_run = " ".join(str(_s.get("run", "") or "")
                      for _s in (_doc["jobs"].get("scope") or {}).get("steps", []))
if ("scenarios" in _inputs) != ("--only" in _scope_run):
    print("FAIL: scenarios.yml declares a `scenarios` dispatch input without passing it to "
          "ci_scope.py --only, or the other way round. Names given on a dispatch would run "
          "everything, or nothing could be named.")
    failed = True

# A DRAFT RUNS NO SCENARIO, SO LEAVING DRAFT MUST START THEM. Three things move together:
# the scope step passes `--draft`, its env reads the pull request's `draft`, and `on:`
# lists `ready_for_review`, the event a pull request marked ready sends. With the flag and
# without the event, that pull request runs no scenario until its next push, under a list
# of checks that is all green.
_draft = {
    "the scope step passes --draft to ci_scope.py": "--draft" in _scope_run,
    "the scope step's env reads github.event.pull_request.draft": any(
        "github.event.pull_request.draft" in str(_v)
        for _s in (_doc["jobs"].get("scope") or {}).get("steps", [])
        for _v in (_s.get("env") or {}).values()),
    "on.pull_request.types lists ready_for_review":
        "ready_for_review" in ((_trig.get("pull_request") or {}).get("types") or []),
}
if len(set(_draft.values())) > 1:
    print("FAIL: scenarios.yml holds a draft pull request's scenarios back by halves. True: "
          + "; ".join(_k for _k, _v in _draft.items() if _v) + ". Not true: "
          + "; ".join(_k for _k, _v in _draft.items() if not _v) + ". All three or none.")
    failed = True

_on_disk = {d.name for d in (repo / "test" / "scenarios").iterdir() if d.is_dir()}
for _name in sorted(_matrix - _on_disk):
    print(f"FAIL: scenarios.yml runs {_name!r}, which is not a directory under "
          f"test/scenarios/. CI would fail trying to run it.")
    failed = True
for _name in sorted(_on_disk - _matrix - set(EXCLUDED)):
    print(f"FAIL: test/scenarios/{_name}/ is not in the scenarios.yml matrix and is not "
          f"EXCLUDED. It would never run in CI, while looking tested to anyone who ran it "
          f"locally.")
    failed = True

# The pairing, in the direction that matters: a scenario's declared platform must match
# the platform of every job that lists it, read off the job's runner rather than assumed. A
# scenario under a job whose runner cannot host it is the failure a flat set check cannot
# see: the name is present, the suite looks complete, and every run of it skips.
for _job, _names in sorted(_jobs.items()):
    _plat = runner_platform(_doc["jobs"][_job])
    if _plat is None:
        print(f"FAIL: scenarios.yml job {_job!r} has a scenario matrix but no runner this "
              f"check can read a platform from. Add the label or the container image.")
        failed = True
        continue
    for _name in sorted(_names & _on_disk):
        if not (repo / "test" / "scenarios" / _name / "expected.json").exists():
            continue
        try:
            _want = scenarios.field(_name, "platform", repo / "test" / "scenarios")
        except ValueError as exc:
            print(f"FAIL: {exc}")
            failed = True
            continue
        if _want != _plat:
            print(f"FAIL: {_name} declares platform {_want!r} but job {_job!r} runs on "
                  f"{_plat}. It would skip on every run while looking scheduled.")
            failed = True

# THE FIRST macOS LABEL MUST HOST EVERY macOS SCENARIO. A pull request runs that label
# alone (tools/ci_scope.py, `--event pull_request`), and the job's runnable gate SKIPS,
# green, a scenario whose requires.json `min_macos` the runner cannot meet. So a scenario
# whose floor only a later label clears would never run on a pull request while looking
# scheduled: the failure the pairing above exists to catch, one axis over. A label this
# cannot read as a version is not known to host anything, and fails the same way.
for _job, _names in sorted(_jobs.items()):
    _spec = _doc["jobs"][_job]
    _labels = [str(_l) for _l in (((_spec.get("strategy") or {}).get("matrix") or {}).get("os") or [])
               if "macos" in str(_l)]
    if not _labels:
        continue
    _m = re.fullmatch(r"macos-(\d+)", _labels[0])
    if not _m:
        print(f"FAIL: scenarios.yml job {_job!r} lists {_labels[0]!r} first, which this check "
              f"cannot read as a macOS version, and a pull request runs the first label alone.")
        failed = True
        continue
    for _name in sorted(_names & _on_disk):
        # THROUGH tools/scenarios.py, which refuses a floor that is not an integer macOS
        # version: the job's runnable gate and test/run.sh compare it with the shell's `-lt`,
        # which errors on anything else and reads as "runnable". A `false` or `null` floor
        # is refused there rather than read as none.
        try:
            _need = scenarios.field(_name, "requires.min_macos", repo / "test" / "scenarios")
        except (ValueError, OSError) as exc:
            print(f"FAIL: {exc}")
            failed = True
            continue
        if _need > int(_m.group(1)):
            print(f"FAIL: {_name} needs macOS {_need}, and a pull request runs job {_job!r} on "
                  f"{_labels[0]} alone, where it would skip. List a label that hosts it first.")
            failed = True

# A `deep: true` SCENARIO MUST BE UNDER A JOB THAT RUNS THE DEEP ARTIFACT, and a job that
# runs it must have one.
#
# `image` rows come from osquery/dist/discovery-deep.sql and from nowhere else -- no composed
# artifact carries containers.sql, because it is `expensive`. So a deep scenario listed
# under a job whose query step runs only the composed artifact fails on the image count,
# on a runner, with a message about a row count rather than about the artifact. This moves
# it to lint, where the person who moved the scenario can see why.
#
# The reverse is checked too: a `--deep` branch no scenario reaches is payload nobody can
# read, which is what happened to the retired `model` branch and to the dropped `ext` kind.
for _job, _names in sorted(_jobs.items()):
    _runs = " ".join(_s.get("run", "") or "" for _s in _doc["jobs"][_job].get("steps", []))
    # A harness job honours whatever its harness does, so the branch is read off that file.
    if _job in _harness and (_repo / HARNESS.get(_harness[_job], "")).is_file():
        _runs += " " + (_repo / HARNESS[_harness[_job]]).read_text()
    _honours = "--deep" in _runs
    _deep, _ext, _sched = set(), set(), set()
    for _name in sorted(_names & _on_disk):
        try:
            if scenarios.field(_name, "deep", repo / "test" / "scenarios"):
                _deep.add(_name)
            if scenarios.field(_name, "osquery_extension", repo / "test" / "scenarios"):
                _ext.add(_name)
            if scenarios.field(_name, "scheduled", repo / "test" / "scenarios"):
                _sched.add(_name)
        except (ValueError, OSError):
            pass  # refused, and reported, by the platform check above
    # THE SAME BOTH WAYS FOR AN EXTENSION. Its rows come only through osquery/bin/discover
    # --extension, so a scenario that installs one under a job that runs the composed
    # artifact alone would fail on its `mcp` count, on a runner.
    if _ext and "--extension" not in _runs:
        print(f"FAIL: {', '.join(sorted(_ext))} declare osquery_extension, and job {_job!r} "
              f"never runs osquery/bin/discover --extension.")
        failed = True
    if "--extension" in _runs and not _ext:
        print(f"FAIL: scenarios.yml job {_job!r} runs discover --extension and no scenario it "
              f"lists declares osquery_extension -- a branch nothing reaches.")
        failed = True
    for _name in sorted(_deep):
        if not _honours:
            print(f"FAIL: {_name} declares \"deep\": true but job {_job!r} runs only the "
                  f"composed artifact. It would fail on the image count instead of here.")
            failed = True
    if _honours and not _deep:
        print(f"FAIL: scenarios.yml job {_job!r} runs the deep artifact and no scenario it "
              f"lists declares \"deep\": true -- a branch nothing reaches.")
        failed = True
    # THE SAME PAIR FOR `scheduled: true` AND `--write`. osquery/dist/projects.sql reaches a
    # scenario only through osquery/bin/discover --write, so a scheduled scenario under a
    # job that runs only the composed artifact fails on a `pip` count on a runner, and a
    # `--write` step no scenario reaches is the projects walk running for nobody.
    _writes = "--write" in _runs
    for _name in sorted(_sched):
        if not _writes:
            print(f"FAIL: {_name} declares \"scheduled\": true but job {_job!r} never runs "
                  f"osquery/bin/discover --write. It would fail on a row count instead of here.")
            failed = True
    if _writes and not _sched:
        print(f"FAIL: scenarios.yml job {_job!r} runs osquery/bin/discover --write and no "
              f"scenario it lists declares \"scheduled\": true -- a branch nothing reaches.")
        failed = True

# EVERY SCENARIO MATRIX READS ITS OWN EXCLUSION, which tools/ci_scope.py writes per job,
# AND EVERY HARNESS JOB READS ITS OWN LIST OF NAMES. A job that does not runs its whole
# list on every pull request -- not broken, not red, only billed -- and one whose `skip_`
# the scope job does not export never skips. The condition is compared WHOLE:
# `always() || <the clause>` contains the clause and defeats it, running a matrix whose
# every row was excluded.
_scope_out = (_doc["jobs"].get("scope") or {}).get("outputs") or {}
for _job in sorted(_jobs):
    _spec = _doc["jobs"][_job]
    _skip = output_key("skip", _job)
    _select = output_key("run" if _job in _harness else "exclude", _job)
    for _key in (_skip, _select):
        if _scope_out.get(_key) != f"${{{{ steps.scope.outputs.{_key} }}}}":
            print(f"FAIL: scenarios.yml's scope job does not export {_key!r}, which job "
                  f"{_job!r} reads.")
            failed = True
    if _job in _harness:
        _text = " ".join(str(_s.get("run", "") or "") + " " + str(_s.get("env", "") or "")
                         for _s in _spec.get("steps", []))
        if f"needs.scope.outputs.{_select}" not in _text:
            print(f"FAIL: scenarios.yml job {_job!r} never passes {_select!r} to its harness. "
                  f"It would run every scenario on every pull request.")
            failed = True
    else:
        _excl = ((_spec.get("strategy") or {}).get("matrix") or {}).get("exclude")
        _want = f"${{{{ fromJSON(needs.scope.outputs.{_select} || '[]') }}}}"
        if _excl != _want:
            print(f"FAIL: scenarios.yml job {_job!r} has matrix exclude {_excl!r}, not "
                  f"{_want!r}. It would run every scenario it lists on every pull request.")
            failed = True
    _if = " ".join(str(_spec.get("if")).split())
    _want_if = (f"needs.scope.outputs.runtime == 'true' && "
                f"needs.scope.outputs.{_skip} != 'true'")
    if _if != _want_if:
        print(f"FAIL: scenarios.yml job {_job!r} has `if: {_if}`, not `{_want_if}`. "
              f"With every scenario excluded, its matrix is empty.")
        failed = True

# EVERY macOS MATRIX JOB READS ITS OWN SPLIT, which tools/ci_scope.py writes per job under
# MACOS_SCENARIO_RUNNERS=split. A `runs-on` that reads a key the scope job does not export
# sees an empty list, keeps every scenario on GitHub's runners and stays green.
for _job in sorted(_jobs):
    _spec = _doc["jobs"][_job]
    _os = ((_spec.get("strategy") or {}).get("matrix") or {}).get("os") or []
    if _job in _harness or not any("macos" in str(_l) for _l in _os):
        continue
    _key = output_key("self_hosted", _job)
    if _scope_out.get(_key) != f"${{{{ steps.lab.outputs.{_key} }}}}":
        print(f"FAIL: scenarios.yml's scope job does not export {_key!r} from its `lab` "
              f"step, which job {_job!r} reads to split its scenarios between runner pools.")
        failed = True
    if f"fromJSON(needs.scope.outputs.{_key} || '[]')" not in str(_spec.get("runs-on")):
        print(f"FAIL: scenarios.yml job {_job!r} does not read {_key!r} in its `runs-on`. "
              f"Under MACOS_SCENARIO_RUNNERS=split it would send nothing to our own Macs.")
        failed = True

# EVERY INPUT THE GENERATED DOC IS BUILT FROM MUST BE IN docs.yml's PATH TRIGGER.
#
# THIS IS THE ONE THAT FAILS BY GOING QUIET, which is this repo's characteristic failure mode.
# docs/agents.md is regenerated by a push-triggered workflow with a `paths:` filter. If an
# input is missing from that filter, the doc simply stops being regenerated when that input
# changes -- no error, no red build, just a page that describes a catalog which has moved
# on. `--check` in lint catches the drift eventually, but only once someone happens to
# change something else that IS in the filter.
_docs = root / "docs.yml"
if _docs.exists():
    _dd = yaml.safe_load(_docs.read_text())
    # `on` is parsed by PyYAML as the boolean True, which is a YAML 1.1 quirk worth
    # knowing before debugging a KeyError here.
    _trig = _dd.get("on") or _dd.get(True) or {}
    _paths = ((_trig.get("push") or {}).get("paths")) or []
    # Read the inputs off agent_status.py rather than listing them here, so this check
    # cannot fall behind the thing it checks.
    _st = (repo / "tools" / "agent_status.py").read_text()
    _needed = set()
    for _m in re.finditer(r'ROOT\s*/\s*"([^"]+)"(?:\s*/\s*"([^"]+)")?(?:\s*/\s*"([^"]+)")?',
                          _st):
        _parts = [x for x in _m.groups() if x]
        if _parts and _parts[0] in ("catalog", "docs", "test", "bin"):
            _needed.add("/".join(_parts))
    for _need in sorted(_needed):
        # docs/agents.md and docs/limits.md are the OUTPUTS, and docs/ is deliberately
        # excluded from the trigger so the commit this workflow pushes does not re-trigger it.
        if _need.startswith(("docs/agents.md", "docs/limits.md")):
            continue
        # Compare on the LITERAL prefix of each trigger path -- everything up to its
        # first glob -- so `test/scenarios/*/expected.json` is understood to cover
        # `test/scenarios`, and `catalog/**` to cover `catalog/catalog.yaml`. Either
        # direction counts: the trigger may be broader than the input or narrower.
        _covered = False
        for pth in _paths:
            _lit = str(pth).split("*")[0].rstrip("/")
            if _lit and (_need.startswith(_lit) or _lit.startswith(_need)):
                _covered = True
                break
        if not _covered:
            print(f"FAIL: docs.yml's path trigger does not cover {_need!r}, which "
                  f"tools/agent_status.py reads to render docs/agents.md. The doc would "
                  f"silently stop being regenerated when that file changes.")
            failed = True

# --- every stated asset list, against what release.yml actually uploads --------------------
# A CHECKLIST CATCHES THAT ONCE; THIS CATCHES IT EVERY TIME -- the same argument as the trigger
# check above, and it has already been paid for. The skill told a releaser to expect NINE assets
# and to treat a missing one as a broken release; the one-file bundles made it eleven and nothing
# said so. check_doc_numbers.py reads README, CLAUDE and CONTRIBUTING and checks CATALOG numbers,
# and no gate reads .claude/ at all -- so the one number a releaser verifies the release against
# was the one number nothing derived.
_NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
             "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
             "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18}
# root is .github/workflows, so the repo root is two up. This read root.parent and the
# block skipped itself in silence -- the shape it exists to catch, found by mutating the
# count and watching the gate stay green.
#
# TWO FILES STATE THE LIST NOW, AND NEITHER MAY BE THE STALE ONE. README grew a section
# telling a reader which of the attached files they actually need, after four of the eleven
# -- discovery-deep.sql, ai-detection-spec.conf and both bundles -- turned out to be named
# nowhere in it. That section's count is the same claim as the skill's and goes stale the
# same way, and check_doc_numbers.py gates only `agents`, `identifiers`, `scenarios` and
# `blind spots`, so "assets" was outside every gate in the tree. Same phrasing, same
# derivation, one loop: a file that states a count must state the list that backs it.
_rel = root / "release.yml"
# The label is what a failure calls the file, because "the release skill" stopped being the
# answer the moment README made the same claim. A MISSING claimant FAILS rather than skips:
# silently skipping is the bug recorded above, and both of these are checked in.
_claimants = [(root.parent.parent / ".claude" / "skills" / "release" / "SKILL.md",
               "the release skill"),
              (root.parent.parent / "osquery" / "README.md", "osquery/README.md")]
if _rel.exists():
    _run = ""
    for _job in (yaml.safe_load(_rel.read_text()) or {}).get("jobs", {}).values():
        for _step in _job.get("steps", []):
            if "gh release upload" in str(_step.get("run", "")):
                _run = str(_step["run"])
    # Basenames, because a claimant names what lands on the release page and the workflow names
    # where each file came from -- artifacts/ai-detection-spec-darwin.sh uploads as its own name.
    _uploaded = {t.rsplit("/", 1)[-1]
                 for t in re.findall(r"[\w./-]+\.(?:sql|conf|yaml|yml|sh|json|ps1|pem)\b", _run)}
    # A script with no extension. The lookahead keeps bin/discover.ps1, already taken whole
    # above, from being counted a second time as bin/discover.
    _uploaded |= {t.rsplit("/", 1)[-1] for t in re.findall(r"\bbin/[\w-]+(?![\w.-])", _run)}
    if not _run:
        print("FAIL: release.yml has no step running `gh release upload`. The release skill and "
              "README both tell a reader to check the attached assets against a list; nothing "
              "produces them any more.")
        failed = True
    else:
        for _path, _label in _claimants:
            if not _path.exists():
                print(f"FAIL: {_label} is missing, and it states the asset list a reader "
                      f"checks a published release against.")
                failed = True
                continue
            _claim = re.search(r"\*\*(\w+) assets\*\*(.*?)\.\n", _path.read_text(), re.S)
            if not _claim:
                print(f"FAIL: {_label} no longer states an asset count. It is the check a "
                      f"reader runs against a published release; derive it or drop the claim.")
                failed = True
                continue
            _word = _claim.group(1).lower()
            _said = _NUMWORDS.get(_word, int(_word) if _word.isdigit() else None)
            _named = set(re.findall(r"`([\w.-]+)`", _claim.group(2)))
            if _named != _uploaded:
                print(f"FAIL: {_label} names assets release.yml does not upload, or misses "
                      f"some: only in {_label} {sorted(_named - _uploaded)}, only in the "
                      f"workflow {sorted(_uploaded - _named)}.")
                failed = True
            elif _said != len(_uploaded):
                print(f"FAIL: {_label} says {_claim.group(1)!r} assets and release.yml uploads "
                      f"{len(_uploaded)}. A reader checks a published release against that "
                      f"number.")
                failed = True

# --- EVERY EXPENSIVE JOB ON A PULL REQUEST IS GATED BY THE SCOPE JOB ---------------------
#
# The scenario matrix bills ten minutes for a macOS job that ran for nine seconds, and a
# pull request that edits only prose cannot change what osqueryi finds on a Mac. The
# `scope` job answers that once and the expensive jobs read its output; the rule itself is
# tools/ci_scope.py.
#
# THIS CHECK EXISTS BECAUSE THE GATE IS OPT-IN PER JOB, which makes forgetting it the
# default. A new macOS job added without `needs: scope` is not broken and not red: it
# simply runs on every README edit forever, and the only symptom is a bill. That is the
# same shape as a `kind` missing from KIND_ROUTES -- invisible, and green.
#
# EXPENSIVE IS DERIVED, NOT LISTED: a job is expensive if it runs on macOS or Windows, or if
# one of its steps installs osquery. All are read off the job, so a job cannot escape by being
# named something this file has not heard of.
def _expensive(spec):
    labels = (((spec.get("strategy") or {}).get("matrix") or {}).get("os") or [])
    runner = " ".join([str(spec.get("runs-on", ""))] + [str(x) for x in labels])
    if "macos" in runner:
        return "it runs on macOS, which bills at ten times the Linux rate"
    if "windows" in runner:
        return "it runs on Windows, which bills at twice the Linux rate"
    if any("pkg.osquery.io" in (s.get("run", "") or "") for s in spec.get("steps", [])):
        return "it installs osquery, so it needs a runner rather than a static check"
    if isinstance(spec.get("env"), dict) and spec["env"].get(HARNESS_ENV):
        return "it runs a scenario harness, which installs osquery in every container"
    return None


for path in sorted(root.glob("*.y*ml")):
    try:
        doc = yaml.safe_load(path.read_text())
    except yaml.YAMLError:
        continue  # already reported at the top of this file
    trig = doc.get("on") or doc.get(True) or {}
    if not isinstance(trig, dict) or "pull_request" not in trig:
        continue  # release.yml and docs.yml do not run per pull request
    # `types:` REPLACES GITHUB'S DEFAULT THREE, it does not add to them. A list without
    # `synchronize` runs nothing when a commit is pushed to the pull request, and no check
    # goes red to say so.
    types = (trig.get("pull_request") or {}).get("types")
    if types is not None:
        types = [types] if isinstance(types, str) else list(types)
        gone = sorted({"opened", "synchronize", "reopened"} - set(types))
        if gone:
            print(f"FAIL: {path.name} lists pull_request types without {', '.join(gone)}. "
                  f"A list replaces GitHub's defaults, so the workflow no longer runs on "
                  f"{'that event' if len(gone) == 1 else 'those events'}.")
            failed = True
    jobs = doc.get("jobs") or {}
    costly = {n: why for n, s in jobs.items() if (why := _expensive(s))}
    if costly and "scope" not in jobs:
        print(f"FAIL: {path.name} runs {sorted(costly)} on every pull request and has no "
              f"`scope` job to gate them. A documentation-only change would pay for all "
              f"of them.")
        failed = True
        continue
    for name, why in sorted(costly.items()):
        spec = jobs[name]
        needs = spec.get("needs") or []
        needs = [needs] if isinstance(needs, str) else list(needs)
        cond = str(spec.get("if") or "")
        if "scope" not in needs or "needs.scope.outputs.runtime" not in cond:
            print(f"FAIL: {path.name} job {name!r} is expensive ({why}) and is not gated "
                  f"on the scope job. Add `needs: scope` and "
                  f"`if: needs.scope.outputs.runtime == 'true'`, or it runs on every "
                  f"documentation-only pull request and nothing goes red to say so.")
            failed = True
    # A job that depends on a gated one must be gated too, or `always()` runs it against
    # nothing -- which is how the coverage gate would come to pass having judged nothing.
    for name, spec in sorted(jobs.items()):
        needs = spec.get("needs") or []
        needs = [needs] if isinstance(needs, str) else list(needs)
        if name in costly or not (set(needs) & set(costly)):
            continue
        if "needs.scope.outputs.runtime" not in str(spec.get("if") or ""):
            print(f"FAIL: {path.name} job {name!r} depends on the gated job(s) "
                  f"{sorted(set(needs) & set(costly))} without reading the scope gate "
                  f"itself. When they skip it still runs, on whatever they did not "
                  f"produce.")
            failed = True


# EVERY LINUX IMAGE A SCENARIO JOB PULLS IS A COPY linux-images.yml MAKES. A job that pulls
# from an upstream registry is rationed by every other runner's pulls, which is how jobs
# died before running a scenario (linux-images.yml has the dates). And a label the copy job
# stopped copying keeps its last copy on ghcr.io, so a job listing it would pass on an image
# nothing refreshes. Both ends are pinned to one form, not interpreted: the copy job writes
# to COPY_REF and each Linux harness job pulls it, so moving either one alone fails here.
COPY_REF = "ghcr.io/arthur-ai/ai-detection-spec/linux-base:${{ matrix.label }}"
_copy_path = root / "linux-images.yml"
try:
    _copy_job = (yaml.safe_load(_copy_path.read_text()).get("jobs") or {}).get("copy") or {}
    _copied = {str(_e.get("label")) for _e in
               ((_copy_job.get("strategy") or {}).get("matrix") or {}).get("include") or []}
    _copy_to = (_copy_job.get("env") or {}).get("COPY")
except (OSError, yaml.YAMLError, AttributeError):
    _copied, _copy_to = set(), None
if not _copied:
    print(f"FAIL: {_copy_path.name} copies no image under jobs.copy.strategy.matrix.include, "
          f"so no Linux scenario job has an image it may pull.")
    failed = True
if _copy_to != COPY_REF:
    print(f"FAIL: {_copy_path.name} job 'copy' writes to {_copy_to!r}, not {COPY_REF}, the "
          f"image every Linux scenario job pulls. Move both, and this check, together.")
    failed = True
for _job, _plat in sorted(_harness.items()):
    if _plat != "linux":
        continue
    _spec = _doc["jobs"][_job]
    _pulls = [str(_s["env"]["LINUX_IMAGE"]) for _s in _spec.get("steps", [])
              if isinstance(_s.get("env"), dict) and "LINUX_IMAGE" in _s["env"]]
    if _pulls != [COPY_REF]:
        print(f"FAIL: scenarios.yml job {_job!r} pulls {_pulls}, not {COPY_REF}, a copy "
              f"{_copy_path.name} makes.")
        failed = True
    # The matrix is exactly a list of labels. An `include` beside it adds a leg whose label
    # this check would not read, and an expression is not known until the run.
    _image_matrix = (_spec.get("strategy") or {}).get("matrix")
    _labels = _image_matrix.get("label") if isinstance(_image_matrix, dict) else None
    if (not isinstance(_image_matrix, dict) or set(_image_matrix) != {"label"}
            or not isinstance(_labels, list) or not _labels):
        print(f"FAIL: scenarios.yml job {_job!r} has matrix {_image_matrix!r}. It must be exactly "
              f"`label: [<label>, ...]`, so that every image it pulls is one this check reads.")
        failed = True
        _labels = []
    for _label in sorted({str(_l) for _l in _labels} - _copied):
        print(f"FAIL: scenarios.yml job {_job!r} lists {_label!r}, which {_copy_path.name} "
              f"does not copy. Add it there first and let a run on main copy it.")
        failed = True


# EVERY macOS JOB FOLLOWS MACOS_SCENARIO_RUNNERS (docs/macos-runners.md). A job that names
# GitHub's label alone stays on GitHub's runners when the variable says `self-hosted`, and
# nothing goes red: `Runtime on macOS` sat on macos-15 that way after every scenario moved.
# So every macOS job's `runs-on` is one of the two forms tools/runs_on.py pins, which
# test/test_runs_on.py proves route as the docs say; its docstring says why the text is
# pinned rather than interpreted.
for path in sorted(root.glob("*.y*ml")):
    try:
        doc = yaml.safe_load(path.read_text())
    except yaml.YAMLError:
        continue  # already reported at the top of this file
    for name, spec in sorted((doc.get("jobs") or {}).items()):
        if runner_platform(spec) != "darwin":
            continue
        # A scenario job takes the form that reads its split list: the same jobs the split
        # check above holds to reading one, from job_scenarios.
        scenario_job = path.name == "scenarios.yml" and name in _jobs and name not in _harness
        problem = form_problem(spec.get("runs-on", ""), scenario_job,
                               f"needs.scope.outputs.{output_key('self_hosted', name)}")
        if problem:
            print(f"FAIL: {path.name} job {name!r} runs on macOS and its `runs-on` {problem}.")
            failed = True


if not failed:
    print(f"workflows: ok, {len(list(root.glob('*.y*ml')))} parse and declare jobs, "
          f"every referenced path exists, {len(_matrix)} scenarios across "
          f"{len(_jobs)} job(s) in CI ({len(EXCLUDED)} excluded by name)")
sys.exit(1 if failed else 0)
