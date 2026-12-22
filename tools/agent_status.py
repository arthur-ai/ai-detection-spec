#!/usr/bin/env python3
"""Report every agent in the catalog and what evidence backs it.

GENERATED, NEVER HAND-MAINTAINED. A hand-written coverage table is a second copy of
the catalog that drifts from the first, and this repo's whole argument is that a
plausible-looking wrong answer is the expensive kind. Everything here is read off
catalog/catalog.yaml, test/fixtures/ and test/scenarios/ at the moment it runs.

COVERAGE MEANS ONE THING: a CI scenario installed the real software and the classifier
found it. That is the only evidence that survives an identifier taken from a vendor's
own metadata, which is the failure this catalog was built around.

A hand-written fixture proves the MATCHER and credits no coverage, because nothing on a
row says whether a machine ever produced it. Only a scenario's observed.json, recorded
from a named CI run, can. An identifier with neither is named rather than hidden.
"""
import collections
import importlib.machinery      # NOT implied by importlib.util. Importing only .util
import importlib.util              # left importlib.machinery resolvable on a developer Mac,
                                   # where something else had already imported it, and
                                   # AttributeError on a clean runner -- which is where it
                                   # failed: every scenario job, in the recording step.
import json
import os
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Import the shipping matcher rather than reimplementing its normalisation. image_repo()
# records four rules read off real rows; a second copy here would drift from it silently,
# and this file would then report coverage the classifier does not actually have.
_spec = importlib.util.spec_from_loader(
    "classify", importlib.machinery.SourceFileLoader("classify", str(ROOT / "bin" / "classify")))
classify_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(classify_mod)

# THE ROUTE VOCABULARY COMES FROM catalog/routes.yaml, not from three lists here.
#
# EXACT_KINDS, GLOB_ROUTES and ALL_ROUTES used to sit at this spot -- three of the five
# hardcoded copies that had to agree with bin/classify and test/lint.sh. ALL_ROUTES also
# fixed the report's column order, which is now the registry's declaration order, so the
# page and the matcher cannot disagree about what a route even is.
# THE SCENARIOS ROOT, named once. It was written out six times, and one of those spellings
# gates whether record() merges with a committed observation and runs the coverage shrink
# guard at all -- so the guard could not be tested, because a test had nowhere to put a
# fixture that record() would accept as a scenario. test/test_matcher.py repoints this.
SCENARIOS = ROOT / "test" / "scenarios"
sys.path.insert(0, str(ROOT / "tools"))
import observations as _observations  # noqa: E402
import scenarios as _scenarios  # noqa: E402

ROUTES = classify_mod.load_routes()
REGISTRY = classify_mod.Registry(ROUTES)
# Declaration order, which is what the report renders in.
ALL_ROUTES = list(ROUTES["routes"])
# Routes that can only ever be credited at ROUTE level, never per value: a prefix or a
# path glob tells you the route fired, not which of its values did. `GLOB_ROUTES` was the
# old name and it under-described itself -- launchd_prefixes is a prefix, not a glob.
ROUTE_LEVEL_ONLY = {n for n, m in REGISTRY.match.items()
                    if m == "prefix" or m.startswith("home-")}
# Routes whose values are compared normalised (SPEC.md 6.4.3), so a row credits the value
# through image_repo(). By mode, not by the name `images`: `container_images` shares it.
NORMALISED = {n for n, m in REGISTRY.match.items() if m == "exact-normalised"}


def _key(route, value):
    return classify_mod.image_repo(value) if route in NORMALISED else value


def replay(paths, catalog):
    """Classify rows from `paths` and record what each finding was matched ON.

    Not merely that an agent was found -- which identifier proved it. An evidence row
    carries the raw row, so the identifier is recovered by kind: the exact kinds compare
    whole, images normalise through the shipping matcher, and the glob routes can only be
    credited at route level because a path does not name the pattern that matched it.
    """
    values = collections.defaultdict(set)
    routes = collections.defaultdict(set)
    # THE VERSION THAT PRODUCED THE IDENTIFIER. Rows already carry it and the recorder was
    # discarding it, which is what made "does this identifier still exist in the current
    # release" unanswerable from the record -- the exact question a catalog of evolving
    # agents has to answer. OpenClaw is why: moltbot -> clawdbot -> openclaw, three names
    # across three versions, all still catalogued.
    seen_ver = {}
    by_id = {a["id"]: a for a in entries(catalog)}
    def agent_of(aid):
        return by_id.get(aid, {})
    for path in paths:
        rows = json.loads(path.read_text())
        rows = rows["findings"] if isinstance(rows, dict) else rows
        # classify() returns findings as {agent id: [(meta, row), ...]}, not a list.
        for aid, matched in classify_mod.classify(rows, catalog, ROUTES)[0].items():
            agent = by_id.get(aid, {})
            for _meta, ev in matched:
                kind, ident, loc = ev.get("kind"), ev.get("id", ""), ev.get("loc", "")
                ver = ev.get("ver", "")

                def credit(route, value, exact_value=True):
                    values[aid].add((route, str(value)))
                    routes[aid].add(route)
                    # A version is only recorded where the row actually carries one AND
                    # the credit names the exact identifier. A path glob names no version
                    # and inventing one would be worse than leaving it out.
                    if exact_value and ver:
                        seen_ver[(aid, route, str(value))] = ver

                # RESOLVE WHICH ROUTE, AND WHICH VALUE, ACTUALLY MATCHED -- generically,
                # from the registry, rather than one branch per kind.
                #
                # Crediting a whole route group was a false positive with a very
                # plausible face: 25-python-agents matched aider on
                # ~/.local/share/uv/tools/aider-chat/ and this recorded
                # `state_dirs: ~/.aider` as observed in a real install -- an identifier
                # that appears NOWHERE in that run's output. The report then showed the
                # strongest possible evidence for a path no machine had produced.
                for route in REGISTRY.kind_routes.get(kind, []):
                    mode = REGISTRY.match[route]
                    # THE ROUTE THAT OWNS THE VALUE IS CREDITED, as bin/classify indexes
                    # it. A `values_from` route carries no key of its own, so reading its
                    # name here found nothing: a row reached only through one -- a `proc`
                    # row for running_npm, a `container` row for container_images -- proved
                    # no identifier, and an entry those rows alone found read as
                    # tested-absent. Never noticed while every scenario also produced the
                    # owning route's row. The credit lands on the owner, so an identifier
                    # reachable two ways is still counted once.
                    src = REGISTRY.values_from.get(route, route)
                    listed = [str(v) for v in agent.get(src, [])]
                    if mode == "exact":
                        if str(ident) in listed:
                            credit(src, ident)
                    elif mode == "exact-normalised":
                        for repo in classify_mod.image_repos(ident):
                            if repo in listed:
                                credit(src, repo)
                    elif mode == "pypi-normalised":
                        for value in listed:
                            if classify_mod.pypi_name(ident) == classify_mod.pypi_name(value):
                                credit(src, value)
                    elif mode == "prefix":
                        for value in listed:
                            if str(ident).startswith(value):
                                credit(src, value, exact_value=False)
                    elif mode.startswith("home-"):
                        # THE SAME FUNCTION bin/classify MATCHES WITH, not a copy of it.
                        # This was a hand-built `^/Users/[^/]+/` regex under a comment
                        # claiming the two "cannot disagree" -- and it would have
                        # disagreed the moment the matcher learned /home and /root,
                        # reporting Linux coverage as absent while the classifier found
                        # it. That is the silent-disagreement shape this repo is built
                        # around.
                        for value in listed:
                            pat = classify_mod.home_pattern(value, mode)
                            if pat.match(ident) or pat.match(loc):
                                credit(src, value, exact_value=False)

                # AN MCP SERVER ROW PROVES ONLY A VALUE ITS OWN ROUTE OWNS: an endpoint host,
                # which the scenario had answer as an MCP server before configuring it. A
                # package a configuration names is what the scenario typed, so it credits
                # nothing, and npx or uvx fetching that package is what proves it.
                for route, value in (classify_mod.mcp_server_values(ev, REGISTRY)
                                     if kind == classify_mod.MCP_SERVER_KIND else ()):
                    if route not in REGISTRY.values_from and value in [
                            str(v) for v in agent.get(route, [])]:
                        credit(route, value)

                # A pipx/uv tool directory names its PACKAGE, which is why classify
                # checks the package routes for it and not the path globs. Every name
                # `id` and `loc` yield, as classify tries them: the first alone missed a
                # row whose `id` named an unlisted directory and `loc` a listed one. Not
                # `_meta`, which names the one value classify picked, where this loop
                # credits every value the row proves.
                for name in classify_mod.tool_names(ident, loc):
                    for route in REGISTRY.bridged():
                        if name in [str(v) for v in agent.get(route, [])]:
                            credit(route, name)
    return values, routes, seen_ver


def _successors():
    """tools/successor_candidates.py, imported lazily.

    Lazily because the shrink guard is the only caller and it fires rarely: a module-level
    import would load bin/classify a second time on every --record, for a branch almost no
    run takes.
    """
    loader = importlib.machinery.SourceFileLoader(
        "successor_candidates", str(ROOT / "tools" / "successor_candidates.py"))
    spec = importlib.util.spec_from_loader("successor_candidates", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


# Every entry of a catalog or of collect()'s data: bin/classify's, which says why.
entries = classify_mod.entries


def _obs_sort(rec):
    """The committed order, shared by record() and tools/merge_observations.py."""
    return (rec["agent"], rec["route"], rec["value"], rec.get("platform") or "",
            rec.get("os") or "", rec.get("arch") or "")


def _run_date(run):
    """The UTC date CI run `run` started, read from GitHub, or None.

    `last_proved` is the date of the run that last produced the identifier
    (docs/identifier-lifecycle.md), and no observation carries a date. The block printed
    today's date instead, the day someone noticed the loss, and tools/export.py publishes
    the field. Superseding is a maintainer's step with `gh` at hand; lint stays offline and
    checks only the date's shape. None prints `?`, which validate_catalog refuses.
    """
    if not run:
        return None
    try:
        res = subprocess.run(["gh", "run", "view", str(run), "--json", "createdAt",
                              "--jq", ".createdAt"],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.match(r"\d{4}-\d{2}-\d{2}", res.stdout.strip()) if res.returncode == 0 else None
    return m.group(0) if m else None


def record(artifact, scenario_dir, os_version="", arch="", platform="", run_id="",
           supersede=False, out=None, allow_shrink=False):
    """Write `out`: which identifiers a REAL run actually matched, and nothing else.

    test/artifacts/ is gitignored and per-machine, so the raw output cannot back a
    committed document. This is the compact, reviewable residue of a run -- the
    observations layer of docs/identifier-lifecycle.md, at its smallest useful size.

    IT NEVER ADDS TO test/scenarios/*/observed.json. Only tools/merge_observations.py, in
    the collect job on main, adds to that file. This wrote in place, which dirtied a
    committed file on every local pass and put a copy of every other runner's records into
    each CI upload, copies the merge then had to outrank. --supersede and --allow-shrink
    still edit the committed file, and only to take records out of it.

    `run_id` IS THE FIELD THAT MAKES PROOF OUTLIVE THE RUN. Without it an observation
    from a CI runner cannot be told from one a maintainer produced on their own Mac, and
    that distinction is what a superseded record rests on: once CI stops reproducing an
    identifier, the only thing standing behind the catalog entry is the record of the run
    that last produced it. A record with no run names no run.

    Empty off CI, and that is deliberate rather than a fallback -- a local `--record` has
    no run to name, and inventing one would manufacture exactly the provenance this field
    exists to carry.
    """
    if out is None and not (supersede or allow_shrink):
        sys.exit("--record needs --out <path>: a run's record goes beside the run, and only "
                 "the collect job adds to test/scenarios/*/observed.json")
    if out is not None and SCENARIOS.resolve() in pathlib.Path(out).resolve().parents:
        sys.exit(f"refusing --out {out}: test/scenarios/ holds the committed record, which "
                 f"only the collect job adds to")
    catalog = yaml.safe_load((ROOT / "catalog" / "catalog.yaml").read_text())
    values, routes, seen_ver = replay([pathlib.Path(artifact)], catalog)
    idents = []
    for agent in entries(catalog):
        aid = agent["id"]
        for route in ALL_ROUTES:
            for value in agent.get(route, []):
                value = str(value)
                if route in ROUTE_LEVEL_ONLY:
                    proven = (route, value) in values[aid]
                else:
                    proven = (route, _key(route, value)) in values[aid]
                if proven:
                    rec = {"agent": aid, "route": route, "value": value}
                    # Version, OS and arch: an identifier is a fact about ONE build on ONE
                    # platform, and a record that omits which cannot answer whether the
                    # current release still emits it. Only recorded where the row actually
                    # carries a version -- a path glob names no version, and inventing one
                    # would be worse than leaving it out.
                    ver = (seen_ver.get((aid, route, value))
                           or seen_ver.get((aid, route, _key(route, value))))
                    if ver:
                        rec["agent_version"] = ver
                    # PLATFORM BESIDE os, NOT INSTEAD OF IT. `os` holds "14.8.7" or
                    # "24.04" -- a release, which names a platform family only if you
                    # already know whose numbering that is. Coverage is counted per
                    # platform now, so the family is recorded rather than inferred from a
                    # version string.
                    if platform:
                        rec["platform"] = platform
                    if os_version:
                        rec["os"] = os_version
                    if arch:
                        rec["arch"] = arch
                    # LAST, and outside the merge key on purpose. Two runs on the same
                    # (platform, os, arch) are the same observation re-proved, not two
                    # observations -- so the run id must not split them, or every
                    # run would append a duplicate record instead of refreshing one.
                    if run_id:
                        rec["run"] = str(run_id)
                    idents.append(rec)
    # Sort once, before either write path below can use it.
    idents.sort(key=lambda r: (r["agent"], r["route"], r["value"]))
    name = pathlib.Path(scenario_dir).resolve().name

    def write_run():
        dest = pathlib.Path(out)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps({"scenario": name, "identifiers": idents}, indent=2) + "\n")
        print(f"recorded {len(idents)} identifiers observed by {name}, in {dest}")

    # JUDGED ON THIS RUN'S OWN (platform, os, arch). A scenario runs on more than one macOS
    # version, and a run says nothing about another key's records.
    committed_path = pathlib.Path(scenario_dir) / "observed.json"
    committed = json.loads(committed_path.read_text()) if committed_path.exists() else {}
    held = committed.get("identifiers", [])
    plat = (platform or None, os_version or None, arch or None)
    now = {(r["agent"], r["route"], r["value"]) for r in idents}
    lost = [r for r in held
            if (r.get("platform"), r.get("os"), r.get("arch")) == plat
            and (r["agent"], r["route"], r["value"]) not in now]

    # SUPERSEDING MOVES THE EVIDENCE; --allow-shrink DISCARDS IT. That difference is the
    # whole mechanism. The guard below fires whenever a run proves less than the committed
    # record, and until now the only way past it was to forget what was lost -- so the
    # observation that proved an identifier was destroyed by the same step that kept the
    # identifier, and a catalog entry retained "for the machines that still carry it" had
    # nothing behind it but a comment.
    #
    # This is a DELIBERATE MODE, never automatic, and it must stay that way: a vendor
    # pulling a download for a week is indistinguishable from a rename for that week, and a
    # guard that archived on its own would supersede a live identifier on one bad afternoon.
    #
    # Both modes only take records out. This run's own records reach the committed file
    # through collect, like any other run's.
    if supersede or allow_shrink:
        if not lost:
            print(f"nothing to {'supersede' if supersede else 'drop'}: this run proves "
                  f"everything the record holds.")
        elif supersede:
            print(f"superseding {len(lost)} identifier(s) this run no longer produces.")
            print("Paste into catalog/catalog.yaml, under the agent that owns each value:\n")
            dates = {r.get("run"): _run_date(r.get("run")) for r in lost}
            for r in sorted(lost, key=lambda x: (x["agent"], x["route"], x["value"])):
                # DUMPED, NOT FORMATTED. A cask version carries a comma (`3.32.10,0d3b96e4`),
                # which a flow mapping reads as the end of the entry: the f-string this
                # replaced printed a block that parsed to `last_version: 3.32.10` and a
                # stray key, on the first real supersede.
                block = {"route": r["route"], "value": r["value"],
                         "last_version": r.get("agent_version", "?"),
                         "last_proved": dates[r.get("run")] or "?",
                         "by": name, "run": r.get("run", "?")}
                print(f"  # {r['agent']}")
                print("  superseded:")
                print("    - " + yaml.safe_dump(block, default_flow_style=True,
                                                sort_keys=False, width=10**6).strip())
            print("\nThe value STAYS on its route. Supersession marks it; it never moves it.")
            # A `?` IN THE BLOCK IS A REFUSAL WAITING TO HAPPEN. validate_catalog
            # compares last_version and run against the archived observation field for
            # field and the date for shape, so a record missing any produces an entry that
            # cannot pass -- and the reader would have pasted it without knowing why.
            _thin = [r for r in lost if not r.get("run") or not r.get("agent_version")
                     or not dates[r.get("run")]]
            if _thin:
                print(f"\nWARNING: {len(_thin)} record(s) above carry `?` for a field "
                      f"validate_catalog checks, so the entry would be refused. A missing "
                      f"`run` predates run identity and a missing version means the row "
                      f"carried none: re-record on CI before superseding. A missing date "
                      f"means `gh run view <run>` could not read the run: fill it from the "
                      f"run's page.")
        else:
            print(f"dropping {len(lost)} identifier(s) this run no longer produces:")
            for r in sorted(lost, key=lambda x: (x["agent"], x["route"], x["value"])):
                print(f"  dropped  {r['agent']} {r['route']}:{r['value']}")
        if lost:
            gone = {id(r) for r in lost}
            committed["identifiers"] = [r for r in held if id(r) not in gone]
            # THE ARCHIVE IS CARRIED, NOT REBUILT. It holds the observations a superseded
            # catalog record cites, so dropping it here would cut the evidence out from
            # under an entry that stays green.
            if supersede:
                committed["archived"] = sorted(committed.get("archived", []) + lost,
                                               key=_obs_sort)
            committed_path.write_text(json.dumps(committed, indent=2) + "\n")
        if out is not None:
            write_run()
        return

    # A RUN THAT PROVES LESS THAN THE COMMITTED RECORD IS ALMOST ALWAYS A STALE ARTIFACT,
    # not a regression. Re-recording from test/artifacts/ after the scenario had changed
    # silently dropped codex's ~/.codex and took coverage from 38/38 to 37/38 -- a real
    # identifier, proved by CI, erased by replaying an older local file over it.
    #
    # Genuine shrinkage happens (an identifier removed from the catalog, a route that
    # stopped being produced) so this is refusable rather than forbidden -- but it has to be
    # said out loud, because the silent version costs coverage nobody notices losing.
    if lost:
        lost_keys = sorted({(r["agent"], r["route"], r["value"]) for r in lost})
        print(f"refusing to record {name}: this run proves "
              f"{len(lost_keys)} fewer identifier(s) than the committed record:")
        for a, r, v in lost_keys:
            print(f"  lost  {a} {r}:{v}")
        # NAME THE KEY IT COMPARED ON, and the keys the file holds. The message used
        # to say WHAT was lost and not WHICH record it was judged against.
        #
        # THAT COST A LONG DETOUR AND THE GUARD WAS RIGHT. A CI job refused with
        # `lost aider state_dirs:~/.aider` against a branch file whose records were
        # all arch=aarch64, on a runner reporting x86_64 -- so the filtered set looked
        # like it had to be empty and the guard looked broken.
        #
        # It was not. A `pull_request` job checks out the MERGE of the branch into
        # main, not the branch, and main's copy of that file already carried x86_64
        # records from an earlier run on main. The guard filtered to x86_64, found
        # them, and correctly reported one fewer. The mistake was the forensics:
        # comparing against `git show <branch>:...` when CI had never read that file.
        #
        # These two lines would have said so immediately, which is the whole reason
        # they are here. test/test_matcher.py pins the scoping in both directions,
        # using the same two-key file that caused the confusion.
        keys = sorted({(r.get("platform"), r.get("os"), r.get("arch")) for r in held})
        was = sum(1 for r in held if (r.get("platform"), r.get("os"), r.get("arch")) == plat)
        print(f"  compared on (platform, os, arch) = {plat}, against "
              f"{was} of {len(held)} committed record(s)")
        print(f"  keys in the committed file: {keys}")

        # THE OTHER HALF OF A RENAME, SAID HERE BECAUSE THIS IS WHERE SOMEONE IS
        # LOOKING. A rename loses an identifier and gains an unclaimed row in the same
        # run, on the same machine, in the payload this function was just handed --
        # and until now the loss was reported and the arrival thrown away. The kinds
        # come from the lost values' own routes, so the list is the handful of rows
        # that could be a successor rather than every row nothing claimed.
        try:
            _sc = _successors()
            _kinds = _sc.kinds_for(ROUTES, {r for _, r, _ in lost_keys})
            _cands = _sc.candidates(json.loads(pathlib.Path(artifact).read_text()),
                                    _kinds, catalog=catalog, routes=ROUTES)
            print("\n" + _sc.render(_cands, ", ".join(f"{r}:{v}" for _, r, v in lost_keys)))
        except Exception as exc:                        # noqa: BLE001
            # NEVER let the enrichment take down the report. The loss is the finding;
            # candidates are a convenience, and a convenience that turns a clear
            # failure into a traceback has made things worse.
            print(f"\n(could not compute successor candidates: {exc})")

        print("\nIf the artifact is current and the loss is real, pass --allow-shrink. "
              "If the release genuinely stopped producing it, pass --supersede.")
        sys.exit(1)

    write_run()


def ci_scenarios():
    """Scenarios that actually run in CI, read off scenarios.yml.

    The distinction this whole report now turns on: a scenario that only ever runs on a
    maintainer's Mac catches nothing on a pull request. 45-claude-extension was in exactly
    that state -- passing locally, absent from the matrix -- which is why the metric is
    "does CI test this" rather than "has anyone ever tested this".
    """
    return set().union(*_ci_jobs().values()) if _ci_jobs() else set()


def _ci_scope():
    """tools/ci_scope.py, which owns the one answer to "what does CI run": the matrix
    jobs' lists and the harness jobs' platform trees. Imported here rather than re-read
    from the workflow, because this read one named job before Linux and would have made
    every scenario under a second job invisible to the coverage report -- counted as "no
    CI test covers it" while CI ran it on a schedule."""
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import ci_scope
    return ci_scope


def _ci_jobs():
    """{job name: set of scenarios}, across EVERY job that runs scenarios.
    tools/check_workflows.py asserts the same set from the other side."""
    wf = ROOT / ".github" / "workflows" / "scenarios.yml"
    if not wf.exists():
        return {}
    doc = yaml.safe_load(wf.read_text())
    return {job: set(names) for job, names in _ci_scope().job_scenarios(doc).items()}


def ci_platforms():
    """Which platforms CI actually runs, derived from the jobs' runners.

    THE POINT OF DERIVING IT: an identifier for a platform CI does not run is not
    "untested through neglect", it is untested because there is no runner. Those two need
    different words, or the second silently becomes an excuse for the first -- so the gate
    reports `no-ci-platform` for them and names them. It fails them all the same: the word
    says why an identifier is uncovered, not that it may stay.
    """
    wf = ROOT / ".github" / "workflows" / "scenarios.yml"
    if not wf.exists():
        return set()
    doc = yaml.safe_load(wf.read_text())
    plats = set()
    # A harness job declares its platform outright; a matrix job's is read off its runner,
    # by the one function tools/check_workflows.py pairs scenarios with.
    scope = _ci_scope()
    harness = scope.harness_jobs(doc)
    for job, spec in (doc.get("jobs") or {}).items():
        if job in harness:
            plats.add(harness[job])
            continue
        if not ((spec.get("strategy") or {}).get("matrix") or {}).get("scenario"):
            continue
        plat = scope.runner_platform(spec)
        if plat:
            plats.add(plat)
    return plats


def observations(scenarios=None):
    """tools/observations.py's reader, over this module's SCENARIOS, which tests repoint."""
    return _observations.read(SCENARIOS if scenarios is None else scenarios)


def collect():
    catalog = yaml.safe_load((ROOT / "catalog" / "catalog.yaml").read_text())

    # must_find as tools/scenarios.py derives it, and only from the scenarios CI runs:
    # 90-demo-fleet composes the others for a demo, and backs nothing they do not.
    in_ci = ci_scenarios()
    expected = {n: _scenarios.read(n, SCENARIOS)[0] for n in _scenarios.names(SCENARIOS)}
    must_find = {n: _scenarios.must_find(n, expected.__getitem__, catalog["agents"])
                 for n in expected}
    scenarios = collections.defaultdict(set)
    for name in sorted(in_ci & set(expected)):
        for aid in must_find[name]:
            scenarios[aid].add(name)

    # A FIXTURE PROVES THE MATCHER AND NOTHING ELSE, so nothing here replays one. Fixture
    # rows are hand-written, and no field on one tells that apart from a row a runner
    # produced -- so while fixtures credited coverage, a typed string was evidence.
    #
    # A `captured/` directory stood here briefly, holding rows attributable to a named CI
    # run so those alone could credit coverage. Nothing ever wrote it: a reader for a
    # producer that did not exist, which is the shape this repo refuses everywhere else.
    # Coverage comes from observations only.
    # Keyed by scenario, so an identifier proved only outside CI can be told apart from
    # one a pull request would catch.
    seen_in = collections.defaultdict(set)      # (agent, route, value) -> {scenario}
    # The platform each record carries as tools/observations.py reads it, which is the one
    # tools/export.py publishes as proof: not re-derived here, or the two could disagree.
    seen_on = collections.defaultdict(set)      # (agent, route, value) -> {(scen, platform)}
    observed_os = set()
    # Only observations tools/export.py could publish as proof; see observations.provable().
    live = {k: [r for r in recs if _observations.provable(r)]
            for k, recs in observations()[0].items()}
    for key, recs in live.items():
        for rec in recs:
            seen_in[key].add(rec["scenario"])
            seen_on[key].add((rec["scenario"], rec["platform"]))
            if rec.get("os"):
                observed_os.add(rec["os"])
    in_ci_platforms = ci_platforms()
    # Route -> the platforms it can fire on, from the registry. An identifier's platform
    # is its route's platform: there is nowhere else it could come from, which is why this
    # needed no new field in catalog/catalog.yaml.
    route_platforms = {n: set(REGISTRY.expand(r["platform"]))
                       for n, r in REGISTRY.routes.items()}
    # Which agents each CI scenario claims to install, from its own expectations. An
    # identifier of such an agent that the run did NOT produce was reached by the suite and
    # failed to appear -- worth naming separately from one nothing has ever tried.
    asserted_by = scenarios                         # agent id -> {scenario}
    # Declared in each scenario's expected.json, as test/lint.sh and check_workflows.py read
    # it, not taken from a record's `os`: "24.04" names a platform only to a reader who
    # already knows whose numbering that is.
    platform_of = {n: expected[n]["platform"] for n in in_ci & set(expected)}
    # A CI scenario that has never RECORDED contributes nothing to the numbers below, so
    # the count is pessimistic until each has run once. Absence of an observation is not
    # absence of a test, and reporting the total without saying which scenarios are
    # missing would present a floor as a measurement.
    recorded = {r["scenario"] for recs in live.values() for r in recs}
    unrecorded = sorted(in_ci - recorded)

    by_class = {cls: [] for cls in classify_mod.CLASSES}
    # SUPERSEDED VALUES COME FROM AN ARCHIVED OBSERVATION, not from a label. `retired:`
    # was a list of strings a person typed, and it exempted every one of them from the
    # coverage gate -- which is how two identifiers naming a release that was never
    # published sat excluded from the badge for months. A value is superseded here only if
    # a run once produced it and that record was archived when it stopped.
    #
    # Keyed on (route, value), never value alone: OpenClaw ships an npm package and a
    # Homebrew cask both called `openclaw`, so a value-keyed label would supersede one by
    # superseding the other. Same lesson as the coverage credits.
    superseded_of = {a["id"]: {(str(s["route"]), str(s["value"]))
                               for s in a.get("superseded", [])}
                     for a in entries(catalog)}
    for agent, cls in classify_mod.labelled(catalog):
        aid = agent["id"]
        idents = []
        proven_here = set()     # platforms a CI run produced any of this agent's identifiers on
        for route in ALL_ROUTES:
            # ONLY A SCENARIO ON ONE OF THE ROUTE'S PLATFORMS CAN PRODUCE ITS VALUE. A macOS
            # scenario that finds Cursor says nothing about Cursor's Windows Uninstall key,
            # and counting it read that key as tested-absent, failing every Windows value of
            # an agent macOS or Linux already proves.
            reach = {s for s in asserted_by[aid]
                     if platform_of.get(s) in route_platforms.get(route, ())}
            for value in agent.get(route, []):
                value = str(value)
                scens = sorted(seen_in.get((aid, route, value), ()))
                ci_scens = [s for s in scens if s in in_ci]
                # THE ORDER IS THE MEANING. A real install outranks everything, a superseded
                # label included: 56-openclaw-retired-names installs superseded names for
                # real. A superseded identifier comes next. Nothing installs it now, and
                # counting it as a shortfall would invite deleting it, which breaks
                # detection on exactly the machines it exists for. `no-ci-platform` is the
                # absence of a runner rather than a failure to observe, and --gate fails it
                # all the same: COVERED_STATES does not list it.
                if ci_scens:
                    state = "ci-install"
                elif (route, str(value)) in superseded_of.get(aid, ()):
                    state = "superseded"
                elif not (route_platforms.get(route, set()) & in_ci_platforms):
                    state = "no-ci-platform"
                elif scens:
                    state = "local-only"
                # .get() on a defaultdict does NOT create the default, so a brand-new
                # agent that no scenario asserts yet returned None and crashed the whole
                # report -- adding one entry to the catalog broke the page that describes
                # the catalog. Found by simulating exactly the change this tooling exists
                # to survive.
                elif reach - set(unrecorded):
                    # A scenario installed this agent and this identifier never showed up.
                    state = "tested-absent"
                else:
                    state = "none"
                # ONLY WHAT SOMETHING READS. `fixture`, `real`, `ci_scenarios`,
                # `platforms`, `observed_on` and `precision` were written here and read
                # nowhere -- six keys maintained by this function and consumed by no
                # renderer, no gate and no test. One of them carried a comment claiming
                # the per-platform detail had "moved to the per-identifier table below",
                # which by then had no platform column.
                proven_here |= {p for s, p in seen_on.get((aid, route, value), ())
                                if s in in_ci}
                idents.append({"route": route, "value": value,
                               "scenarios": scens,
                               "reached_by": sorted(reach - set(unrecorded)),
                               # EVERY CI scenario that asserts this agent, including ones
                               # with no recorded observation yet. `reached_by` above drops
                               # those, which is right for the report and wrong for the
                               # gate: a scenario that has never run is exactly the case
                               # the gate has to tell apart from one that ran and found
                               # nothing. See _pending().
                               "asserted_by_ci": sorted(reach),
                               "state": state})
        # THE PLATFORM CLAIM IS THE AGENT'S `platforms:`, the only one the catalog writes
        # down: each listed platform needs some identifier a CI run produced there, as the
        # record's own `platform` says. Not per identifier: an npm name or an extension id is
        # the same everywhere, and a per-value claim would have to be invented.
        unproven = [{"platform": p,
                     "asserted_by_ci": sorted(s for s in asserted_by[aid]
                                              if platform_of.get(s) == p)}
                    for p in sorted(agent.get("platforms", [])) if p not in proven_here]
        # APART, as the report and the matcher keep them (SPEC.md 3.1, 3.2). Only an agent
        # carries a classification; every consumer of identifiers reads entries(), so each
        # is still counted, gated and recorded.
        by_class[cls].append({
            "id": aid, "name": agent["name"],
            **({"classification": agent["classification"]} if cls == "agent" else {}),
            "platforms": sorted(agent.get("platforms", [])),
            "scenarios": sorted(scenarios.get(aid, ())),
            "identifiers": idents,
            "unproven": unproven,
        })
    # What the suite cannot prove, carried alongside what it can. A coverage report that
    # lists only successes is the same failure mode as an empty result on a clean machine:
    # it reads as complete when it is merely silent.
    limits = []
    for name in sorted(expected):
        for gap in expected[name].get("known_gaps", []):
            limits.append({"scenario": name, "kind": "gap", "text": gap})
        req = _scenarios.read(name, SCENARIOS)[1]
        if req:
            limits.append({"scenario": name, "kind": "skip", "text": req["why"],
                           "min_macos": req["min_macos"]})

    # THE GENERAL LIMITS LIVE IN ONE FILE, docs/blind-spots.yaml. They used to live in
    # README and be parsed back out of it, which meant the same thirteen rows existed in two
    # places and the one a reader met first was whichever page they opened. The data is the
    # data now; README points at this report.
    blind = yaml.safe_load((ROOT / "docs" / "blind-spots.yaml").read_text())["blind_spots"]

    # THE SCENARIOS THAT MAKE THE COUNT A FLOOR: unrecorded ones that assert an identifier
    # still short of a real install. Every unrecorded scenario was named before, so the note
    # blamed 00-baseline, whose must_find is empty and can never move a count, while the
    # shortfall was a recorded scenario whose observation predated a new value.
    # Over every list, as the counts it qualifies are (entries()).
    lists = {key: by_class[cls] for key, cls in classify_mod.LISTS.items()}
    floor = sorted({s for a in entries(lists) for i in a["identifiers"]
                    if i["state"] in ("none", "tested-absent")
                    for s in i["asserted_by_ci"] if s in unrecorded})

    return {"observed_os": sorted(observed_os), "blind_spots": blind, "floor_scenarios": floor,
            "removed": catalog.get("removed", []),
            "classifications": [c["name"] for c in catalog["classifications"]],
            "definitions": {c["name"]: c["definition"] for c in catalog["classifications"]},
            **lists,
            "limits": limits}


STATE_LABEL = {
    "ci-install": "CI: real install",
    "superseded": "superseded",
    # Not a failure to observe: there is no runner for that platform. Named rather than
    # folded into NO TEST, because the two need different actions -- one is a test to
    # write, the other is a platform to add to the matrix.
    "no-ci-platform": "NO CI PLATFORM",
    "tested-absent": "DID NOT APPEAR",
    "local-only": "LOCAL ONLY",
    "none": "NO TEST",
}
ROUTE_LABEL = {"bundle_ids": "bundle id", "homebrew": "homebrew", "npm": "npm",
               "pypi": "PyPI", "binaries": "binary", "state_dirs": "state dir",
               "launchd_prefixes": "launchd", "ports": "port", "model_stores": "model store",
               "native_messaging_hosts": "native msg", "images": "image",
               "extension_ids": "extension id"}
PLATFORM_NAME = {"darwin": "macOS", "linux": "Linux", "windows": "Windows"}


def _platforms(names):
    return ", ".join(PLATFORM_NAME.get(p, p) for p in names) or "--"


DOC = ROOT / "docs" / "agents.md"
LIMITS = ROOT / "docs" / "limits.md"
README = ROOT / "README.md"
# THERE IS NO "last verified" FILE ANY MORE, and the reason is worth keeping: it could not
# work the way it was built. record() runs on each scenario's own runner and wrote the dates
# there, but only observed-* is uploaded as an artifact -- so the collect job never saw them
# and the committed file stayed frozen at whatever the commit that introduced it contained.
# The rendered table named one scenario at one date forever, which read as "everything else
# is unverified" when the whole suite runs on a schedule.
#
# The question it meant to answer is answered better elsewhere: the workflow's own run
# history says when a scenario last ran, and observed.json says what it proved.
# The coverage badge is GENERATED, for the same reason the doc is: a number written by hand
# in a README is a claim nothing checks, and this one sits at the top of the page where it is
# read first and verified least.
BADGE = re.compile(r"(identifiers_covered_by_a_CI_test-)(\d+)(%2F)(\d+)(-)([0-9A-Fa-f]{6})")
# README'S COUNTS ARE GENERATED TOO, on the one line that carries this marker. They were
# prose a contributor edited, so every catalog pull request rewrote the same line.
# tools/check_doc_numbers.py skips the marked line and checks every other.
COUNTS_MARK = "<!--generated-counts-->"
COUNTS = re.compile(r"\d+ agents?, \d+ agent frameworks?, \d+ MCP servers? and \d+ identifiers?")


def badge_for(data):
    """The one place the coverage numbers are computed. Every badge uses it.

    SUPERSEDED IDENTIFIERS ARE OUT OF BOTH HALVES, the one state COVERED_STATES accepts
    without a real install. No CI test can cover one: in the numerator it would claim a test
    that does not exist, and in the denominator alone it would cap the figure for a reason
    nobody can act on. The report names them instead.

    `no-ci-platform` WAS OUT TOO, though --gate fails it, so a tree red on one rendered
    "Every identifier is proved". An exclusion here is a state the gate accepts, no other.
    """
    ids = [i for a in entries(data) for i in a["identifiers"]]
    n = sum(1 for i in ids if i["state"] != "superseded")
    covered = sum(1 for i in ids if i["state"] == "ci-install")
    # Green only at complete. Anything less is amber -- a badge that reads green at 90%
    # trains the reader to stop looking at the number beside it.
    colour = "2E7D57" if covered == n else "A26A16"
    return covered, n, colour


def rewrite_badge(data, text):
    covered, n, colour = badge_for(data)
    return BADGE.sub(lambda m: f"{m.group(1)}{covered}{m.group(3)}{n}{m.group(5)}{colour}", text)


def counts_for(data):
    """README's counts phrase: each list's entries, and the identifiers of every list."""
    def n(count, one):
        return f"{count} {one}" if count == 1 else f"{count} {one}s"
    return (f"{n(len(data['agents']), 'agent')}, "
            f"{n(len(data.get('agent_frameworks') or []), 'agent framework')}, "
            f"{n(len(data.get('mcp_servers') or []), 'MCP server')} and "
            f"{n(sum(len(a['identifiers']) for a in entries(data)), 'identifier')}")


def rewrite_readme(data, text):
    """README with its generated fields current: the coverage badge, and the counts on the
    line COUNTS_MARK marks. Every other line is a person's."""
    phrase = counts_for(data)
    return "\n".join(COUNTS.sub(phrase, line) if COUNTS_MARK in line else line
                     for line in rewrite_badge(data, text).split("\n"))


def stale_outputs(data):
    """What --write would change, by name: README's generated fields and each page."""
    stale = []
    readme = README.read_text() if README.exists() else ""
    if README.exists() and rewrite_readme(data, readme) != readme:
        stale.append("README.md's badge or counts")
    for page, render in PAGES:
        if render(data) != (page.read_text() if page.exists() else ""):
            stale.append(str(page.relative_to(ROOT)))
    return stale


def generated_fields(text):
    """README's generated fields, to compare two versions of it: the badge, and the counts
    on the marked line. None for one the text does not carry."""
    badge = BADGE.search(text)
    counts = [m.group(0) for line in text.splitlines() if COUNTS_MARK in line
              for m in COUNTS.finditer(line)]
    return {"README.md's coverage badge": badge.group(0) if badge else None,
            "README.md's counts": counts or None}


def pages_untouched(base):
    """Exit status for a pull request: non-zero when HEAD changes, against `base`, what
    only main writes. That is each page whole, and README's generated fields alone,
    because the rest of README is a person's.

    A field `base` does not carry is not compared: that is the commit introducing it.
    A DIFF THAT CANNOT BE COMPUTED FAILS. A clone too shallow to hold `base` would
    otherwise read as a pull request that touched nothing.
    """
    def git(*args):
        res = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
        if res.returncode != 0:
            why = (res.stderr.strip().splitlines() or ["no output"])[-1]
            print(f"agent-status: FAIL -- cannot compare with {base}: {why}")
            sys.exit(1)
        return res.stdout
    pages = [str(p.relative_to(ROOT)) for p, _ in PAGES]
    bad = git("diff", "--name-only", base, "HEAD", "--", *pages).split()
    was = generated_fields(git("show", f"{base}:README.md"))
    now = generated_fields(git("show", "HEAD:README.md"))
    bad += [what for what, value in was.items() if value is not None and now[what] != value]
    if not bad:
        print(f"agent-status: ok, this change leaves what main writes as {base} has it")
        return 0
    print(f"agent-status: FAIL -- this change edits what only main writes: {', '.join(bad)}.")
    print("  .github/workflows/docs.yml regenerates them after the merge, and a copy committed")
    print("  here conflicts with every other catalog pull request. Put main's back:")
    print(f"    git checkout {base} -- {' '.join(pages)}")
    print("  and in README.md, restore the badge and the counts line to main's.")
    return 1


# `no-ci-platform` WAS MISSING FROM THIS DICT, and would have raised a KeyError the first
# time an identifier reached that state -- the page that describes the catalog, crashed by a
# catalog entry. It never fired only because every route has a runner today.
MARK = {"ci-install": "**`%s`**",
        "superseded": "~~`%s`~~", "local-only": "_`%s`_",
        "no-ci-platform": "%s ∅", "tested-absent": "%s ⚠", "none": "%s"}


def table_row(a):
    """One entry's row of the identifier table: the agents' and the frameworks' alike."""
    ids = ", ".join(MARK[i["state"]] % i["value"] for i in a["identifiers"]) or "--"
    return (f"| **{a['name']}** | {_platforms(a['platforms'])} | {ids} | "
            f"{', '.join(a['scenarios']) or '--'} |")


def markdown(data):  # noqa: C901
    """Render docs/agents.md.

    DETERMINISTIC ON PURPOSE -- no timestamp, no run id, nothing that changes when the
    inputs did not. --check compares this against the committed file, so anything varying
    per run would make the gate fire on every push and teach people to ignore it. If this
    file's diff is non-empty, the catalog or its coverage genuinely moved.
    """
    agents = data["agents"]
    agent_frameworks = data.get("agent_frameworks") or []
    mcp_servers = data.get("mcp_servers") or []
    # The counts are over every list: an identifier is proved the same way whichever list
    # holds it (SPEC.md 4.5). The sections below keep the two apart.
    n_ident = sum(len(a["identifiers"]) for a in entries(data))
    n_scen = sum(1 for a in agents if a["scenarios"])
    n_st = lambda s: sum(1 for a in entries(data) for i in a["identifiers"] if i["state"] == s)
    covered, coverable, _ = badge_for(data)

    out = [
        "<!-- GENERATED BY tools/agent_status.py -- DO NOT EDIT.",
        "     Written on main by .github/workflows/docs.yml after each merge.",
        "     Lint refuses a pull request that changes this file. -->",
        "",
        "<div align=\"center\">",
        "",
        "# 🔎 What we detect, and what proves it",
        "",
        "Every AI agent, agent framework and MCP server this repo finds,",
        "every identifier it is matched on, and the CI test behind each one.",
        "",
        f"![agents](https://img.shields.io/badge/agents-{len(agents)}-1D4E89)",
        *([f"![agent frameworks](https://img.shields.io/badge/agent_frameworks-"
           f"{len(agent_frameworks)}-1D4E89)"]
          if agent_frameworks else []),
        *([f"![MCP servers](https://img.shields.io/badge/MCP_servers-{len(mcp_servers)}-1D4E89)"]
          if mcp_servers else []),
        f"![identifiers](https://img.shields.io/badge/identifiers-{n_ident}-1D4E89)",
        f"![covered](https://img.shields.io/badge/covered_by_a_CI_test-"
        f"{badge_for(data)[0]}%2F{badge_for(data)[1]}-{badge_for(data)[2]})",
        f"![real install](https://img.shields.io/badge/by_real_install-{n_st('ci-install')}"
        f"-2E7D57)",
        "",
        "</div>",
        "",
        "> **Generated** from `catalog/catalog.yaml`, `catalog/routes.yaml`, the fixtures and",
        "> what each CI scenario actually matched. Lint fails when it drifts.",
        "",
        # ONE INDICATOR, AND IT IS A GATE RATHER THAN A PROGRESS BAR.
        #
        # A per-platform table stood here, reporting `darwin 41/45` and `linux 18/25` beside
        # a badge reading 48/48. Every number was right and the three together were
        # unreadable: figures that look like they should agree, counting different things,
        # two of them permanently short of their own totals by design.
        #
        # A fraction invites "91% done". This is not progress -- anything below complete is
        # a red build, which --check enforces, except an identifier waiting for its first
        # recorded run -- so there is ONE number, complete on main, and the platform detail
        # moved to the per-identifier table below, where it is a fact someone can act on
        # instead of a score to interpret.
        # SAID ONCE. Three statements stood here in a row -- the coverage fact, then "a real
        # install is the standard, and every entry meets it", then a count of agents and
        # identifiers the badges above already carried. All three were true and the second
        # and third added nothing, which reads as emphasis rather than as information.
        # THE STRONG CLAIM ONLY WHEN IT IS TRUE. This read "covered by a CI test that
        # installs the real software -- 48 of 48" directly above "47 are proved by a real
        # install", which is a contradiction of exactly one: the headline was counting
        # every covered identifier and describing only the real-install ones. It then read
        # "Every identifier is proved ... 232 of 242" on PR #182, because a branch that adds
        # identifiers renders this before their first recorded run, and --pending-ok keeps
        # that build green. The shortfall is worded neutrally because this page cannot tell
        # an identifier waiting for its first run from one a run did not produce; only the
        # gate's --pending-ok and --reported can. The numbers are badge_for's, as every
        # badge's are.
        ((f"**Every identifier is proved by a real install in CI** — {covered} of "
          f"{coverable}." if covered == coverable else
          f"**{covered} of {coverable} identifiers are proved by a real install in CI.** "
          f"The other {coverable - covered} are not yet proved by a real install: observations "
          f"are recorded only on main, so an identifier a change adds is counted once its "
          f"scenario runs there, and a scenario run that does not produce it fails the "
          f"build.")
         + (f" {n_st('superseded')} superseded identifier(s) are excluded: the release that "
            f"produced them is gone, and each names the run that last did."
            if n_st("superseded") else "")
         + (" Anything below complete is a red build, so there is no partial number to read"
            " here." if covered == coverable else "")
         + " An agent with no test that installs it cannot be added to the catalog at"
           " all, nor listed on a platform where no CI install has produced any of its"
           " identifiers; the build rejects both."),
        "",
        "## 🧪 Why a real install is the bar",
        "",
        "`bot.molt.mac` came off OpenClaw's own Homebrew metadata and matched nothing on any",
        "Mac. `aider` installs as `aider-chat` under `uv` and `pipx` while its state directory",
        "is `~/.aider`, so evidence and identifier never met. Both were silent and both survived",
        "review.",
        "",
        # WRITTEN FOR A READER WHO HAS NOT SEEN THE TREE. This named observed.json and
        # the CI matrix, which are plumbing, and buried the one fact that matters.
        "Proof is counted **per identifier**, not per agent. Installing an agent vouches",
        "only for the identifiers that run actually matched, so a sibling identifier on the",
        "same agent is not covered by association.",
        "",
        # A TABLE OF ZEROS IS A CONFUSING STAT. This listed all six states with a count
        # each, and five of them are zero and must stay zero -- `--check` fails the build
        # if `local only`, `did not appear` or `no test` is ever anything else. So it read
        # as a scoreboard when it is a gate, and the one non-zero row invited the question
        # "what is that 1 doing there".
        #
        # The states still exist and still label each identifier in the tables below. What
        # goes is presenting them as a distribution.
        # NOTHING RESTATES THE SPLIT. "47 are proved by a real install" stood here while
        # the headline above already read "47 of them by a real install"; the only thing
        # left worth saying is which identifier is the exception, and why.
        # NO EXPLANATION IS WRITTEN IN HERE, because the last one outlived its own fact.
        # It read "no scenario can emit an `image` row at all" -- true while containers.sql
        # reached nobody, false the day 79-linux-image began asserting against
        # osquery/bin/discover --deep. A generated page is the wrong place for a standing excuse:
        # this names the identifier and where its evidence comes from, and the sentence
        # disappears on its own when a real install records one.
        # The floor note names the unrecorded scenarios that collect() found holding a count
        # down, and only those.
        *((["> **This number is a floor.** `" + "`, `".join(data["floor_scenarios"])
            + ("` is in the CI matrix and has recorded nothing yet. Absence of an "
               "observation is not absence of a test, and the count corrects itself once "
               "it has run." if len(data["floor_scenarios"]) == 1 else
               "` are in the CI matrix and have recorded nothing yet. Absence of an "
               "observation is not absence of a test, and the count corrects itself once "
               "each has run."), ""])
          if data["floor_scenarios"] else []),
        # The enforcement sentence sits beside the headline count above, not here: this
        # section answers "why", and "there is no block that buys an exception" argued
        # against a removed `unverified:` block the reader never saw.
    ]

    by_class = {}
    for a in agents:
        by_class.setdefault(a["classification"], []).append(a)

    classes = [c for c in data["classifications"] if c in by_class]
    if classes:
        out += [f"# Agents ({len(agents)})", "",
                "Software that acts on the user's behalf. This is what the catalog is for.", ""]
        for cls in classes:
            out += [f"## {cls}", "", data["definitions"][cls], "",
                    # NO `evidence` COLUMN. It held "real install" for every row and could
                    # hold nothing else once the exception register went -- a column with
                    # one possible value reads as a distinction being drawn when none is.
                    "| name | platforms | identifiers | scenarios |", "|---|---|---|---|"]
            for a in sorted(by_class[cls], key=lambda x: x["id"]):
                out.append(table_row(a))
            out.append("")

    # A SECOND TABLE, NEVER MORE ROWS IN THE FIRST. What an agent framework proves is the weaker
    # claim, and a reader who scans the agents must not meet one among them (SPEC.md 3.1).
    if agent_frameworks:
        out += [f"# Agent frameworks ({len(agent_frameworks)})", "",
                "Libraries an agent is built with, listed apart from the agents "
                "([SPEC.md §3.1](../SPEC.md#31-agent-frameworks)). One present on a machine "
                "says an agent may be built or run there, never that one is. Each identifier is "
                "proved the same way an agent's is.", "",
                "| name | platforms | identifiers | scenarios |", "|---|---|---|---|"]
        for a in sorted(agent_frameworks, key=lambda x: x["id"]):
            out.append(table_row(a))
        out.append("")
    # A THIRD, for the same reason (SPEC.md 3.2).
    if mcp_servers:
        out += [f"# MCP servers ({len(mcp_servers)})", "",
                "Model Context Protocol servers an agent can reach, listed apart from the "
                "agents ([SPEC.md §3.2](../SPEC.md#32-mcp-servers)). A finding says the server is "
                "configured, running or fetched on a machine, and which; it never says an agent "
                "is there. Each identifier is proved the same way an agent's is.", "",
                "| name | platforms | identifiers | scenarios |", "|---|---|---|---|"]
        for a in sorted(mcp_servers, key=lambda x: x["id"]):
            out.append(table_row(a))
        out.append("")

    out += ["> **`bold`** = CI installs it for real. `code` = CI fixture only. ~~`struck`~~ = "
"superseded: a run proved it and the current release no longer emits it. "
            "∅ = no CI runner for its platform. ⚠ = a scenario installed this agent and "
            "the identifier did not appear. plain = nothing tests it.", ""]


    unex = [(a, i) for a in sorted(entries(data), key=lambda x: x["id"])
            for i in a["identifiers"]
            if i["state"] in ("none", "local-only", "tested-absent")]
    if unex:
        out += ["## ⚠️ Identifiers that did not pass", "",
                "Each one needs work, and the state column says what kind. **did not appear** "
                "means a scenario installed the agent and this identifier never showed up — "
                "the suite reached it and it did not reproduce, usually because the scenario "
                "installs by a different route, or because the artifact only exists once the "
                "agent has run.", "",
                "| agent | route | identifier | state | reached by |", "|---|---|---|---|---|"]
        LABEL = {"local-only": "local only", "tested-absent": "did not appear",
                 "none": "no test"}
        out += [f"| {a['name']} | {ROUTE_LABEL.get(i['route'], i['route'])} | `{i['value']}` | "
                f"{LABEL[i['state']]} | {', '.join(i.get('reached_by') or []) or '--'} |"
                for a, i in unex]
        out.append("")

    # THE LIMITS ARE A SECOND PAGE, docs/limits.md, rendered from the same data. They sat
    # here and outgrew the table they qualified: two sections of caveats under one of agents
    # read as a page about what does not work. The claim they make is kept -- a report of
    # successes alone reads as complete when it is merely silent -- one link away rather
    # than as the bulk of the page.
    out += ["**What it cannot see is a separate page.** [`docs/limits.md`](limits.md) carries "
            "what osquery cannot see on any machine and what each scenario leaves unproved "
            "after its install succeeds -- rendered from the same inputs, gated the same way.",
            ""]

    # LAST, NOT FIRST. This is the scope rule, and it reads better as the thing you check a
    # surprising row against than as a preamble to be got through: a reader arrives wanting
    # the table, and meets the boundary argument once they have seen what is in it.
    out += ["## 🎯 What counts as an agent", "",
            "**An agent acts on the user's behalf.** That is the only test.", "",
            "Two easier questions are deliberately not the test: *is this AI software?* and "
            "*can we detect it?* Everything in the table below answers yes to both, which is "
            "why the pull to include it is real. None of it acts for the user, so none of it "
            "is counted: a model server or a client library sitting on a Mac is not an "
            "agent running there, and reporting it as one inflates the finding.", "",
            "| removed | what it actually is |", "|---|---|",
            *(f"| `{r['id']}` | {r['what_it_is']} |" for r in data.get("removed", [])),
            "",
            "Each keeps its fixture rows, with the assertion inverted to *must not match*. "
            "Deleting the evidence with the identifier would leave nothing to tell *correctly "
            "not an agent* from *route quietly broken*.", "",
            "One boundary is contested rather than settled. **Desktop assistant** is counted "
            "as an agent: the old definition read *no autonomous execution*, which stopped "
            "being true when these clients gained MCP and began running tools locally. "
            "Overstating an agent is the safer error for an inventory than missing one, but "
            "it is a judgement, not a fact.", ""]

    return "\n".join(x for x in out if x is not None).rstrip() + "\n"


def limits_markdown(data):
    """Render docs/limits.md: what osquery cannot see, and what the scenarios leave unproved.

    A SEPARATE PAGE ON PURPOSE. Both sections rendered into docs/agents.md and were most of
    it, so the page that exists to show what is detected read as a page about what is not.
    Same inputs, same --write, same --check; only the file differs.
    """
    out = [
        "<!-- GENERATED BY tools/agent_status.py -- DO NOT EDIT.",
        "     Written on main by .github/workflows/docs.yml after each merge.",
        "     Lint refuses a pull request that changes this file. -->",
        "",
        "# 🚧 What it cannot see, and what the tests do not prove",
        "",
        "The limits of [the coverage report](agents.md), kept beside it rather than in it.",
        "Generated from `docs/blind-spots.yaml` and each scenario's `known_gaps`; lint fails",
        "when it drifts.",
        "",
    ]

    if data.get("blind_spots"):
        out += ["## What osquery cannot see", "",
                "These are properties of the platform and the tables, not of any one scenario, so",
                "they are stated once. No amount of test coverage moves them.", "",
                "| blind spot | why |", "|---|---|"]
        out += [f"| {b['spot']} | {b['why']} |" for b in data["blind_spots"]]
        out.append("")

    # ONE ROW PER GAP, and only for a gap. This section used to render every known_gaps
    # entry as its own bold heading and paragraph, and most of them were not coverage gaps
    # at all: a solved trap already commented in setup.sh, a correction to an earlier
    # version of this file, a safety warning about a script, a cross-reference to the
    # scenario that does cover the thing. Those belong next to the code they describe, and
    # that is where they went. What is left is the claim this section can actually make --
    # the software installed and the identifier matched, and something about HOW it was
    # installed or exercised still falls short of the real thing. That claim is worth
    # keeping: no table catches it, and a report of successes alone reads as complete when
    # it is merely silent.
    gaps = [l for l in data["limits"] if l["kind"] == "gap"]
    skips = [l for l in data["limits"] if l["kind"] == "skip"]
    if gaps or skips:
        out += ["## What the scenarios do not prove", "",
                "The install succeeded and the identifier matched. These are the ways it still "
                "falls short of the real thing -- each one fixable by work, none of them "
                "catchable by a table of counts.", ""]
    if gaps:
        # GROUPED BY TEXT, not by scenario. Scenarios that install account-gated software
        # hit one identical wall; printing it once under all their names says so, and
        # printing it per scenario made the section look longer than the problem is.
        grouped = {}
        for l in gaps:
            grouped.setdefault(l["text"], []).append(l["scenario"])
        out += ["| scenario | not proven |", "|---|---|"]
        out += [f"| {', '.join(scens)} | {text.replace('|', chr(92) + '|')} |"
                for text, scens in grouped.items()]
        out.append("")
    if skips:
        # ONE LINE. The full reason lives in each requires.json, which is the file that
        # enforces it; repeating it here made two runner facts look like two defects.
        by_ver = {}
        for l in skips:
            by_ver.setdefault(l.get("min_macos"), []).append(l["scenario"])
        for ver, scens in sorted(by_ver.items(), key=lambda kv: (kv[0] is None, kv[0])):
            need = f"macOS {ver} or newer" if ver else "a newer runner"
            # One scenario on a floor is a sentence about it, not about "them".
            if len(scens) == 1:
                verb, them, whose = "needs", "it", "Its"
            else:
                verb, them, whose = "need", "them", "Each scenario's"
            out += [f"{', '.join('`' + s + '`' for s in scens)} {verb} {need}, so CI skips "
                    f"{them} on older runners rather than failing {them}. {whose} "
                    f"`requires.json` carries the reason.", ""]

    return "\n".join(x for x in out if x is not None).rstrip() + "\n"


# Both pages are written and checked together. One list, so a third page cannot be added to
# --write and forgotten by --check -- a stale page nothing compares is a page that lies.
PAGES = ((DOC, markdown), (LIMITS, limits_markdown))


COVERED_STATES = ("ci-install", "superseded")


def _reported(argv):
    """The scenarios `--reported` names as current in this evaluation; see _pending()."""
    if "--reported" not in argv:
        return set()
    at = argv.index("--reported") + 1
    return {s.strip() for s in (argv[at] if at < len(argv) else "").split(",") if s.strip()}


def _unproven(data, argv):
    """(failures, pending): each platform an agent or framework lists where no CI run produced
    any of its identifiers. Pending under --pending-ok by _pending()'s rule: a CI scenario on that
    platform asserts the agent and has not reported in this evaluation."""
    pending_ok, reported = "--pending-ok" in argv, _reported(argv)
    bad, waits = [], []
    for a in entries(data):
        for u in a["unproven"]:
            asserts = set(u["asserted_by_ci"])
            if pending_ok and asserts and not asserts & reported:
                waits.append(f"{a['id']} on {u['platform']} awaits {', '.join(sorted(asserts))}")
            else:
                bad.append(f"{a['id']} is listed on {u['platform']} and no CI install there "
                           f"produced any of its identifiers"
                           + ("" if asserts else "; no CI scenario there asserts it"))
    return bad, waits


def _pending(data, argv):
    """Identifiers a CI scenario commits to, that no scenario has REPORTED ON YET.

    WHY THIS EXISTS. Coverage is counted from what scenarios actually emitted, recorded in
    each scenario's observed.json -- and those files are written by the `collect` job,
    which is main-only because a pull request must not be able to move recorded coverage.
    The consequence went unnoticed until a branch added six identifiers: on the PR that
    adds an identifier, the observations are necessarily from BEFORE it, so a correctly
    covered identifier reads as `tested-absent` and the gate fails. Every identifier PR was
    red by construction, and the fix for the developer was to merge it anyway.

    A GATE THAT IS RED ON EVERY CORRECT CHANGE IS WORSE THAN NO GATE. It teaches people
    that this particular red means nothing, and the next red -- the real one -- is read the
    same way. That is the same argument test/run.sh's `exit 3` SKIP contract makes about
    scenarios failing where nobody can act.

    SO THE QUESTION IS SPLIT IN TWO, along the line of what can actually be known where:

      statically, at lint time   does SOME CI scenario commit to this identifier's agent?
                                 That promises the AGENT, not the identifier: assert.sh's
                                 must_find check passes when any route finds the agent,
                                 and the note above its must_contain_text probe says so. The
                                 scenario fails on its own name only when the identifier
                                 is the sole witness there.
      after the matrix runs      did the identifier actually appear? Only observations can
                                 answer that, and only after the scenarios that produce
                                 them have run.

    `--pending-ok` turns the first question on. `--reported` names the scenarios whose
    observations are current in this evaluation -- so the coverage job passes the list it
    just downloaded, and an identifier whose scenario DID report and still did not produce
    it is not pending, it is missing, and it fails. Bare `--gate` stays strict for anyone
    running it against a tree whose observations are current.
    """
    if "--pending-ok" not in argv:
        return set(), []
    reported = _reported(argv)
    keys, msgs = set(), []
    for agent in entries(data):
        for i in agent["identifiers"]:
            if i["state"] in COVERED_STATES:
                continue
            asserts = set(i.get("asserted_by_ci") or ())
            if not asserts:
                # Nothing in CI even claims this agent, so no run will ever settle it.
                # That IS statically knowable and stays a hard failure.
                continue
            if asserts & reported:
                # A scenario that asserts this agent reported in this evaluation and the
                # identifier still did not appear. That is the finding, not a wait.
                continue
            keys.add((agent["id"], i["route"], str(i["value"])))
            msgs.append(f"{agent['id']}: {i['route']}:{i['value']} awaits "
                        f"{', '.join(sorted(asserts))}")
    return keys, msgs


def _pending_note(msgs, reported_any):
    print(f"  {len(msgs)} await their first scenario run:")
    for m in msgs:
        print(f"    {m}")
    print("  Not a pass. The coverage job re-runs this gate on the run's observations, merged")
    print("  across scenarios and platforms: once a scenario named beside one has reported,")
    print("  it fails unless some observation proved it. The scenario itself asserts the")
    print("  agent, so it fails only if no other route found it.")
    if not reported_any:
        print("  Nothing reported in this evaluation, which is expected for a static run.")


def main():
    data = collect()
    if "--record" in sys.argv:
        i = sys.argv.index("--record")
        def opt(flag):
            return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else ""
        # --run-id falls back to GITHUB_RUN_ID so a workflow that forgets the flag still
        # records provenance. NOT the other way round: an explicit flag wins, because
        # test/run.sh drives a VM whose run id is the host's, not the guest's.
        record(sys.argv[i + 1], sys.argv[i + 2], opt("--os"), opt("--arch"),
               opt("--platform"), opt("--run-id") or os.environ.get("GITHUB_RUN_ID", ""),
               supersede="--supersede" in sys.argv, out=opt("--out") or None,
               allow_shrink="--allow-shrink" in sys.argv)
        return
    if "--json" in sys.argv:
        print(json.dumps(data, indent=2))
        return
    if "--markdown" in sys.argv:
        print(markdown(data), end="")
        return
    if "--write" in sys.argv:
        DOC.parent.mkdir(exist_ok=True)
        out = []
        for page, render in PAGES:
            page.write_text(render(data))
            out.append(str(page.relative_to(ROOT)))
        if README.exists():
            before = README.read_text()
            after = rewrite_readme(data, before)
            if after != before:
                README.write_text(after)
                out.append("README.md badge and counts")
        print("wrote " + ", ".join(out))
        return
    if "--pages-untouched" in sys.argv:
        sys.exit(pages_untouched(sys.argv[sys.argv.index("--pages-untouched") + 1]))
    if "--gate" in sys.argv or "--check" in sys.argv:
        PENDING_KEYS, PENDING_MSGS = _pending(data, sys.argv)
        UNPROVEN, UNPROVEN_WAITS = _unproven(data, sys.argv)
        PENDING_MSGS += UNPROVEN_WAITS

    if "--gate" in sys.argv:
        # NOTHING SHIPS IN THE CATALOG WITHOUT A REAL TEST. Fails on any identifier no CI
        # test covers, unless the catalog carries a dated reason for it.
        #
        # NO EXCUSE LIST. `untested:` let an identifier no test covers ship on a reason
        # and a date, and it held nothing for its entire life -- while remaining the one
        # way past this gate that did not require a machine to have produced the value.
        # An identifier is covered, or it is not here.
        bad = []
        for agent in entries(data):
            for i in agent["identifiers"]:
                # PENDING IS NOT COVERED, AND IT IS NOT A FAILURE EITHER. A scenario
                # commits to this identifier's agent but no run has reported yet -- the
                # only state where "we cannot know here" is the honest answer. There is no
                # `excused` branch any more: `untested:` let an identifier ship on a reason
                # and was deleted, so the remaining question is whether a run has spoken.
                if (agent["id"], i["route"], str(i["value"])) in PENDING_KEYS:
                    continue
                if i["state"] not in COVERED_STATES:
                    bad.append(f"{agent['id']}: {i['route']}:{i['value']} is {i['state']} "
                               f"-- no CI test covers it. Cover it, or remove it: an "
                               f"identifier no test can produce is a guess with a comment "
                               f"beside it, and the two are indistinguishable.")
        bad += [f"{u}. Prove it there, or take the platform off the agent." for u in UNPROVEN]
        if bad:
            print("catalog-gate: FAIL")
            for b in bad:
                print(f"  {b}")
            sys.exit(1)
        # The same numbers as every badge, from badge_for, so the gate cannot say "all 40"
        # while the page beside it says 38/38.
        covered, n, _ = badge_for(data)
        superseded = sum(1 for a in entries(data) for i in a["identifiers"]
                         if i["state"] == "superseded")
        print(f"catalog-gate: ok, {covered}/{n} identifiers are covered by a CI test, and "
              f"every agent on each platform it lists"
              + (f", {superseded} superseded excluded" if superseded else "")
              + (f", {len(PENDING_MSGS)} pending" if PENDING_MSGS else ""))
        if PENDING_MSGS:
            _pending_note(PENDING_MSGS, "--reported" in sys.argv)
        return

    if "--check" in sys.argv:
        # ANYTHING BELOW COMPLETE IS A RED BUILD, checked before staleness because a
        # correctly-generated page reporting partial coverage is still a failure.
        #
        # --gate already refuses an identifier no CI test covers, but it ACCEPTS an
        # `untested:` entry as an excuse -- so coverage could sit at 47/48 with a reason
        # recorded and every check green. That is the state this repo has no use for: the
        # figure is a gate, not a progress bar, and a page that can say "91%" invites
        # someone to read it as progress rather than as breakage.
        #
        # So the excuse mechanism no longer buys a green build. It still buys a REASON,
        # which is the part worth keeping: the failure below names the identifiers, and
        # `untested:` says why each one is there for whoever reads it.
        covered, coverable, _ = badge_for(data)
        # PENDING IS NOT SHORTFALL. Same split as the gate above and for the same reason:
        # on a PR that adds an identifier the observations predate it, so one a scenario is
        # about to prove is indistinguishable here from one it already failed to.
        # _pending() explains which side of the line each question lives on.
        short = [(a["id"], i["route"], i["value"], i["state"])
                 for a in entries(data) for i in a["identifiers"]
                 if i["state"] not in COVERED_STATES
                 and (a["id"], i["route"], str(i["value"])) not in PENDING_KEYS]
        if short:
            print(f"agent-status: FAIL -- coverage is {covered}/{coverable}, not complete.")
            for aid, route, value, state in short:
                print(f"  {aid}: {route}:{value} is {state}")
            print("  Every identifier must be covered by a CI test. Cover it, or remove it "
                  "-- an identifier no test can produce is a guess with a comment beside it.")
            sys.exit(1)
        if UNPROVEN:
            print("agent-status: FAIL -- an agent is listed on a platform nothing proves.")
            for u in UNPROVEN:
                print(f"  {u}")
            print("  Prove it there, or take the platform off the agent.")
            sys.exit(1)
        # THE PAGES AND README'S GENERATED FIELDS ARE WRITTEN ON MAIN, by docs.yml and by
        # scenarios.yml's collect job. While each pull request regenerated them, every
        # catalog pull request rewrote the same count lines: 19 of the 24 open on
        # 2026-12-21 conflicted there. --pages-ok is lint's. It still renders every page,
        # so one that cannot render fails, and it names what differs without failing on
        # it. Bare --check stays strict, for a tree main has finished writing: a release.
        readme = README.read_text() if README.exists() else ""
        if README.exists() and generated_fields(readme)["README.md's counts"] is None:
            print(f"agent-status: FAIL -- no line of README.md carries {COUNTS_MARK} beside "
                  f"the counts, so --write has nothing to keep current.")
            sys.exit(1)
        stale = stale_outputs(data)
        if stale and "--pages-ok" not in sys.argv:
            print(f"agent-status: FAIL -- stale: {', '.join(stale)}.")
            print("  On main, .github/workflows/docs.yml rewrites them after each merge: wait "
                  "for it, or dispatch it.")
            print("  On a branch this is expected and lint passes --pages-ok. Do not commit "
                  "a regenerated copy.")
            sys.exit(1)
        if stale:
            print(f"agent-status: ok, coverage is complete. NOT HELD TO THIS TREE "
                  f"(--pages-ok): {', '.join(stale)}, which main rewrites after the merge.")
        else:
            print("agent-status: ok, docs/agents.md and docs/limits.md match the catalog")
        return

    agents = data["agents"]
    agent_frameworks = data.get("agent_frameworks") or []
    mcp_servers = data.get("mcp_servers") or []
    n_ident = sum(len(a["identifiers"]) for a in entries(data))
    n_scen = sum(1 for a in agents if a["scenarios"])
    by_class = collections.defaultdict(list)
    for a in agents:
        by_class[a["classification"]].append(a)

    def entry_lines(a):
        print(f"    {a['name']:<22} {len(a['identifiers'])} identifiers"
              + (f"  [{', '.join(a['scenarios'])}]" if a["scenarios"] else ""))
        for i in a["identifiers"]:
            print(f"        {STATE_LABEL[i['state']]:<17} {i['route']}: {i['value']}")

    classes = [c for c in data["classifications"] if c in by_class]
    if classes:
        print(f"\n{'=' * 62}\nAGENTS\n{'=' * 62}")
        for cls in classes:
            print(f"\n  {cls}")
            for a in sorted(by_class[cls], key=lambda x: x["id"]):
                entry_lines(a)
    if agent_frameworks:
        print(f"\n{'=' * 62}\nAGENT FRAMEWORKS -- an agent may be built with one; none is claimed"
              f"\n{'=' * 62}\n")
        for a in sorted(agent_frameworks, key=lambda x: x["id"]):
            entry_lines(a)
    if mcp_servers:
        print(f"\n{'=' * 62}\nMCP SERVERS -- what an agent can reach; none is an agent"
              f"\n{'=' * 62}\n")
        for a in sorted(mcp_servers, key=lambda x: x["id"]):
            entry_lines(a)

    counts = ", ".join(f"{len(classify_mod.listed(data, k))} {k}" for k in classify_mod.LISTS)
    print(f"\n{counts}, {n_ident} identifiers.")
    print("  every one backed by a real install, or validate_catalog would have failed")
    n = lambda s: sum(1 for a in entries(data) for i in a["identifiers"] if i["state"] == s)
    # The same numbers as every badge and the page, from badge_for.
    covered, coverable, _ = badge_for(data)
    print(f"\nIDENTIFIERS COVERED BY A CI TEST   {covered}/{coverable}"
          f"   ({100 * covered // coverable}%)")
    # ONLY THE STATES THAT ARE ACTUALLY POPULATED, for the same reason the page no longer
    # prints the distribution: four of these are zero and must stay zero -- `--check` fails
    # the build otherwise -- so listing them reads as a scoreboard when it is a gate, and
    # the one non-zero row invites "what is that doing there".
    for state, note in (
            ("ci-install", "a scenario in the scenarios.yml matrix installs the software\n"
                           f"{'':>21}  and asserts the classifier finds it"),
            ("local-only", "proved only by a scenario CI does not run"),
            ("tested-absent", "a CI scenario installed the agent and it never showed up"),
            ("none", "nothing exercises it")):
        if n(state):
            print(f"  {STATE_LABEL[state]:<17}{n(state):>3}  {note}")
    if n("superseded"):
        print(f"\n  {n('superseded')} superseded identifier(s) are excluded: nothing installs them any "
              f"more, so no\n  scenario can cover one. Their fixture rows are the only "
              f"evidence there is.")
    # Only the unrecorded scenarios collect() found holding a count down.
    if data["floor_scenarios"]:
        print(f"\n  THIS IS A FLOOR. {len(data['floor_scenarios'])} scenario(s) are in the CI "
              f"matrix and have recorded\n  nothing yet: "
              f"{', '.join(data['floor_scenarios'])}")


if __name__ == "__main__":
    main()
