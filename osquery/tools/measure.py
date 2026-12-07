#!/usr/bin/env python3
"""Time each query and enforce its declared cost band.

    tools/measure.py            measure and print
    tools/measure.py --check    fail if any query exceeds its declared band

A query must be fast in its WORST state, not its typical one. A synchronous reporting
path gives it seconds, and a value channel gives it kilobytes; overrun either and the
machine reports nothing, which is indistinguishable from a machine with nothing on it.
Performance decides whether a device is seen at all.

The 10s gate below is SELF-IMPOSED. No macOS management tool documents a per-script
timeout that we could find, so it is a budget chosen to keep collection brisk, not a
platform limit.

The failure this exists to catch is a query that blocks on an external dependency.
A `docker_images` branch cost 0.35s with Docker absent and 10.4s with Docker
installed-but-stopped, returning zero rows either way, and took the whole query from
1.0s to 11.2s. It measured fine on a machine that had no Docker at all, which is
precisely the state that hides it.
"""
import argparse
import json
import pathlib
import re
import platform as _platform
import shutil
import subprocess
import sys
import time

import build

ROOT = pathlib.Path(__file__).resolve().parent.parent


def bin_default(script, var):
    """The default bin/SCRIPT gives VAR, declared as `VAR="${ENV:-N}"`. READ, NOT COPIED, so
    a gate cannot time an artifact against a bound the endpoint no longer runs it under."""
    found = re.search(r'^' + var + r'="\$\{\w+:-(\d+)\}"$', (ROOT / "bin" / script).read_text(),
                      re.M)
    if not found:
        sys.exit(f"measure: osquery/bin/{script} no longer declares {var}'s default as "
                 f'{var}="${{ENV:-N}}", so this gate cannot read the bound it measures against')
    return float(found.group(1))


# The bound the projects branch runs under, set from the measurement in queries/COST.md;
# raise it from another, never from the band.
PROJECTS_BOUND = bin_default("discover", "PROJECTS_SCAN_TIMEOUT")
BANDS = {"fast": 1.0, "slow": 5.0, "expensive": float("inf"), "scheduled": PROJECTS_BOUND}

# The gate fires at band * TOLERANCE, not at the band itself.
#
# A band is a declaration of intent that a reader can trust; the gate exists to catch a
# query that *blocks*, which is an order-of-magnitude event. Enforcing the two at the same
# number conflates them, and the boundary case flaps: apps.sql measured 0.81s and 1.14s on
# consecutive runs of the same commit on the same runner image. A gate that fails randomly
# trains people to re-run it, and then a real stall gets re-run too.
#
# 2.0 is wide enough to absorb hosted-runner variance and still an order of magnitude below
# the 10.24s docker_images stall this exists to catch.
TOLERANCE = 2.0
RUNS = 3
# Well above any band, and there only so a blocking query fails the gate instead of
# hanging it. A run that hits this is reported as inf seconds, which no band tolerates.
TIMEOUT = 60
# The wall clock bin/container-scan gives the deep artifact.
DEEP_BOUND = bin_default("container-scan", "SCAN_TIMEOUT")
# The macOS pair first so a Mac's answer does not change, then Linux, where both the deb
# and the rpm install to /usr/bin, then where the Windows MSI installs. The POSIX entries are
# kept in step with bin/container-scan's osqueryi_path.
OSQI_CANDIDATES = ["/usr/local/bin/osqueryi",
                   "/opt/osquery/lib/osquery.app/Contents/MacOS/osqueryi",
                   "/usr/bin/osqueryi", r"C:\Program Files\osquery\osqueryi.exe", "osqueryi"]

# docker_* is in osquery's specs/posix alone, and Windows osqueryi refuses a flag it has no
# table for: `ERROR: unknown command line flag 'docker_socket'`, exit 1, nothing on stdout
# (measured, windows-2025). Passed there, every query here would read as broken.
DOCKER_FLAGS = (["--docker_socket", "/nonexistent/docker.sock"]
                if build.runs_on("posix", build.HOST_PLATFORM) else [])


def osqueryi():
    for c in OSQI_CANDIDATES:
        if pathlib.Path(c).exists() or shutil.which(c):
            return c
    sys.exit("osqueryi not found")


def body(text):
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines)
                  if l.strip() and not l.lstrip().startswith("--")), 0)
    return "\n".join(lines[start:]).strip().rstrip(";")


def measure(binary, sql, runs=RUNS, timeout=TIMEOUT):
    """Best of N. The floor is the honest number: anything above it is scheduler
    noise, and we are looking for queries that block, not for microbenchmarks.

    BOUNDED, AND POINTED AWAY FROM LOCAL DOCKER, for the same two reasons
    tools/check_pack.py is. This function is handed every file in queries/, containers.sql
    included, and `docker_images` has no timeout of its own -- so on a Mac with Docker
    Desktop mid-startup this hung indefinitely instead of failing, and `measure.py --check`
    is step 5 of the release checklist. A hang there reads as a broken machine rather than
    as the finding it is. The socket path cannot exist, so the number this reports is the
    absent case on every machine, which is at least the same number everywhere; the states
    that block are measured by test/docker_states.sh, which can produce them on demand.
    """
    best, rows = float("inf"), 0
    for _ in range(runs):
        start = time.time()
        # ON STDIN, as bin/discover runs an artifact: an argument beginning with `--` is read
        # as a flag, and Windows caps a command line at 32,767 characters.
        try:
            out = subprocess.run([binary, *DOCKER_FLAGS, "--json"], input=sql + ";\n",
                                 capture_output=True, text=True, encoding="utf-8",
                                 timeout=timeout)
        except subprocess.TimeoutExpired:
            return float("inf"), -1
        best = min(best, time.time() - start)
        try:
            rows = len(json.loads(out.stdout))
        except (json.JSONDecodeError, ValueError):
            rows = -1
    return best, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail on an overrun")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    binary = osqueryi()
    results, failures = [], []

    # ONLY THIS PLATFORM'S QUERIES, and this is a correctness fix rather than a
    # nicety. Measuring a Linux query on macOS reported `packages-linux.sql  fast  0.24s
    # 0 rows` -- which is not a measurement at all: `deb_packages` does not exist here, so
    # osqueryi errored, returned nothing and did it quickly. That is exactly the failure
    # this file's own header warns about: "the failing query then returns instantly, which
    # reads as a SPEEDUP if you happen to be timing it." A band held by a query that never
    # ran is a band nobody is holding.
    plat = build.HOST_PLATFORM
    if plat is None:
        sys.exit(f"measure: unsupported platform {_platform.system()}")
    skipped = []

    for path in sorted((ROOT / "queries").glob("*.sql")):
        text = path.read_text()
        head = []
        for line in text.splitlines():
            if line.strip() and not line.lstrip().startswith("--"):
                break
            head.append(line)
        declared = (re.search(r"^--\s*platform:\s*(\S+)", "\n".join(head), re.M)
                    or [None, ""])[1]
        if not build.runs_on(declared, plat):
            skipped.append(f"{path.name}({declared})")
            continue
        band = (re.search(r"^--\s*cost:\s*(\w+)", text, re.M) or [None, "fast"])[1]
        if band == "extension":
            # Its table is not in core osquery, so on a runner without the extension the
            # statement fails in milliseconds, and a failure timed is a speed recorded.
            # Skipped by name, as the other platform's queries are.
            skipped.append(f"{path.name}(extension)")
            continue
        budget = BANDS[band]
        ceiling = budget * TOLERANCE
        # A scheduled query is a home walk measured once, under its own ceiling: three runs
        # of forty seconds is two minutes of the gate for a number the disk decides, not the
        # scheduler, and the 60s subprocess cap would report its band as inf.
        sched = band == "scheduled"
        seconds, rows = measure(binary, body(text), runs=1 if sched else RUNS,
                                timeout=max(TIMEOUT, ceiling) if sched else TIMEOUT)
        over = seconds > ceiling
        results.append({"query": path.name, "band": band, "seconds": round(seconds, 2),
                        "rows": rows, "over_budget": over,
                        "over_declared": seconds > budget})
        if over:
            failures.append(f"{path.name}: {seconds:.2f}s exceeds the '{band}' band "
                            f"({budget}s) even allowing {TOLERANCE}x for runner variance")

    # THE ARTIFACT FOR THIS PLATFORM, for the same reason as the loop above.
    composed = ROOT / "dist" / f"discovery-{plat}.sql"
    total, total_rows = measure(binary, body(composed.read_text()))
    results.append({"query": f"dist/{composed.name}", "band": "composed",
                    "seconds": round(total, 2), "rows": total_rows,
                    "over_budget": total > 10.0})
    if total > 10.0:
        failures.append(f"dist/{composed.name}: {total:.2f}s exceeds the self-imposed "
                        f"10s budget")

    # The deep artifact, measured against the bound bin/container-scan gives it rather than
    # against the composed budget. It is a separate process with its own bound,
    # so 10s is not its ceiling -- the wall clock is, and a deep artifact that cannot
    # finish inside its own bound on the ABSENT case is broken for a different reason than
    # a slow one.
    #
    # Both bounded artifacts are `posix` (tools/build.py refuses an expensive or scheduled
    # query that is not), so on another platform they name tables osqueryi does not have and
    # are skipped by name. On posix a missing one FAILS: timed only when it existed, an
    # absent artifact read as PASS, and bin/discover --write cannot run without projects.sql.
    def present(path):
        if not build.runs_on("posix", plat):
            skipped.append(f"{path.name}(posix)")
            return False
        if not path.exists():
            failures.append(f"dist/{path.name}: missing, so nothing timed it; "
                            f"python3 osquery/tools/build.py writes it")
            return False
        return True

    deep = ROOT / "dist" / "discovery-deep.sql"
    if present(deep):
        secs, rows = measure(binary, body(deep.read_text()))
        results.append({"query": "dist/discovery-deep.sql", "band": "deep",
                        "seconds": round(secs, 2), "rows": rows,
                        "over_budget": secs > DEEP_BOUND})
        if secs > DEEP_BOUND:
            failures.append(f"dist/discovery-deep.sql: {secs:.2f}s exceeds the {DEEP_BOUND}s "
                            f"wall clock bin/container-scan allows it, with no daemon to "
                            f"answer -- so it would time out on every endpoint")

    # The projects composite, against the bound bin/discover --write gives it, for the same
    # reason as the deep artifact. Once, unprivileged: it walks this account's home, which is
    # the walk an endpoint pays per user.
    projects = ROOT / "dist" / "projects.sql"
    if present(projects):
        secs, rows = measure(binary, body(projects.read_text()), runs=1,
                             timeout=max(TIMEOUT, PROJECTS_BOUND * TOLERANCE))
        results.append({"query": "dist/projects.sql", "band": "projects",
                        "seconds": round(secs, 2), "rows": rows,
                        "over_budget": secs > PROJECTS_BOUND})
        if secs > PROJECTS_BOUND:
            failures.append(f"dist/projects.sql: {secs:.2f}s exceeds the {PROJECTS_BOUND}s "
                            f"bound bin/discover --write gives the projects branch, so it "
                            f"would be killed and report timeout:{int(PROJECTS_BOUND)}")

    # STDERR, NOT STDOUT. `--json` output is piped into tools/check_output.py, so
    # anything else on stdout corrupts it -- this line went to stdout first and broke the
    # macOS performance job with "Expecting value: line 1 column 3", which reads like a
    # query returning nothing rather than like a note printed in front of the JSON.
    if skipped:
        print(f"  skipped (other platform): {', '.join(skipped)}", file=sys.stderr)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(f"  {'query':22} {'band':10} {'seconds':>8} {'rows':>6}")
        for r in results:
            flag = "  OVER" if r["over_budget"] else (
                "  over declared band, within tolerance" if r.get("over_declared") else "")
            print(f"  {r['query']:22} {r['band']:10} {r['seconds']:8.2f} {r['rows']:6}{flag}")

    # The verdict goes to stderr under --json for the same reason the skipped line does:
    # `--check --json > file` is one measurement serving both the gate and the artifact,
    # and a PASS line after the array would make the file unparseable.
    verdict = sys.stderr if args.json else sys.stdout
    if args.check and failures:
        print("\nperformance: FAIL", file=verdict)
        for f in failures:
            print(f"  {f}", file=verdict)
        sys.exit(1)
    if args.check:
        print("\nperformance: PASS", file=verdict)


if __name__ == "__main__":
    main()
