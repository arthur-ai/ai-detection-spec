#!/usr/bin/env python3
"""Does dist/projects.sql say so when it could not list a directory it meant to read?

    python3 osquery/test/test_projects_sql.py                     # SKIPs without osqueryi
    python3 osquery/test/test_projects_sql.py --require-osqueryi  # ci.yml's runtime jobs

Without Full Disk Access macOS refuses a listing of Desktop, Documents or Downloads, and
osquery returns no rows, exit 0, so a project there read as a machine with none. The
composite now writes its own `projects` marker, `unhealthy:incomplete`, naming each refused
directory (queries/projects.sql says how it tells). A CI runner's TCC state is not this
test's to set, so the refusal here is a directory this account cannot list, which answers
osquery the same way: its stat succeeds and its listing returns nothing. Measured against a
real TCC refusal instead: the walk over ~/Library of an account without Full Disk Access
named the 25 refused directories that hold something, and nothing it could list.

The shipped composite runs with its `homes` replaced by a temporary tree, and python_packages'
own roots emptied so that the machine's interpreters do not enter the result. Each
replacement must happen exactly once. Then bin/discover --write runs the same composite, to
prove the merge keeps the walk's marker over its own `ok`.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
from test_match_sql import check, failures, osqueryi_path, run_sql  # noqa: E402

ARTIFACT = ROOT / "dist" / "projects.sql"
HOMES = """  SELECT directory AS home FROM users
   WHERE directory LIKE '/Users/%' OR directory LIKE '/home/%' OR directory = '/root'
  UNION
  SELECT rtrim(path, '/') FROM file
   WHERE path LIKE '/home/%/' OR path = '/root/' OR path LIKE '/Users/%/'"""
OWN_ROOTS = "  FROM python_packages\nUNION ALL"


def substitute(sql, homes):
    for old in (HOMES, OWN_ROOTS):
        if sql.count(old) != 1:
            sys.exit(f"FAIL: {ARTIFACT.name} no longer has exactly one of:\n{old}")
    arms = " UNION ALL ".join("SELECT '" + h.replace("'", "''") + "' AS home" for h in homes)
    sql = sql.replace(HOMES, "  " + arms)
    return sql.replace(OWN_ROOTS, "  FROM (SELECT '' AS name, '' AS version, '' AS directory"
                                  " WHERE 0)\nUNION ALL")


def project(base):
    """A venv and a node project under `base`, each holding one framework and one agent's
    package, read the way osquery's tables read a real install. Only the frameworks may
    ship: in a project an agent's name is as often a dependency or a workspace."""
    # One string: test/test_ci_scope.py reads a bare "lib" as the test/lib directory.
    site = base / "agents/.venv/lib/python3.12/site-packages"
    for name in ("smolagents", "aider-chat"):
        meta = site / f"{name.replace('-', '_')}-1.0.0.dist-info"
        meta.mkdir(parents=True)
        (meta / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0.0\n")
    for name in ("ai", "@anthropic-ai/claude-code"):
        pkg = base / "web" / "node_modules" / name
        pkg.mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"name": name, "version": "4.0.0"}))


def markers(rows):
    return [r for r in rows if r.get("kind") == "scan" and r.get("id") == "projects"]


def bound_checks():
    """PROJECTS_SCAN_TIMEOUT is refused before anything runs unless bin/container-scan's
    whole_seconds admits it, so these need no osqueryi. A leading zero is refused, never read
    as octal, and the last value is one that base-10 shell arithmetic wraps to 1."""
    print("bin/discover --write and PROJECTS_SCAN_TIMEOUT")
    with tempfile.TemporaryDirectory() as tmp:
        for value in ("abc", "0", "00", "01", "010", "08", "1.5", "-5", "08x", " 6",
                      "10000", "18446744073709551617"):
            cache = os.path.join(tmp, "out.json")
            proc = subprocess.run([str(ROOT / "bin" / "discover"), "--write", cache],
                                  capture_output=True, text=True,
                                  env={**os.environ, "PROJECTS_SCAN_TIMEOUT": value})
            check(f"{value!r} is refused before any branch runs, and nothing is written",
                  proc.returncode == 1 and not os.path.exists(cache)
                  and "PROJECTS_SCAN_TIMEOUT needs whole seconds, 1 to 9999, with no leading "
                      f"zero (got '{value}')" in proc.stderr,
                  f"exit {proc.returncode}: {proc.stderr.strip()[-200:]}")
        # Read only under --write, so a value nothing reads cannot fail an attribute's read.
        missing = os.path.join(tmp, "none.json")
        proc = subprocess.run([str(ROOT / "bin" / "discover"), "--cache", missing],
                              capture_output=True, text=True,
                              env={**os.environ, "PROJECTS_SCAN_TIMEOUT": "abc"})
        check("--cache ignores it: a missing cache still answers no-cache",
              '"extra":"no-cache"' in proc.stdout
              and "PROJECTS_SCAN_TIMEOUT" not in proc.stderr,
              f"exit {proc.returncode}: {proc.stderr.strip()[-200:]}")


def main():
    bound_checks()
    osqi = osqueryi_path()
    if not osqi:
        if "--require-osqueryi" in sys.argv:
            sys.exit("FAIL: --require-osqueryi and no osqueryi found (set OSQI)")
        print("SKIP: no osqueryi on this machine; the projects composite cannot be run here")
        sys.exit(1 if failures else 0)
    shipped = ARTIFACT.read_text()
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="projects-sql."))
    locked = []
    try:
        readable, refused, root_refused = tmp / "readable", tmp / "refused", tmp / "rootless"
        project(readable / "code")
        project(refused / "Documents")
        (refused / "Empty").mkdir(parents=True)
        project(root_refused / "code")

        print("a home whose directories all list")
        rows = run_sql(osqi, substitute(shipped, [str(readable)]), timeout=120)
        check("both environments and both frameworks, no agent from a project, and no marker",
              {(r["kind"], r["id"]) for r in rows if r["kind"] in ("pip", "npm")}
              == {("pip", "smolagents"), ("npm", "ai")}
              and sum(r["kind"] in ("pysite", "nodeproj") for r in rows) == 2
              and not markers(rows), str(rows))

        if hasattr(os, "geteuid") and os.geteuid() == 0:
            print("SKIP: running as root, which lists a directory whatever its mode, so "
                  "no directory here can be refused")
        else:
            for d in (refused / "Documents", refused / "Empty", root_refused):
                d.chmod(0)
                locked.append(d)
            print("\na refused top-level directory, a refused empty one, and a refused home")
            rows = run_sql(osqi, substitute(shipped, [str(readable), str(refused),
                                                      str(root_refused)]), timeout=120)
            got = markers(rows)
            named = got[0]["loc"].split(", ") if len(got) == 1 else []
            check("one marker, unhealthy:incomplete", len(got) == 1
                  and got[0]["extra"] == "unhealthy:incomplete", str(got))
            check("it names the refused directory and the refused home",
                  sorted(named) == sorted([str(refused / "Documents"), str(root_refused)]),
                  str(named))
            check("not the refused empty directory, which hides nothing",
                  str(refused / "Empty") not in named, str(named))
            check("the readable home's frameworks still arrive",
                  {r["id"] for r in rows if r["kind"] in ("pip", "npm")} == {"smolagents", "ai"},
                  str([r["id"] for r in rows if r["kind"] in ("pip", "npm")]))

            print("\nbin/discover --write, with this composite as its projects branch")
            composite = tmp / "projects.sql"
            composite.write_text(substitute(shipped, [str(refused)]))
            cache, status = tmp / "out.json", tmp / "status.txt"
            proc = subprocess.run([str(ROOT / "bin" / "discover"), "--write", str(cache),
                                   "--status", str(status)], capture_output=True, text=True,
                                  env={**os.environ, "OSQI": osqi,
                                       "DISCOVER_PROJECTS": str(composite)}, timeout=600)
            out = json.loads(cache.read_text()) if cache.exists() else []
            got = [r["extra"] for r in markers(out)]
            check("the cache's projects marker is the walk's, not the merge's ok",
                  proc.returncode == 0 and got == ["unhealthy:incomplete"],
                  f"exit {proc.returncode}, markers {got}: {proc.stderr.strip()[-300:]}")
            check("and the status line says so",
                  "projects=unhealthy:incomplete" in (status.read_text() if status.exists()
                                                      else ""),
                  status.read_text() if status.exists() else "(no status written)")

            # THE BOUND THE MARKER NAMES IS THE ONE THAT FIRED: a walk that counts until it is
            # killed under the smallest bound whole_seconds admits.
            print("\nbin/discover --write, PROJECTS_SCAN_TIMEOUT=1, a walk that never ends")
            slow = tmp / "slow.sql"
            slow.write_text("WITH RECURSIVE c(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM c "
                            "WHERE n < 4000000000) SELECT 'pysite' AS kind, '' AS id, "
                            "'' AS ver, '' AS loc, '' AS extra, '' AS perms FROM c "
                            "WHERE n = 0;\n")
            cache = tmp / "slow.json"
            proc = subprocess.run([str(ROOT / "bin" / "discover"), "--write", str(cache)],
                                  capture_output=True, text=True,
                                  env={**os.environ, "OSQI": osqi, "DISCOVER_PROJECTS": str(slow),
                                       "PROJECTS_SCAN_TIMEOUT": "1"}, timeout=600)
            out = json.loads(cache.read_text()) if cache.exists() else []
            got = [r["extra"] for r in markers(out)]
            check("the marker names the bound, timeout:1",
                  proc.returncode == 0 and got == ["timeout:1"],
                  f"exit {proc.returncode}, markers {got}: {proc.stderr.strip()[-300:]}")
            check("...and so does the log line",
                  "no answer in 1s" in proc.stderr, proc.stderr.strip()[-300:])
    finally:
        for d in locked:
            d.chmod(0o755)
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\nprojects sql: {'FAIL (' + str(len(failures)) + ')' if failures else 'PASS'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
