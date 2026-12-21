#!/usr/bin/env python3
"""Does dist/discovery-mcp.sql say `ok` only when every account was read in full?

    python3 osquery/test/test_mcp_sql.py                     # SKIPs without osqueryi
    python3 osquery/test/test_mcp_sql.py --require-osqueryi  # ci.yml's runtime jobs

No CI job loads the Mac Admins extension except the two MCP scenario runs, so the artifact
cannot run here as shipped. This replaces its one `FROM mcp_servers s` with a table of the
same columns holding rows shaped as v1.5.5 writes them, its `users` with the accounts
below, its `os_version` with the platform a case names, and its `file` with the
directories a case needs. It then asserts the
marker each case must produce in core osqueryi.
Each replacement must happen exactly once, so a query that changes shape fails here rather
than testing something else. The real table runs where a scenario installs the extension.

The cases are the ones that went wrong or were measured. The empty-account row read `ok`
in the first draft of the query, and so did a project in cloud storage, because a sentence
prefix hid it. The refused file is the row a root LaunchDaemon without Full Disk Access got
for a `.mcp.json` in ~/Documents, measured in a macOS 26.6.2 VM with SIP on.

It also runs bin/discover: --mcp on a machine without the extension must say
`requires:mcp_servers` and keep the base rows, so must --extension at a missing file, naming
it in `loc`, and --cache with --mcp is refused.

And it holds the seam between bin/discover and bin/mcp-scan, the opt-in MCP extension's
script, which a default bundle does not carry. bin/mcp-scan alone prints one array with its
marker. bin/discover without that file says `requires:mcp-scan` and keeps the base rows, and
so does the default bundle. The bundle built with --mcp reaches the file. Every osqueryi of
one scan runs in one TMPDIR (bin/mcp-scan has the reason). These cases run against a
stand-in osqueryi and a one-row base query, so no runner's load decides them.
"""
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools"))
from test_match_sql import check, failures, osqueryi_path  # noqa: E402

ARTIFACT = ROOT / "dist" / "discovery-mcp.sql"
COLUMNS = ("user", "user_id", "client", "source_path", "server_name", "transport",
           "command_basename", "package_manager", "package_name", "url_endpoint",
           "pinned_version", "disabled", "approval_state", "scan_complete", "warning")


def q(v):
    return str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'"


def table(rows):
    """A subquery with mcp_servers' columns, holding `rows` (dicts; missing keys are '')."""
    if not rows:
        return "(SELECT " + ", ".join(f"'' AS {c}" for c in COLUMNS) + " WHERE 0)"
    arms = []
    for r in rows:
        r = {"transport": "unknown", "disabled": 0, "approval_state": "not_applicable",
             "scan_complete": 0, **r}
        arms.append("SELECT " + ", ".join(f"{q(r.get(c, ''))} AS {c}" for c in COLUMNS))
    return "(" + " UNION ALL ".join(arms) + ")"


# The accounts every case joins to, in place of this machine's: root, a service account
# outside the home roots as Debian's `sync` is, macOS's `_mbsetupuser`, whose home does not
# exist, a person under /Users, a person whose home is outside the home roots, and `nobody`,
# who cannot log in.
USERS = ((0, "/var/root", "/bin/sh"), (4, "/bin", "/bin/sync"),
         (248, "/var/setup", "/bin/bash"), (501, "/Users/me", "/bin/zsh"),
         (1001, "/srv/users/dana", "/bin/bash"), (65534, "/nonexistent", "/usr/sbin/nologin"))
# The declared homes that exist as directories, unless a case says otherwise.
EXISTING = ("/var/root", "/bin", "/Users/me", "/srv/users/dana")


def homes(paths):
    if not paths:
        return "(SELECT '' AS path, '' AS type WHERE 0)"
    return "(" + " UNION ALL ".join(f"SELECT {q(p)} AS path, 'directory' AS type"
                                    for p in paths) + ")"


def substitute(sql, rows, dirs, existing=EXISTING, files=(), users=(), platform="ubuntu"):
    """`existing` are directories, `files` regular files, `users` accounts beside USERS, as
    (uid, directory, shell), and `platform` os_version's answer, None for no row."""
    accounts = "(" + " UNION ALL ".join(
        f"SELECT {uid} AS uid, {q(d)} AS directory, {q(s)} AS shell"
        for uid, d, s in USERS + tuple(users)) + ")"
    exist = "(" + " UNION ALL ".join(
        [f"SELECT {q(p)} AS path, 'directory' AS type" for p in existing]
        + [f"SELECT {q(p)} AS path, 'regular' AS type" for p in files]) + ")"
    os = (f"(SELECT {q(platform)} AS platform)" if platform is not None
          else "(SELECT '' AS platform WHERE 0)")
    for old, new in (("FROM mcp_servers s", f"FROM {table(rows)} s"),
                     ("FROM os_version", f"FROM {os}"),
                     ("FROM users a", f"FROM {accounts} a"),
                     ("FROM users u", f"FROM {accounts} u"),
                     ("FROM users)", f"FROM {accounts})"),
                     ("FROM file h", f"FROM {exist} h"),
                     ("FROM file f", f"FROM {homes(dirs)} f")):
        if sql.count(old) != 1:
            raise SystemExit(f"FAIL: {ARTIFACT.name} has {sql.count(old)} of {old!r}, and "
                             f"this test replaces exactly one; update it with the query")
        sql = sql.replace(old, new)
    return sql


def run(osqi, sql):
    proc = subprocess.run([osqi, "--json"], input=sql, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"osqueryi exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    return json.loads(proc.stdout or "[]")


def main():
    require = "--require-osqueryi" in sys.argv
    osqi = osqueryi_path()
    if not osqi:
        if require:
            sys.exit("FAIL: --require-osqueryi and no osqueryi found (set OSQI)")
        print("SKIP: no osqueryi on this machine; the MCP artifact cannot be run here")
        return
    sql = ARTIFACT.read_text()

    mine = {"user": "me", "user_id": "501", "source_path": "/Users/me"}
    sync = {"user": "sync", "user_id": "4", "source_path": "/bin"}
    dana = {"user": "dana", "user_id": "1001", "source_path": "/srv/users/dana"}
    root = {"user": "root", "user_id": "0", "source_path": "/var/root"}
    mcp_server = {**mine, "client": "cursor", "source_path": "/Users/me/.cursor/mcp.json",
                  "server_name": "github", "transport": "stdio", "command_basename": "npx",
                  "package_manager": "npx", "package_name": "@modelcontextprotocol/server-github",
                  "scan_complete": 1}
    nobody = {"user": "", "user_id": "", "source_path": "/Users" if sys.platform == "darwin"
              else "/home"}
    # A uid from 501 to 999 with its home outside the home roots: a Mac person whose home
    # was moved to another volume, or a Linux system account.
    vol = {"user": "vol", "user_id": "502", "source_path": "/Volumes/ext/vol"}
    on_volume = {"users": ((502, "/Volumes/ext/vol", "/bin/zsh"),),
                 "existing": EXISTING + ("/Volumes/ext/vol",)}

    cases = [
        ("every row complete", [mcp_server], [], "ok"),
        ("no rows at all: every home read, nothing configured", [], [], "ok"),
        ("the roster could not be read: one row naming no account",
         [{**nobody, "warning": "the osquery users table could not be read, so no account "
                                "could be confirmed or ruled out"}], [], "unhealthy:incomplete"),
        ("a recorded project outside the home is a boundary, not a loss",
         [mcp_server, {**mine, "client": "claude_code",
                       "warning": "recorded projects lie outside this account's home and were "
                                  "not inspected [count=3]"}], [], "ok"),
        ("a recorded project in cloud storage is a loss",
         [mcp_server, {**mine, "client": "claude_code",
                       "warning": "recorded projects are held by a cloud storage provider and "
                                  "were not inspected [count=1]"}], [], "unhealthy:incomplete"),
        ("a file macOS refused, as a LaunchDaemon without Full Disk Access gets it",
         [mcp_server, {**mine, "client": "unknown",
                       "warning": "this configuration file could not be read, so any servers it "
                                  "declares are not listed [reason=denied]"}],
         [], "unhealthy:incomplete"),
        ("approval settings macOS refused: the state is unknown, nothing is missing",
         [mcp_server, {**mine, "client": "claude_code",
                       "warning": "a settings file recording which project servers are approved "
                                  "exists and could not be used, so the approval state of the "
                                  "servers it governs is reported as unknown rather than guessed "
                                  "[reason=denied; key=settings_json]"}], [], "ok"),
        ("a person's home that does not exist, as an offline network home",
         [mcp_server, {**nobody, "warning": "accounts with no usable home directory were not "
                                            "inspected; query a specific user to see which "
                                            "[count=2]"}], [], "unhealthy:incomplete",
         {"existing": ("/var/root", "/bin", "/Users/me")}),
        ("a person whose home is a file, not a directory",
         [mcp_server], [], "unhealthy:incomplete",
         {"existing": ("/var/root", "/bin", "/Users/me"), "files": ("/srv/users/dana",)}),
        ("a person who declares no home at all",
         [mcp_server], [], "unhealthy:incomplete", {"users": ((1002, "", "/bin/bash"),)}),
        ("a service account who declares no home is not a person",
         [mcp_server], [], "ok", {"users": ((300, "", "/bin/bash"),)}),
        ("login accounts with no home to read, as macOS's _mbsetupuser, in one row naming "
         "no account",
         [mcp_server, {**nobody, "warning": "accounts with no usable home directory were not "
                                            "inspected; query a specific user to see which "
                                            "[count=1]"}], [], "ok"),
        ("a loss for a service account outside the home roots, as `sync` on Debian",
         [mcp_server, {**sync, "warning": "this account's home directory is a symlink or "
                                            "reparse point, which is not followed, so its "
                                            "configuration is not listed"}], [], "ok"),
        ("a loss for a person whose home is outside the home roots, as /srv/users",
         [mcp_server, {**dana, "warning": "this account's home directory could not be opened, so "
                                          "none of its configuration is listed [reason=denied]"}],
         [], "unhealthy:incomplete"),
        ("a loss for a Mac person whose home is on another volume, at macOS's uid 502",
         [mcp_server, {**vol, "warning": "this account's home directory could not be opened, so "
                                         "none of its configuration is listed [reason=denied]"}],
         [], "unhealthy:incomplete", {**on_volume, "platform": "darwin"}),
        ("the same loss at uid 502 on Linux, where that uid is a system account's",
         [mcp_server, {**vol, "warning": "this account's home directory could not be opened, so "
                                         "none of its configuration is listed [reason=denied]"}],
         [], "ok", on_volume),
        ("os_version answers nothing: the Mac bound, which counts more",
         [mcp_server, {**vol, "warning": "this account's home directory could not be opened, so "
                                         "none of its configuration is listed [reason=denied]"}],
         [], "unhealthy:incomplete", {**on_volume, "platform": None}),
        ("a Mac person whose home is on a volume that is not mounted",
         [mcp_server], [], "unhealthy:incomplete",
         {"users": on_volume["users"], "platform": "darwin"}),
        ("two accounts share a service account's uid and one is a person: the loss counts",
         [mcp_server, {**sync, "warning": "this account's home directory could not be opened, so "
                                          "none of its configuration is listed [reason=denied]"}],
         [], "unhealthy:incomplete",
         {"users": ((4, "/home/alias", "/bin/bash"),), "existing": EXISTING + ("/home/alias",)}),
        ("a loss for root, wherever its home is",
         [mcp_server, {**root, "warning": "this account's home directory could not be opened, so "
                                          "none of its configuration is listed [reason=denied]"}],
         [], "unhealthy:incomplete"),
        ("an MCP server row the extension marks incomplete",
         [{**mcp_server, "scan_complete": 0}], [], "unhealthy:incomplete"),
        ("a sentence the list does not know, naming no account, fails safe",
         [mcp_server, {**nobody, "warning": "something new went wrong"}], [],
         "unhealthy:incomplete"),
        ("a home under /home that no account declares, as an LDAP user's",
         [mcp_server], ["/home/ghost-ldap-user/"], "unhealthy:incomplete"),
        ("/home/lost+found is not a home", [mcp_server], ["/home/lost+found/"], "ok"),
        ("/home/linuxbrew, Homebrew's prefix, is not a home",
         [mcp_server], ["/home/linuxbrew/"], "ok"),
    ]
    print("\nthe marker, case by case")
    for label, rows, dirs, want, *more in cases:
        out = run(osqi, substitute(sql, rows, dirs, **(more[0] if more else {})))
        got = [r["extra"] for r in out if r["kind"] == "scan" and r["id"] == "mcp"]
        check(f"{label}: {want}", got == [want], f"got {got}")

    print("\nthe rows")
    disabled = {**mcp_server, "server_name": "off", "disabled": 1}
    diag = {**mine, "warning": "this configuration file could not be read, so any servers "
                               "it declares are not listed [reason=denied]"}
    out = run(osqi, substitute(sql, [mcp_server, disabled, diag], []))
    rows = [r for r in out if r["kind"] == "mcp"]
    check("one row per MCP server, and none for a diagnostic", [r["id"] for r in rows]
          == ["github", "off"], f"got {[r['id'] for r in rows]}")
    out2 = run(osqi, substitute(sql, [mcp_server, disabled, diag], [],
                                users=((501, "/Users/alias", "/bin/zsh"),),
                                existing=EXISTING + ("/Users/alias",)))
    check("two accounts sharing a uid do not double its MCP servers",
          [r["id"] for r in out2 if r["kind"] == "mcp"] == ["github", "off"],
          f"got {[r['id'] for r in out2 if r['kind'] == 'mcp']}")
    check("six columns, in order", all(list(r) == ["kind", "id", "ver", "loc", "extra", "perms"]
                                       or set(r) == {"kind", "id", "ver", "loc", "extra", "perms"}
                                       for r in out), f"got {[list(r) for r in out][:1]}")
    extra = [json.loads(r["extra"]) for r in rows]
    check("extra carries the package and the client",
          extra[0].get("package") == mcp_server["package_name"]
          and extra[0].get("client") == "cursor", str(extra[0]))
    check("an MCP server the file disables says so", extra[1].get("state") == "disabled",
          str(extra[1]))
    check("perms, the working column, never leaves the statement",
          all(r["perms"] == "" for r in out), str([r["perms"] for r in out]))
    check("no warning text reaches a row", "could not be read" not in json.dumps(out))

    print("\nbin/discover")
    discover = ROOT / "bin" / "discover"
    autoload = ("/var/osquery/extensions.load" if sys.platform == "darwin"
                else "/etc/osquery/extensions.load")
    if os.path.exists(autoload):
        print(f"  (skipped the no-extension case: {autoload} exists here)")
    else:
        proc = subprocess.run([str(discover), "--mcp"], capture_output=True, text=True,
                              env={**os.environ, "OSQI": osqi})
        out = json.loads(proc.stdout or "[]") if proc.returncode == 0 else []
        marker = [r["extra"] for r in out if r.get("kind") == "scan" and r.get("id") == "mcp"]
        check("--mcp without the extension: the base rows and requires:mcp_servers",
              proc.returncode == 0 and marker == ["requires:mcp_servers"]
              and any(r.get("kind") != "scan" for r in out),
              f"exit {proc.returncode}, marker {marker}: {proc.stderr.strip()[-200:]}")
        # An extension installed under another name, such as the Linux build's `.amd64.ext`,
        # read `error` with an empty `loc`: osqueryi's watcher cannot launch the file, so the
        # registry guard exits 78, and discover dropped the guard's answer.
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "macadmins_extension.ext")
            proc = subprocess.run([str(discover), "--extension", missing], capture_output=True,
                                  text=True, env={**os.environ, "OSQI": osqi})
        out = json.loads(proc.stdout or "[]") if proc.returncode == 0 else []
        marker = [(r["extra"], r["loc"]) for r in out
                  if r.get("kind") == "scan" and r.get("id") == "mcp"]
        check("--extension at a missing file: the base rows and requires:mcp_servers at it",
              proc.returncode == 0 and marker == [("requires:mcp_servers", missing)]
              and any(r.get("kind") != "scan" for r in out),
              f"exit {proc.returncode}, marker {marker}: {proc.stderr.strip()[-200:]}")
        check("--extension at a missing file: stderr names the file, not the flag to pass",
              f"extension at {missing} did not load" in proc.stderr
              and "--extension PATH" not in proc.stderr, proc.stderr.strip()[-300:])
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run([str(discover), "--cache", os.path.join(tmp, "x.json"), "--mcp"],
                              capture_output=True, text=True)
        check("--cache with --mcp is refused, with nothing on stdout",
              proc.returncode == 1 and not proc.stdout and "--mcp" in proc.stderr,
              f"exit {proc.returncode}: {proc.stderr.strip()}")

    def mcp_markers(stdout):
        """(every row, the (extra, loc) of each mcp marker) in one JSON array on stdout."""
        try:
            rows = json.loads(stdout or "[]")
        except ValueError:
            return [], [("not JSON", stdout[:80])]
        return rows, [(r["extra"], r["loc"]) for r in rows
                      if r.get("kind") == "scan" and r.get("id") == "mcp"]

    print("\nthe seam: bin/mcp-scan is an opt-in extension of bin/discover")
    with tempfile.TemporaryDirectory() as tmp:
        # A STAND-IN osqueryi AND A ONE-ROW BASE QUERY, because what is held here is the
        # shell: which file runs, which marker says it is missing, where each osqueryi works.
        # The stand-in records every call and answers the MCP branch's two as osqueryi was
        # measured to when it cannot launch the extension (bin/mcp-scan): no such table, then
        # a count of 0 and exit 78. Every other call is the real one. The real osqueryi waits
        # 10s on each such start and has passed the 30s bound on a loaded runner (CI run
        # 49328467791), so only the case above asks it.
        log, standin = os.path.join(tmp, "calls.log"), os.path.join(tmp, "osqueryi")
        with open(standin, "w") as fh:
            fh.write("#!/bin/bash\n"
                     f"printf '%s\\t%s\\n' \"${{TMPDIR:-}}\" \"$*\" >> {shlex.quote(log)}\n"
                     "case \" $* \" in\n"
                     "  *' --extensions_require '*' --csv '*) echo 0; exit 78 ;;\n"
                     "  *' --extensions_require '*)\n"
                     "    echo 'Error: near line 12: no such table: mcp_servers' >&2; exit 1 ;;\n"
                     "esac\n"
                     f"exec {shlex.quote(osqi)} \"$@\"\n")
        os.chmod(standin, 0o755)
        one_row = os.path.join(tmp, "base.sql")
        with open(one_row, "w") as fh:
            fh.write("SELECT 'file' AS kind, '/seam' AS id, '' AS ver, '/seam' AS loc, "
                     "'' AS extra, '' AS perms;\n")
        env = {**os.environ, "OSQI": standin, "DISCOVER_BASE": one_row}
        missing = os.path.join(tmp, "macadmins_extension.ext")

        def calls():
            """[(TMPDIR, arguments)] of every osqueryi call so far, then forget them."""
            got = [line.split("\t", 1) for line in open(log).read().splitlines()] \
                if os.path.exists(log) else []
            open(log, "w").close()
            return got

        # The script alone.
        proc = subprocess.run([str(ROOT / "bin" / "mcp-scan"), "--extension", missing],
                              capture_output=True, text=True, env=env)
        rows, marker = mcp_markers(proc.stdout)
        asked = [argv for _, argv in calls()]
        check("bin/mcp-scan alone prints its marker and nothing else, and exits 3 for requires",
              proc.returncode == 3 and len(rows) == 1
              and marker == [("requires:mcp_servers", missing)],
              f"exit {proc.returncode}, {len(rows)} rows, marker {marker}: "
              f"{proc.stderr.strip()[-200:]}")
        check("bin/mcp-scan alone hands --extension PATH to both of its osqueryi calls",
              len(asked) == 2 and all(f"--extension {missing}" in argv for argv in asked),
              str(asked))
        proc = subprocess.run([str(ROOT / "bin" / "mcp-scan"), "--deep"],
                              capture_output=True, text=True, env=env)
        check("bin/mcp-scan refuses an argument it does not know, with nothing on stdout",
              proc.returncode == 1 and not proc.stdout and "unknown argument" in proc.stderr
              and not calls(), f"exit {proc.returncode}: {proc.stderr.strip()[-200:]}")

        # bin/discover where the file is not installed, which is a default deployment that
        # was handed --mcp. Not `[]`, and not the base rows with no marker.
        absent = os.path.join(tmp, "bin", "mcp-scan")
        proc = subprocess.run([str(discover), "--mcp"], capture_output=True, text=True,
                              env={**env, "DISCOVER_MCP_SCAN": absent})
        rows, marker = mcp_markers(proc.stdout if proc.returncode == 0 else "")
        check("--mcp without bin/mcp-scan: the base rows and requires:mcp-scan at its path",
              proc.returncode == 0 and marker == [("requires:mcp-scan", absent)]
              and any(r.get("kind") != "scan" for r in rows),
              f"exit {proc.returncode}, marker {marker}: {proc.stderr.strip()[-200:]}")
        check("--mcp without bin/mcp-scan: stderr names the path it looked at",
              absent in proc.stderr, proc.stderr.strip()[-300:])
        check("--mcp without bin/mcp-scan: no osqueryi is started for the branch",
              not any("--extensions_require" in argv for _, argv in calls()))
        proc = subprocess.run([str(discover)], capture_output=True, text=True,
                              env={**env, "DISCOVER_MCP_SCAN": absent})
        rows, marker = mcp_markers(proc.stdout if proc.returncode == 0 else "")
        check("without --mcp the missing file is not a gap: no mcp marker at all",
              proc.returncode == 0 and marker == [] and len(rows) > 0,
              f"exit {proc.returncode}, marker {marker}")
        calls()

        # A FILE THAT LOADS NOTHING IS A FAILED BRANCH. Sourced, it defined no mcp_scan, the
        # call printed nothing, and the live scan joined `[]`: the base rows with no MCP gap.
        for label, body in (("an empty bin/mcp-scan", ""), ("one that fails", "return 1\n")):
            broken = os.path.join(tmp, "broken-mcp-scan")
            with open(broken, "w") as fh:
                fh.write(body)
            proc = subprocess.run([str(discover), "--mcp"], capture_output=True, text=True,
                                  env={**env, "DISCOVER_MCP_SCAN": broken})
            rows, marker = mcp_markers(proc.stdout if proc.returncode == 0 else "")
            check(f"--mcp with {label}: the base rows and error at its path",
                  proc.returncode == 0 and marker == [("error", broken)]
                  and any(r.get("kind") != "scan" for r in rows),
                  f"exit {proc.returncode}, marker {marker}: {proc.stderr.strip()[-200:]}")
            check(f"--mcp with {label}: stderr names the file",
                  f"{broken} did not load" in proc.stderr, proc.stderr.strip()[-300:])
        calls()

        # A FLAG IS NOT A PATH. `--extension --names` took `--names` as the extension, so the
        # scan ran without names mode and looked for a file called `--names`.
        for argv, said in (([str(discover), "--extension", "--names"],
                            "--extension needs a path, not --names"),
                           ([str(discover), "--write", "--status", "s.txt"],
                            "--write needs a path, not --status"),
                           ([str(discover), "--socket", "--deep"],
                            "--socket needs a value, not --deep"),
                           ([str(ROOT / "bin" / "mcp-scan"), "--extension", "--help"],
                            "--extension needs a path, not --help"),
                           ([str(ROOT / "bin" / "container-scan"), "--socket", "--cache"],
                            "--socket needs a value, not --cache")):
            proc = subprocess.run(argv, capture_output=True, text=True, env=env, cwd=tmp)
            check(f"{os.path.basename(argv[0])} {' '.join(argv[1:])}: refused, nothing run",
                  proc.returncode == 1 and not proc.stdout and said in proc.stderr
                  and not calls(), f"exit {proc.returncode}: {proc.stderr.strip()[-200:]}")
        spaced = os.path.join(tmp, "with space", "macadmins_extension.ext")
        proc = subprocess.run([str(ROOT / "bin" / "mcp-scan"), "--extension", spaced],
                              capture_output=True, text=True, env=env)
        rows, marker = mcp_markers(proc.stdout)
        check("...while a path with a space in it still reaches osqueryi whole",
              proc.returncode == 3 and marker == [("requires:mcp_servers", spaced)],
              f"exit {proc.returncode}, marker {marker}: {proc.stderr.strip()[-200:]}")
        calls()

        # ONE TMPDIR FOR EVERY osqueryi OF ONE SCAN, the MCP branch's two included: one level
        # under the TMPDIR the scan was given. Each level adds to osqueryi's extension socket
        # path, which macOS caps at 103 characters.
        base = os.path.realpath(os.path.join(tmp, "t"))
        os.mkdir(base)
        proc = subprocess.run([str(discover), "--extension", missing], capture_output=True,
                              text=True, env={**env, "TMPDIR": base})
        rows, marker = mcp_markers(proc.stdout if proc.returncode == 0 else "")
        made = calls()
        dirs = {os.path.normpath(d) for d, _ in made}
        of_mcp = [d for d, argv in made if "--extensions_require" in argv]
        check("bin/discover --extension reaches bin/mcp-scan: requires:mcp_servers at the path",
              proc.returncode == 0 and marker == [("requires:mcp_servers", missing)]
              and any(r.get("kind") != "scan" for r in rows),
              f"exit {proc.returncode}, marker {marker}: {proc.stderr.strip()[-200:]}")
        check("every osqueryi of one scan runs in one TMPDIR, the MCP branch's included",
              len(of_mcp) == 2 and len(made) > 2 and len(dirs) == 1,
              f"{len(made)} calls, {len(of_mcp)} of them the MCP branch's, in {sorted(dirs)}")
        check("...one level under the TMPDIR the scan was given, and no deeper",
              len(dirs) == 1 and os.path.dirname(next(iter(dirs))) == base,
              f"given {base}, ran in {sorted(dirs)}")

        # THE BUNDLES, RUN AS THEY SHIP. lint reads what each carries; this runs them.
        plat = "darwin" if sys.platform == "darwin" else "linux"
        got = {}
        for name, flags in (("default", []), ("mcp", ["--mcp"])):
            out = os.path.join(tmp, f"{name}.sh")
            built = subprocess.run([sys.executable, str(ROOT / "tools" / "bundle.py"),
                                    "--platform", plat, "--out", out, *flags],
                                   capture_output=True, text=True)
            proc = subprocess.run(["bash", out, "--extension", missing], capture_output=True,
                                  text=True, env=env, cwd=tmp)
            rows, marker = mcp_markers(proc.stdout if proc.returncode == 0 else "")
            got[name] = (built.returncode, proc.returncode, [m[0] for m in marker],
                         any(r.get("kind") != "scan" for r in rows),
                         sum("--extensions_require" in argv for _, argv in calls()))
        check("the default bundle, handed --extension: the base rows and requires:mcp-scan, "
              "and no osqueryi started for the branch",
              got["default"] == (0, 0, ["requires:mcp-scan"], True, 0), str(got["default"]))
        check("the bundle built with --mcp runs the branch: requires:mcp_servers, from two "
              "osqueryi calls", got["mcp"] == (0, 0, ["requires:mcp_servers"], True, 2),
              str(got["mcp"]))

    print(f"\nmcp sql: {'FAIL (' + str(len(failures)) + ')' if failures else 'PASS'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
