#!/usr/bin/env python3
"""Tests for tools/upstream_watch.py, on canned registry answers and never the network.

The word each answer earns, and above all the two that must not read as `ok`: a token
Homebrew's API does not list, and a lookup that failed.
"""
import http.client
import io
import pathlib
import sys
import urllib.error

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import upstream_watch as watch  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)
        if detail:
            print(f"        {detail}")


def registry(answers):
    """A `get` that answers from `answers`, keyed by the end of the URL. A missing key is a
    404, and an exception as a value is raised."""
    def get(url):
        for tail, doc in answers.items():
            if url.endswith(tail):
                if isinstance(doc, Exception):
                    raise doc
                return 200, doc
        return 404, None
    return get


def words(findings):
    return [(f["state"], f["what"], f["date"]) for f in findings]


print("homebrew")
check("a formula with no warning is ok",
      words(watch.homebrew("aider", registry({"formula/aider.json": {"deprecated": False}})))
      == [("ok", "formula", "")])
DEP = {"deprecated": True, "deprecation_date": "2026-06-18", "deprecation_reason": "unsupported",
       "disabled": False, "disable_date": "2026-12-18", "deprecation_replacement_cask": "antigravity-cli"}
got = watch.homebrew("gemini-cli", registry({"formula/gemini-cli.json": DEP}))
check("a deprecated formula is deprecated, dated by the deprecation",
      words(got) == [("deprecated", "formula", "2026-06-18")], str(got))
check("and its detail carries the date Homebrew will disable it, and the replacement",
      "disables it on 2026-12-18" in got[0]["detail"] and "antigravity-cli" in got[0]["detail"],
      got[0]["detail"])
DIS = dict(DEP, disabled=True, disable_reason="unsupported")
check("a disabled formula is disabled, dated by the disable",
      words(watch.homebrew("gemini-cli", registry({"formula/gemini-cli.json": DIS})))
      == [("disabled", "formula", "2026-12-18")])
check("a cask is asked too, and named as one",
      words(watch.homebrew("kiro-cli", registry({"cask/kiro-cli.json": DIS})))
      == [("disabled", "cask", "2026-12-18")])
check("a token that is both gets a word for each",
      words(watch.homebrew("x", registry({"formula/x.json": {}, "cask/x.json": DEP})))
      == [("ok", "formula", ""), ("deprecated", "cask", "2026-06-18")])
got = watch.homebrew("kilo", registry({}))
check("a token Homebrew's API does not list is unwatched, never ok",
      [f["state"] for f in got] == ["unwatched"], str(got))

print("npm")
check("a package with no warning is ok",
      words(watch.npm("@scope/pkg", registry({"/@scope%2Fpkg/latest": {"version": "1"}})))
      == [("ok", "", "")])
got = watch.npm("old", registry({"/old/latest": {"deprecated": "use  new\ninstead " + "x" * 400}}))
check("a deprecated package is deprecated, with the registry's text on one bounded line",
      got[0]["state"] == "deprecated" and got[0]["detail"].startswith("use new instead ")
      and len(got[0]["detail"]) == 300, got[0]["detail"][:40])
check("a package the registry does not list is gone",
      [f["state"] for f in watch.npm("vanished", registry({}))] == ["gone"])

print("a lookup that fails")
BROKEN = registry({"formula/a.json": LookupError("http 503"), "/b/latest": ["not", "an", "object"]})
got = watch.look([("homebrew", "a"), ("npm", "b"), ("npm", 7)], BROKEN)
check("is an error for that value, whatever failed",
      [(f["route"], f["value"], f["state"]) for f in got]
      == [("homebrew", "a", "error"), ("npm", "b", "error"), ("npm", 7, "error")], str(got))
check("and an error opens no issue", watch.plan(got, ()) == [])


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def urlopen_raising(exc):
    def urlopen(req, timeout=None):
        raise exc
    return urlopen


_kept = watch.urllib.request.urlopen
URL = "https://example.test/x"
try:
    watch.urllib.request.urlopen = urlopen_raising(
        urllib.error.HTTPError(URL, 404, "nf", {}, None))
    check("fetch reads a 404 as an answer", watch.fetch(URL, pause=0) == (404, None))
    for exc, why in ((urllib.error.HTTPError(URL, 503, "x", {}, None), "http 503"),
                     (urllib.error.URLError("down"), "URLError"), (TimeoutError(), "TimeoutError")):
        watch.urllib.request.urlopen = urlopen_raising(exc)
        try:
            watch.fetch(URL, pause=0)
            check(f"fetch raises on {why}", False, "returned")
        except LookupError as said:
            check(f"fetch raises on {why}, and says so", str(said) == why, str(said))
    watch.urllib.request.urlopen = lambda req, timeout=None: Answer(b"<html>not json")
    try:
        watch.fetch(URL, pause=0)
        check("fetch raises on an answer that is not JSON", False, "returned")
    except LookupError:
        check("fetch raises on an answer that is not JSON", True)

    class CutShort(Answer):
        def read(self, *a):
            raise http.client.IncompleteRead(b"{")

    watch.urllib.request.urlopen = lambda req, timeout=None: CutShort(b"")
    try:
        watch.fetch(URL, pause=0)
        check("fetch raises on a response cut short", False, "returned")
    except LookupError as said:
        check("fetch raises on a response cut short, as a failed lookup",
              str(said) == "IncompleteRead", str(said))
    watch.urllib.request.urlopen = lambda req, timeout=None: Answer(b'{"deprecated": false}')
    check("fetch returns the document on a 200", watch.fetch(URL) == (200, {"deprecated": False}))
finally:
    watch.urllib.request.urlopen = _kept

print("which values are asked")
CAT = [{"id": "a", "homebrew": ["a", "old-a"], "npm": ["@x/a"], "pypi": ["a"],
        "superseded": [{"route": "homebrew", "value": "old-a"}]},
       {"id": "b", "npm": ["@x/a", "b"]}]
asked, superseded = watch.values(CAT, lambda doc: doc)
check("every watched value once, no other route, and no superseded value",
      asked == [("homebrew", "a"), ("npm", "@x/a"), ("npm", "b")] and superseded == 1, str(asked))
_routes = (yaml.safe_load((ROOT / "catalog" / "routes.yaml").read_text()) or {}).get("routes") or {}
check("every watched route is one catalog/routes.yaml declares",
      set(watch.WATCHED) <= set(_routes), str(sorted(set(watch.WATCHED) - set(_routes))))

print("which findings open an issue")
F = [watch.finding("homebrew", "gemini-cli", "disabled", "formula", "2026-12-18", "reason: unsupported"),
     watch.finding("npm", "old", "deprecated", detail="use new"),
     watch.finding("npm", "vanished", "gone"),
     watch.finding("homebrew", "kilo", "unwatched"), watch.finding("homebrew", "aider", "ok", "formula")]
TITLES = ["upstream: homebrew gemini-cli (formula) disabled 2026-12-18",
          "upstream: npm old deprecated", "upstream: npm vanished gone"]
check("deprecated, disabled and gone do, titled by route, value and state; ok and unwatched do not",
      [t for t, _ in watch.plan(F, ())] == TITLES, str([t for t, _ in watch.plan(F, ())]))
check("a title an issue already carries, open or closed, is not opened again",
      [t for t, _ in watch.plan(F, TITLES[:2])] == TITLES[2:])
check("the same finding twice in one run opens once", len(watch.plan(F[:1] * 2, ())) == 1)
check("a new state is a new title",
      [t for t, _ in watch.plan(F[:1], ["upstream: homebrew gemini-cli (formula) deprecated 2026-06-18"])]
      == TITLES[:1])
check("the body quotes the registry and says what to do next",
      "> reason: unsupported" in watch.plan(F, ())[0][1] and "--force" in watch.plan(F, ())[0][1])
check("the summary line counts every word, so unwatched is never out of sight",
      "1 unwatched" in watch.render(F, 0) and "1 ok" in watch.render(F, 0), watch.render(F, 0))

print()
if failures:
    print(f"upstream_watch: FAIL ({len(failures)})")
    sys.exit(1)
print("upstream_watch: PASS")
