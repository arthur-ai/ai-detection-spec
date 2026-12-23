#!/usr/bin/env python3
"""tools/build_site.py: what the spec's site publishes, where, and what it refuses.

Offline: the render is a stub shaped like GitHub's Markdown API. The real render, and the
anchors this tree cites against it, run in .github/workflows/pages.yml on every pull request.

What is held here:
  * the working tree's version loads, so SPEC.md and both schemas agree on where it lives;
  * a schema whose $id is not its own place under SPEC.md's URL is refused, as is a mix of
    URL and `urn:` ids; a version whose ids are all `urn:` is skipped, never published at a
    guessed path;
  * per spec minor, the highest patch and then the newest tag, compared as numbers; a skipped
    tag falls back to the next, and a refused one stops the build;
  * headings are counted outside fences as CommonMark closes them, against a fixture counted
    by hand, since the stub renders with the same helper;
  * a page with a heading and no anchor is refused, which is what the API's `gfm` mode
    returns, and so is a page missing an anchor the tree cites;
  * a build writes each file where its $id says; a build with nothing to publish fails, and
    so does one into a directory that is not empty, whose leftovers would be deployed;
  * the catalog channel, on a history built here with git: a format's catalog comes from the
    newest commit on main that states the format and whose own exporter proves it in full,
    so a head awaiting its recorded run publishes the catalog before it and a format main
    has moved on from keeps its last one; an exporter that fails any other way stops the
    build; a catalog naming another format, commit or sequence, or failing the published
    schema, is refused; and the index names each catalog's sha256.

The history's exporter is a stand-in that speaks the real one's arguments and exit codes.
test/test_export.py holds the real one to the same PENDING exit.
"""
import copy
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_site  # noqa: E402

failures = []
# Built, not written out: build_site reads every link into SPEC.md with an anchor, in any
# tracked file, as a citation SPEC.md has to carry. This comment once wrote one out, and the
# pull request's build refused it.
SPEC_LINK = "SPEC.md" + "#"


def check(label, condition, detail=""):
    print(f"  {'ok  ' if condition else 'FAIL'}  {label}{'' if condition else '  ' + str(detail)}")
    if not condition:
        failures.append(label)


def outcome(fn, *args):
    """'ok', 'skip: <why>' or 'refuse: <why>'."""
    try:
        fn(*args)
        return "ok"
    except build_site.Skip as exc:
        return f"skip: {exc}"
    except build_site.Refuse as exc:
        return f"refuse: {exc}"


def with_ids(files, **ids):
    """A copy of `files` whose named schemas carry the given $id."""
    out = dict(files)
    for name, value in ids.items():
        path = f"schema/{name}.schema.json"
        doc = json.loads(out[path])
        doc["$id"] = value
        out[path] = json.dumps(doc).encode()
    return out


def stub_render(markdown, anchors=True):
    """GitHub's `markdown` mode, reduced to the shape build_site reads: one prefixed anchor
    per heading. anchors=False is `gfm` mode, which renders the heading alone."""
    out = []
    for i in range(build_site.count_headings(markdown)):
        a = f'<a id="user-content-s{i}" class="anchor" href="#s{i}"></a>' if anchors else ""
        out.append(f'<div class="markdown-heading"><h2>s{i}</h2>{a}</div>')
    return "\n".join(out)


# The stand-in exporter each commit of the history carries. `state` is the commit's fact:
# proved, pending (a current identifier with no recorded run) or broken.
EXPORTER = """
import argparse, json, pathlib, re, sys
root = pathlib.Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--strict", action="store_true")
for name in ("--commit", "--sequence", "--out"):
    ap.add_argument(name)
args = ap.parse_args()
state = (root / "state").read_text().strip()
if state == "broken":
    sys.exit("export: no such registry")
if state == "pending" and args.strict:
    print("export: --strict, and these have no proof:\\n  a: npm 'one'\\n  b: npm 'two'",
          file=sys.stderr)
    sys.exit(3)
m = re.search(r"^Version (\\d+)\\.(\\d+)", (root / "SPEC.md").read_text(), re.M)
pathlib.Path(args.out).write_text(json.dumps(
    {"format": f"ai-detection-spec/{m[1]}.{m[2]}", "state": state,
     "source": {"commit": args.commit, "sequence": args.sequence}}))
"""


def isolate_git():
    """Drop the variables that tell git which repository it is in.

    Run from a git hook, this process inherits GIT_DIR and its kin, and they outrank
    `git -C`: every `git init` and commit a History makes would land in the repository the
    hook belongs to, and build_site would read that one in place of the fixture. Dropped
    from this process, so its subprocesses and build_site's own git calls inherit none.
    """
    names = subprocess.run(["git", "rev-parse", "--local-env-vars"], capture_output=True,
                           text=True, check=True).stdout.split()
    for name in names:
        os.environ.pop(name, None)


def isolation_checks():
    """A History made while GIT_DIR names another repository leaves that one untouched."""
    with tempfile.TemporaryDirectory() as tmp:
        decoy = pathlib.Path(tmp) / "decoy"
        subprocess.run(["git", "init", "--quiet", str(decoy)], check=True, capture_output=True)
        os.environ["GIT_DIR"] = str(decoy / ".git")
        try:
            isolate_git()
            h = History(pathlib.Path(tmp) / "repo")
            made = h.commit("0.6.1", "proved")
        finally:
            os.environ.pop("GIT_DIR", None)
        landed = subprocess.run(["git", "--git-dir", str(decoy / ".git"), "rev-list", "--all"],
                                capture_output=True, text=True).stdout.split()
        check("a commit made under an inherited GIT_DIR lands in the fixture, not there",
              landed == [] and h.git("rev-list", "--all").split() == [made], landed)


class History:
    """A repository whose main is built one commit at a time, for build_site to read."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.root.mkdir(parents=True)
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *args):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        return subprocess.run(["git", "-C", str(self.root), "-c", "commit.gpgsign=false", *args],
                              capture_output=True, text=True, check=True, env=env).stdout.strip()

    def commit(self, spec, state, key=True, tag=None):
        """One commit on main stating spec version `spec`, whose exporter is in `state`."""
        files = {"SPEC.md": f"# spec\n\nVersion {spec}. Draft.\n", "state": state + "\n",
                 build_site.EXPORTER: EXPORTER}
        if key:
            files[build_site.CHANNEL_KEY] = "a key\n"
        for name, text in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", f"{spec} {state}")
        if tag:
            self.git("tag", tag)
        return self.git("rev-parse", "HEAD")


def channel_checks(tree):
    """The catalog channel, over a History. `tree` is the working tree's Version, for a
    schema to hand the checks that need one."""
    real_root = build_site.ROOT
    with tempfile.TemporaryDirectory() as tmp:
        h = History(pathlib.Path(tmp) / "repo")
        build_site.ROOT = h.root
        try:
            before = h.commit("0.6.1", "proved", key=False, tag="v1.0.0")
            tagged = h.commit("0.6.1", "proved", tag="v1.1.0")
            waiting = h.commit("0.6.2", "pending")
            moved = h.commit("0.7.0", "proved")
            head = h.commit("0.7.0", "pending")

            def commits(minor, tag):
                return list(build_site.channel_commits(minor, tag, "main"))
            check("a format's candidates are main's commits stating it, newest first, to its tag",
                  commits("0.6", "v1.1.0") == [waiting, tagged], commits("0.6", "v1.1.0"))
            check("the walk ends at the first commit without the channel's key, so a tag that "
                  "predates the channel is no candidate",
                  commits("0.6", "v1.0.0") == [waiting, tagged] and before not in
                  commits("0.6", "v1.0.0"), commits("0.6", "v1.0.0"))
            check("a later format's commits are its own candidates",
                  commits("0.7", "v1.1.0") == [head, moved], commits("0.7", "v1.1.0"))
            check("a commit's sequence counts its history", build_site.sequence(tagged) == "2"
                  and build_site.sequence(head) == "5", build_site.sequence(head))

            # Two formats walk the same commits of main. Cleared first, or the walks above
            # would have answered everything and no question would be left to count.
            asked, real_carries = [], build_site.carries
            build_site.commit_facts.cache_clear()
            build_site.carries = lambda rev, path: asked.append(rev) or real_carries(rev, path)
            try:
                commits("0.6", "v1.0.0"), commits("0.7", "v1.0.0")
            finally:
                build_site.carries = real_carries
            check("git is asked about each commit of main once for the build, however many "
                  "formats walk past it", sorted(asked) == sorted({head, moved, waiting, tagged,
                                                                  before}), asked)

            check("a commit awaiting a recorded run is skipped, and says how many identifiers",
                  outcome(build_site.export_at, waiting)
                  == "skip: 2 identifiers await a recorded run",
                  outcome(build_site.export_at, waiting))
            doc = json.loads(build_site.export_at(tagged))
            check("a proved commit's own exporter writes its catalog, with its commit and "
                  "sequence", doc == {"format": "ai-detection-spec/0.6", "state": "proved",
                                      "source": {"commit": tagged, "sequence": "2"}}, doc)
            check("no worktree is left behind", h.git("worktree", "list").count("\n") == 0,
                  h.git("worktree", "list"))

            got = build_site.newest_catalog(commits("0.6", "v1.1.0"))
            check("a format main has moved on from keeps its last proved catalog",
                  got[0] == tagged and len(got[2]) == 1 and got[2][0].startswith(waiting[:12]),
                  (got[0], got[2]))
            got = build_site.newest_catalog(commits("0.7", "v1.1.0"))
            check("a head awaiting its recorded run publishes the catalog before it",
                  got[0] == moved and json.loads(got[1])["source"]["sequence"] == "4",
                  (got[0], got[2]))
            check("a format with no proved commit has no catalog, and says why",
                  outcome(build_site.newest_catalog, [waiting]).startswith(f"skip: {waiting[:12]}"),
                  outcome(build_site.newest_catalog, [waiting]))
            check("a format with no candidate has no catalog, and says why",
                  outcome(build_site.newest_catalog, []).startswith("skip: no commit on main"))

            broken = h.commit("0.7.0", "broken")
            check("an exporter that fails any other way stops the build, never falls back",
                  outcome(build_site.newest_catalog, commits("0.7", "v1.1.0"))
                  .startswith(f"refuse: {broken[:12]}: tools/export.py exited 1: export: no such"),
                  outcome(build_site.newest_catalog, commits("0.7", "v1.1.0")))
            h.git("reset", "--quiet", "--hard", head)

            # A commit inside a merged branch was never main's head, so no gate ran on it.
            h.git("switch", "--quiet", "--create", "side")
            inside = h.commit("0.7.0", "proved")
            h.git("switch", "--quiet", "main")
            h.git("merge", "--quiet", "--no-ff", "-m", "merge", "side")
            merge = h.git("rev-parse", "HEAD")
            check("a commit inside a merged branch is never a candidate, only the merge is",
                  commits("0.7", "v1.1.0") == [merge, head, moved] and inside != merge,
                  commits("0.7", "v1.1.0"))
            h.git("reset", "--quiet", "--hard", head)

            # What the build does with those: one Version per tag, as released() gives it.
            def version(minor, rev):
                v = copy.copy(tree)
                v.minor, v.full, v.rev = minor, minor + ".0", rev
                v.url = tree.url[:-len(f"{tree.minor}/")] + f"{minor}/"
                return v
            said = []
            valid = lambda doc, schema: []  # noqa: E731 -- the stand-in catalog fits no schema
            channel = build_site.released_channel(
                [version("0.6", "v1.1.0"), version("0.5", "v1.0.0")], "main",
                validate=valid, say=said.append)
            check("a deploy's channel is each version's newest proved catalog, main's format "
                  "and main's sequence",
                  (channel.current, channel.sequence, {m: c for m, (c, _) in channel.catalogs.items()})
                  == ("0.7", "5", {"0.6": tagged}), (channel.current, channel.sequence))
            check("it says which version has no catalog, and which commit another waits on",
                  sorted(line.split(": ", 2)[:2] + [line.split(": ", 2)[2][:12]] for line in said)
                  == [["skip", "0.5 catalog", "no commit on"],
                      ["wait", "0.6 catalog", waiting[:12]]], said)

            bare = version("0.6", "v1.1.0")
            bare.files = {p: b for p, b in tree.files.items() if p != build_site.SCHEMA}
            why = []
            check("a version that publishes no catalog schema gets no catalog, and says why",
                  build_site.released_channel([bare], "main", validate=valid,
                                              say=why.append).catalogs == {}
                  and len(why) == 1 and "publishes no schema/catalog.schema.json" in why[0], why)

            data = channel.catalogs["0.6"][1]
            schema = tree.files[build_site.SCHEMA]

            def refused(minor, commit, blob, validate=valid):
                return outcome(build_site.channel_catalog, minor, commit, blob, schema, validate)
            check("a catalog in its own format, naming its commit and sequence, is published",
                  refused("0.6", tagged, data) == "ok", refused("0.6", tagged, data))
            check("a catalog in another format is refused",
                  "is not format 'ai-detection-spec/0.7'" in refused("0.7", tagged, data),
                  refused("0.7", tagged, data))
            check("a catalog naming another commit is refused",
                  "names commit and sequence" in refused("0.6", waiting, data),
                  refused("0.6", waiting, data))
            other = json.loads(data)
            other["source"]["sequence"] = "3"
            check("a catalog naming another sequence is refused",
                  "names commit and sequence" in refused("0.6", tagged, json.dumps(other).encode()))
            check("a catalog that is not JSON is refused",
                  "is not JSON" in refused("0.6", tagged, b"[\n\n"))
            check("a catalog the published schema rejects is refused",
                  "does not validate" in refused("0.6", tagged, data,
                                                 lambda doc, schema: ["agents: missing"]))

            shallow = pathlib.Path(tmp) / "shallow"
            subprocess.run(["git", "clone", "--quiet", "--depth", "1", h.root.as_uri(),
                            str(shallow)], check=True, capture_output=True)
            build_site.ROOT = shallow
            check("a shallow clone cannot count a sequence, and says so",
                  outcome(build_site.sequence, "HEAD").startswith("refuse: this clone is shallow"),
                  outcome(build_site.sequence, "HEAD"))
        finally:
            build_site.ROOT = real_root

    index = json.loads(build_site.channel_index(channel))
    check("the index names its layout, main's format and sequence, and each catalog's sha256",
          index == {"version": 1, "current": "0.7", "sequence": "5",
                    "formats": {"0.6": {"sha256": hashlib.sha256(data).hexdigest()}}}, index)
    return channel


def main():
    isolate_git()
    print("git's own variables")
    isolation_checks()

    print()
    files = build_site.read_files(None)
    tree = build_site.version_from(None, files)
    url = tree.url

    print("the working tree")
    check("its version loads", tree.minor and url.endswith(f"/{tree.minor}/"), url)
    check("it publishes SPEC.md, both schemas and the vectors",
          {"SPEC.md", "schema/catalog.schema.json", "schema/evidence.schema.json",
           "conformance/vectors.json"} <= set(files), sorted(files))
    check("SPEC.md names the repository its source is in",
          tree.source and tree.source.startswith("https://github.com/"), tree.source)

    print("\nwhere a schema says it lives")
    moved = with_ids(files, catalog=url + "catalog.schema.json")
    check("a $id outside its own place is refused",
          outcome(build_site.version_from, None, moved).startswith("refuse:"),
          outcome(build_site.version_from, None, moved))
    urn = with_ids(files, catalog="urn:x:catalog", evidence="urn:x:evidence")
    check("all-urn ids are skipped as predating the site",
          outcome(build_site.version_from, "v0.1.0", urn).startswith("skip:"),
          outcome(build_site.version_from, "v0.1.0", urn))
    mixed = with_ids(files, evidence="urn:x:evidence")
    check("a mix of URL and urn ids is refused, not skipped",
          outcome(build_site.version_from, None, mixed).startswith("refuse:"),
          outcome(build_site.version_from, None, mixed))
    spec = files["SPEC.md"].decode()
    unsaid = dict(files, **{"SPEC.md": spec.replace("Published at ", "Kept at ", 1).encode()})
    check("SPEC.md that does not say where it is published is refused",
          outcome(build_site.version_from, None, unsaid).startswith("refuse:"),
          outcome(build_site.version_from, None, unsaid))
    flat = dict(files, **{"SPEC.md": spec.replace(url, url.rsplit("/", 2)[0] + "/", 1).encode()})
    check("SPEC.md published outside a major.minor directory is refused",
          outcome(build_site.version_from, None, flat).startswith("refuse:"),
          outcome(build_site.version_from, None, flat))

    print("\nwhich tag a version is built from")
    picked = build_site.candidates([("v0.20.1", "0.6.1"), ("v0.10.0", "0.2.0"),
                                    ("v0.20.2", "0.6.1"), ("v0.9.0", "0.2.0")])
    check("per minor, newer tags first, as numbers: v0.10.0 is newer than v0.9.0",
          picked == {"0.6": ["v0.20.2", "v0.20.1"], "0.2": ["v0.10.0", "v0.9.0"]}, picked)
    picked = build_site.candidates([("v0.21.1", "0.6.1"), ("v0.21.0", "0.6.2")])
    check("a higher spec patch comes before a newer tag carrying an older text",
          picked == {"0.6": ["v0.21.0", "v0.21.1"]}, picked)

    def load(tag):
        if tag == "refused":
            raise build_site.Refuse("does not fit")
        if tag.startswith("old-ids"):
            raise build_site.Skip("predates the site")
        return tag
    check("a skipped tag falls back to the next one for that minor",
          build_site.first_publishable(["old-ids", "good"], load) == "good")
    check("a minor whose every tag is skipped is skipped",
          outcome(build_site.first_publishable, ["old-ids-1", "old-ids-2"], load)
          .startswith("skip:"))
    check("a refused tag stops the build rather than falling back",
          outcome(build_site.first_publishable, ["refused", "good"], load)
          .startswith("refuse:"))

    print("\nthe rendered page")
    md = "# a\n\n```\n# not a heading\n```\n\n## b\n"
    check("a heading inside fenced code is not counted", build_site.count_headings(md) == 2,
          build_site.count_headings(md))
    # Counted by hand, not by the helper the stub renders with: two headings, `# real` and
    # `### after`. A fence closes only on a run of its own character at least as long, with
    # nothing after it, so the shorter, other-character and info-string lines are content.
    md = ("````markdown\n```\n# inside, after a shorter fence\n```\n````\n# real\n"
          "~~~\n## inside, after another character\n```\n~~~~\n"
          "```\n```python\n# inside, after a fence with an info string\n```\n### after\n")
    check("a fence closes only on its own character, at least as long, alone",
          build_site.count_headings(md) == 2, build_site.count_headings(md))
    check("a page with a heading and no anchor is refused (gfm mode)",
          outcome(build_site.page_body, tree, stub_render(spec, anchors=False), set())
          .startswith("refuse:"))
    check("a page missing an anchor the tree cites is refused",
          outcome(build_site.page_body, tree, stub_render(spec), {"no-such-section"})
          .startswith("refuse:"))
    body = build_site.page_body(tree, stub_render(spec), {"s0"})
    check("a cited anchor that is present passes, and ids lose GitHub's prefix",
          'id="s0"' in body and "user-content-" not in body)
    check("a citation is read as its anchor",
          build_site.CITED_ANCHOR.findall(f"see {SPEC_LINK}52-scan-markers.") == ["52-scan-markers"])

    print("\na build")
    check("nothing to publish is a failure",
          outcome(build_site.build, pathlib.Path("/nonexistent"), []).startswith("refuse:"))
    other = copy.copy(tree)
    other.url = "https://elsewhere.example/0.5/"
    other.minor, other.full = "0.5", "0.5.0"
    check("versions naming two sites are refused",
          outcome(build_site.build, pathlib.Path("/nonexistent"), [tree, other],
                  stub_render, lambda rev: set()).startswith("refuse:"))
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp)
        build_site.build(out, [tree], render=stub_render, cited=lambda rev: set())
        site = url[:-len(f"{tree.minor}/")]
        for path in sorted(p for p in files if p.startswith("schema/")):
            sid = json.loads(files[path])["$id"]
            dest = out / sid[len(site):]
            check(f"{path} is served at its $id", dest.is_file()
                  and dest.read_bytes() == files[path], dest)
        check("the version has a page", (out / tree.minor / "index.html").is_file())
        index = (out / "index.html").read_text()
        check("the index links the version", f'href="{tree.minor}/"' in index)
        check("a build into a directory an earlier build filled is refused",
              outcome(build_site.build, out, [tree], stub_render, lambda rev: set())
              .startswith("refuse:"))
        check("a build with no channel writes no index for one",
              not (out / build_site.INDEX).exists())

    print("\nthe catalog channel")
    channel = channel_checks(tree)
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp)
        served = copy.copy(tree)
        served.minor, served.url = "0.6", url[:-len(f"{tree.minor}/")] + "0.6/"
        build_site.build(out, [served], render=stub_render, cited=lambda rev: set(),
                         channel=channel)
        catalog = out / "0.6" / build_site.CATALOG
        index = json.loads((out / build_site.INDEX).read_text())
        check("a build serves the catalog beside its version's schema, as the index's sha256",
              catalog.is_file() and (out / "0.6" / build_site.SCHEMA).is_file()
              and hashlib.sha256(catalog.read_bytes()).hexdigest()
              == index["formats"]["0.6"]["sha256"], index)
        check("the version's page links its catalog, and the front page the index",
              f'href="{build_site.CATALOG}"' in (out / "0.6" / "index.html").read_text()
              and f'href="{build_site.INDEX}"' in (out / "index.html").read_text())

    print(f"\nsite: {'PASS' if not failures else f'FAIL ({len(failures)})'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
