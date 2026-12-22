#!/usr/bin/env python3
"""Ask each package registry whether it still stands behind a value the catalog lists.

    python3 tools/upstream_watch.py [--dry-run]

HOMEBREW PUBLISHED THE DATE SIX MONTHS AHEAD AND NOTHING HERE READ IT. `gemini-cli` was
deprecated on 2026-06-18 with its disable date, 2026-12-18, in the same record. The first
anyone read of it here was a scenario failing on an unrelated pull request, three days
after the formula was disabled.

Every `homebrew` and `npm` value that is not superseded gets ONE WORD:

  ok          the registry lists it, with no warning
  deprecated  it still installs, and the registry says not for long, or not under this name
  disabled    Homebrew refuses a plain install; docs/identifier-lifecycle.md has the row
  gone        npm does not list it
  unwatched   Homebrew's API does not list it: a third-party tap, which has no such API, or
              a formula Homebrew removed. The two cannot be told apart from here, so this
              is never `ok`. The weekly scenario run is what proves these.
  error       the lookup failed. The run fails, and the value is reported as nothing else.

A finding opens one issue, titled by route, value and state, and a title is never opened
twice, whether its issue is open or closed. CLOSING THE ISSUE IS THE ACKNOWLEDGEMENT, so the
tree holds no exception list. A new state is a new title.

The other routes are not watched. The scenario run, and the issue tools/ci_report.py opens
when a job of it fails, cover them after the fact.

It runs in upstream-watch.yml and never in lint: it needs the network, and a registry's bad
day must not fail a pull request. test/test_upstream_watch.py feeds it canned answers.
"""
import concurrent.futures
import http.client
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog" / "catalog.yaml"
ROUTES = ROOT / "catalog" / "routes.yaml"
PREFIX = "upstream: "
# The states that open an issue. `ok` needs none, `unwatched` is printed on every run and
# `error` fails the run instead.
REPORTED = ("deprecated", "disabled", "gone")
BREW_API = "https://formulae.brew.sh/api/{kind}/{token}.json"
NPM_API = "https://registry.npmjs.org/{name}/latest"


def classify_module():
    """bin/classify, for the one list of the catalog's lists."""
    loader = importlib.machinery.SourceFileLoader("classify", str(ROOT / "bin" / "classify"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("classify", loader))
    loader.exec_module(mod)
    return mod


def fetch(url, tries=3, pause=3):
    """(200, document) or (404, None). Anything else raises LookupError after `tries`: a
    registry that did not answer has said nothing about the value."""
    why = "no attempt"
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "python-urllib",
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as res:
                return 200, json.load(res)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return 404, None
            why = f"http {exc.code}"
        # HTTPException: a response cut short raises IncompleteRead from the read, and it
        # is none of the others. Uncaught, one bad response ended the whole watch.
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError,
                ValueError) as exc:
            why = type(exc).__name__
        if attempt + 1 < tries:
            time.sleep(pause * (attempt + 1))
    raise LookupError(why)


def finding(route, value, state, what="", date="", detail=""):
    return {"route": route, "value": value, "state": state, "what": what, "date": date,
            "detail": detail}


def homebrew(token, get):
    """One finding per kind Homebrew lists the token as. A token can be a formula, a cask or
    both, and the catalog does not say which, so both are asked."""
    out = []
    for kind in ("formula", "cask"):
        code, doc = get(BREW_API.format(kind=kind, token=urllib.parse.quote(token, safe="@")))
        if code == 404:
            continue
        if not isinstance(doc, dict):
            raise LookupError(f"{kind} answer is not an object")
        why = doc.get("disable_reason") or doc.get("deprecation_reason") or "no reason given"
        swap = (doc.get("disable_replacement_cask") or doc.get("disable_replacement_formula")
                or doc.get("deprecation_replacement_cask")
                or doc.get("deprecation_replacement_formula"))
        detail = f"reason: {why}" + (f"; replacement: {swap}" if swap else "")
        if doc.get("disabled"):
            out.append(finding("homebrew", token, "disabled", kind, doc.get("disable_date") or "", detail))
        elif doc.get("deprecated"):
            ahead = doc.get("disable_date")
            out.append(finding("homebrew", token, "deprecated", kind,
                               doc.get("deprecation_date") or "",
                               detail + (f"; Homebrew disables it on {ahead}" if ahead else "")))
        else:
            out.append(finding("homebrew", token, "ok", kind))
    return out or [finding("homebrew", token, "unwatched",
                           detail="not in Homebrew's API: a third-party tap, or removed")]


def npm(name, get):
    code, doc = get(NPM_API.format(name=urllib.parse.quote(name, safe="@")))
    if code == 404:
        return [finding("npm", name, "gone", detail="the registry does not list it")]
    if not isinstance(doc, dict):
        raise LookupError("answer is not an object")
    said = doc.get("deprecated")
    if said:
        # The registry's own text, which names the successor when there is one. A third
        # party wrote it: one line, bounded, and quoted where it is shown.
        return [finding("npm", name, "deprecated", detail=" ".join(str(said).split())[:300])]
    return [finding("npm", name, "ok")]


# The routes this file asks about. A route name here that catalog/routes.yaml does not
# declare fails the run: renamed there, it would otherwise watch nothing and say so quietly.
WATCHED = {"homebrew": homebrew, "npm": npm}


def values(catalog, lists_entries):
    """(route, value) for every watched value that is not superseded, and the count of
    superseded ones left out. A value that is not a string is returned as it is, and its
    lookup fails, which is the point."""
    asked, superseded = [], 0
    for entry in lists_entries(catalog):
        past = {(s.get("route"), s.get("value")) for s in entry.get("superseded") or []}
        for route in WATCHED:
            for value in entry.get(route) or []:
                if (route, value) in past:
                    superseded += 1
                elif (route, value) not in asked:
                    asked.append((route, value))
    return asked, superseded


def look(asked, get, workers=8):
    """Every finding, in the order asked. A lookup that fails is an `error` finding."""
    def one(pair):
        route, value = pair
        try:
            if not isinstance(value, str):
                raise LookupError("the catalog value is not a string")
            return WATCHED[route](value, get)
        except LookupError as exc:
            return [finding(route, value, "error", detail=str(exc))]
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        return [f for found in pool.map(one, asked) for f in found]


def title(f):
    what = f" ({f['what']})" if f["what"] else ""
    return f"{PREFIX}{f['route']} {f['value']}{what} {f['state']}" + (f" {f['date']}" if f["date"] else "")


NEXT = {
    "deprecated": "It still installs. Check whether the vendor now ships under another name, "
                  "which would be an identifier to add, and note the date a plain install stops.",
    "disabled": "A plain `brew install` refuses it. A formula still installs with `--force`: "
                "give it a scenario of its own. A cask has no such flag.",
    "gone": "Nothing can install it by this name any more.",
}


def body(f):
    return (f"`{f['value']}` is a `{f['route']}` value in `catalog/catalog.yaml`, and its registry "
            f"now reports it **{f['state']}**" + (f" ({f['date']})" if f["date"] else "") + ".\n\n"
            + (f"> {f['detail']}\n\n" if f["detail"] else "")
            + NEXT[f["state"]] + " `docs/identifier-lifecycle.md` has the triage.\n\n"
            "Opened by `tools/upstream_watch.py`. It opens each title once: close this issue "
            "when the catalog has dealt with it, and it will not come back for this state.")


def plan(findings, existing_titles):
    """[(title, body)] to open: one per reported finding whose title no issue carries."""
    out, seen = [], set(existing_titles)
    for f in findings:
        if f["state"] in REPORTED and title(f) not in seen:
            seen.add(title(f))
            out.append((title(f), body(f)))
    return out


def render(findings, superseded):
    lines = [f"{f['state']:<11} {f['route']:<9} {f['value']}"
             + (f" ({f['what']})" if f["what"] else "")
             + (f" {f['date']}" if f["date"] else "")
             + (f" -- {f['detail']}" if f["detail"] and f["state"] != "ok" else "")
             for f in sorted(findings, key=lambda f: (f["state"] == "ok", f["state"], f["route"], f["value"]))
             if f["state"] != "ok"]
    count = {}
    for f in findings:
        count[f["state"]] = count.get(f["state"], 0) + 1
    lines.append("upstream-watch: " + ", ".join(f"{n} {s}" for s, n in sorted(count.items()))
                 + f"; {superseded} superseded value(s) not asked about")
    return "\n".join(lines)


def gh(*args):
    res = subprocess.run(["gh", *args], capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"upstream-watch: FAIL -- gh {args[0]} {args[1]}: {res.stderr.strip()[-300:]}")
    return res.stdout


def main():
    dry = "--dry-run" in sys.argv
    declared = (yaml.safe_load(ROUTES.read_text()) or {}).get("routes") or {}
    missing = sorted(set(WATCHED) - set(declared))
    if missing:
        sys.exit(f"upstream-watch: FAIL -- catalog/routes.yaml declares no route named "
                 f"{', '.join(missing)}, so this would watch nothing on it")
    asked, superseded = values(yaml.safe_load(CATALOG.read_text()), classify_module().entries)
    if not asked:
        sys.exit("upstream-watch: FAIL -- the catalog holds no value on a watched route, "
                 "which is a catalog this file could not read")
    findings = look(asked, fetch)
    text = render(findings, superseded)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            out.write("```\n" + text + "\n```\n")
    if dry:
        for name, _ in plan(findings, ()):
            print(f"would open, unless an issue already carries the title: {name}")
    else:
        # PAGINATED TO THE END, open and closed. A list cut at any limit would open again a
        # title somebody closed, once the repository outgrew the limit.
        have = [json.loads(line)["title"] for line in gh(
            "api", "--paginate", "repos/{owner}/{repo}/issues?state=all&per_page=100", "--jq",
            ".[] | select(.pull_request | not) | select(.title | startswith("
            + json.dumps(PREFIX) + ")) | {title}").splitlines() if line.strip()]
        for name, text in plan(findings, have):
            print(f"opening: {name}")
            gh("issue", "create", "--title", name, "--body", text)
    errors = [f for f in findings if f["state"] == "error"]
    if errors:
        sys.exit(f"upstream-watch: FAIL -- {len(errors)} value(s) could not be looked up, "
                 f"and are reported as nothing else")


if __name__ == "__main__":
    main()
