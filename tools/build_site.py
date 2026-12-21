#!/usr/bin/env python3
"""Build the spec's site: every released spec version, at the URLs its schemas name.

    python3 tools/build_site.py --out site          # each released version, from tags on main
    python3 tools/build_site.py --out site --tree   # the working tree's version only

.github/workflows/pages.yml runs --tree on every pull request, and the tag build after each
release and each scenario run on main, which it deploys to GitHub Pages.

THE SCHEMAS SAY WHERE THEY LIVE. A version's directory mirrors the tree it was tagged from
(SPEC.md, schema/, conformance/), so the paths SPEC.md names hold next to the published text,
and each schema's `$id` must be the URL of its own place in that mirror. The layout is read
off the files rather than kept beside them. A version whose schemas carry no URL `$id`, such
as the `urn:` ids every version before 0.6.1 carries, predates the site: it is skipped, and
the build says so.

ONE DIRECTORY PER major.minor, FROM ITS HIGHEST PATCH. A catalog's `format` names
major.minor, and a patch changes no requirement (SPEC.md section 10), so a patch replaces the
text at the same URL. Among tags on main carrying that patch the newest wins, and a tag that
is skipped falls back to the next, so a later tag cut from an older commit can neither
regress the text nor drop the directory (candidates(), first_publishable()). Every version is
rebuilt from its tag on every deploy, so nothing published sits anywhere it could be edited
by hand.

NOTHING TO PUBLISH IS A FAILURE. A deploy replaces the whole site, so an index listing no
versions would replace the published spec with a page that looks deliberate.

THE CATALOG CHANNEL. Beside each version's schemas sits catalog.json: the newest catalog in
that format that CI has proved in full. A consumer rejects a format it does not read (SPEC.md
section 10), so there is one channel per major.minor, and a matcher built for 0.6 keeps
receiving 0.6 documents after main moves on. "Newest" is derived from git on every build:
main's first-parent line is walked back from its head to the version's tag, and the first
commit of that minor whose own tools/export.py --strict passes is the one published
(channel_commits(), export_at()). So nothing is committed and no state passes between deploys,
and a deploy made while main's head awaits its recorded run republishes the catalog before it,
never an older one and never none. catalog/index.json names each format's sha256, the format
main carries now and main's sequence; pages.yml signs it (tools/sign_channel.py), and
docs/catalog-channel.md is what a consumer does with the three files.

THE ANCHORS ARE GITHUB'S. The section links this repository writes, and most an adopter
writes, point at github.com's rendering, so the page is rendered by GitHub's Markdown API.
Its `markdown` mode returns each heading with github.com's anchor; `gfm` mode returns none
(measured 2026-12-19). Reproducing GitHub's slugs here was the alternative, and would drift
from github.com unnoticed. So the build counts the anchors, and refuses a page where a
heading has none or where an anchor the same tree cites is missing.
"""
from __future__ import annotations  # `str | None` on the 3.9 a Mac ships

import argparse
import dataclasses
import functools
import hashlib
import html
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
# What a version publishes: the spec and everything under the two directories it names.
PUBLISHED_PATHS = ("SPEC.md", "schema", "conformance")
VERSION = re.compile(r"^Version (\d+)\.(\d+)\.(\d+)\b", re.M)
PUBLISHED_AT = re.compile(r"Published at (https://\S+/)\s")
SOURCE = re.compile(r"https://github\.com/[\w-]+/[\w-]+")
TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
# One pattern for git grep -E and for reading what it prints.
CITED = r"SPEC\.md#([a-z0-9-]+)"
CITED_ANCHOR = re.compile(CITED)
ANCHOR = re.compile(r'<a id="user-content-([^"]+)" class="anchor"')
API = "https://api.github.com/markdown"

# --- the catalog channel ---------------------------------------------------------------------
# A TREE THAT CARRIES THE KEY CAN PUBLISH TO THE CHANNEL. The key, the exporter's --sequence
# and its PENDING exit arrived in one commit, so a commit without this file has an exporter
# that speaks neither, and the walk back along main ends there. A file's presence, because the
# alternative was reading an older exporter's stderr to guess why it failed.
CHANNEL_KEY = "catalog/channel-public-key.pem"
EXPORTER = "tools/export.py"
SCHEMA = "schema/catalog.schema.json"
CATALOG = "catalog.json"            # under a version's directory, beside its schema/
INDEX = "catalog/index.json"        # under the site's root
# The index's own layout. A consumer refuses a number it does not read, as it does a `format`.
INDEX_VERSION = 1
# tools/export.py's exit when --strict finds a current identifier no run has proved yet.
# FROZEN, and a literal for that reason: it is read from the exporter of every commit the
# walk reaches, so the value at main's head decides nothing. test/test_export.py holds the
# head's exporter to it.
PENDING = 3
# Per exporter run, which took 0.2s on a Mac on 2026-12-21. The kill decides, not the child.
EXPORT_TIMEOUT = 120


class Skip(Exception):
    """A version this site does not publish, and why."""


class Refuse(Exception):
    """A version that claims a place on the site and does not fit it."""


@dataclasses.dataclass
class Version:
    rev: str | None      # a tag, or None for the working tree
    full: str            # 0.6.1
    minor: str           # 0.6
    url: str             # where SPEC.md says it is published, ending in /0.6/
    source: str | None   # the repository SPEC.md names
    files: dict          # path -> bytes, as the tree holds them

    @property
    def label(self):
        return self.rev or "the working tree"


@dataclasses.dataclass
class Channel:
    current: str     # the spec minor main carries now: a format that is not it has stopped moving
    sequence: str    # main's own sequence, so a consumer can refuse an index older than its last
    catalogs: dict   # minor -> (commit, catalog.json's bytes)


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def read_files(rev):
    """{path: bytes} for SPEC.md, schema/ and conformance/ at `rev`, or in the working tree."""
    if rev is None:
        names = git("ls-files", "--", *PUBLISHED_PATHS).decode().split()
        return {n: (ROOT / n).read_bytes() for n in names}
    names = git("ls-tree", "-r", "--name-only", rev, "--", *PUBLISHED_PATHS).decode().split()
    return {n: git("show", f"{rev}:{n}") for n in names}


def version_from(rev, files):
    """The Version these files publish. Skip when they predate the site, Refuse when a
    schema's $id names somewhere other than its own place under SPEC.md's URL."""
    where = rev or "the working tree"
    if "SPEC.md" not in files:
        raise Skip("it has no SPEC.md")
    spec = files["SPEC.md"].decode()
    m = VERSION.search(spec)
    if not m:
        raise Refuse(f"{where}: SPEC.md states no version")
    full, minor = ".".join(m.groups()), f"{m[1]}.{m[2]}"
    ids = {p: json.loads(b).get("$id", "") for p, b in files.items()
           if p.startswith("schema/") and p.endswith(".json")}
    if not ids:
        raise Refuse(f"{where}: no schema under schema/")
    if not any(i.startswith("https://") for i in ids.values()):
        raise Skip(f"its schemas' $id are not URLs ({sorted(ids.values())[0]}), so {full} "
                   f"predates the site")
    at = PUBLISHED_AT.search(spec)
    if not at:
        raise Refuse(f"{where}: SPEC.md {full} does not say where it is published")
    url = at.group(1)
    if not url.endswith(f"/{minor}/"):
        raise Refuse(f"{where}: SPEC.md {full} is published at {url}, which is not a "
                     f"/{minor}/ directory")
    wrong = sorted(f"{p} says {i}, not {url + p}" for p, i in ids.items() if i != url + p)
    if wrong:
        raise Refuse(f"{where}: a schema's $id is not its own URL: " + "; ".join(wrong))
    end = spec.find("\n\n", at.start())
    source = SOURCE.search(spec, at.start(), end if end != -1 else len(spec))
    return Version(rev, full, minor, url, source.group(0) if source else None, files)


def tag_key(tag):
    return tuple(int(x) for x in TAG.fullmatch(tag).groups())


def candidates(found):
    """{minor: [tag, ...]} best first, from (tag, spec version) pairs. Best is the highest
    spec patch, since /0.6/ promises 0.6's newest text and a tag cut from an older commit
    must not replace it, then the newest tag carrying that patch. Tags compare as numbers:
    v0.9.0 sorts after v0.10.0 as text."""
    out = {}
    for tag, full in sorted(found, reverse=True,
                            key=lambda p: (tuple(int(x) for x in p[1].split(".")), tag_key(p[0]))):
        out.setdefault(full.rsplit(".", 1)[0], []).append(tag)
    return out


def first_publishable(tags, load):
    """load() of the first of `tags` it publishes. Skip moves to the next tag, so a minor
    stays on the site while any tag carrying it is publishable; when none is, Skip with the
    best tag's reason. Refuse is not caught: a tag that claims a place it does not fit stops
    the build rather than being quietly replaced by an older one."""
    reasons = []
    for tag in tags:
        try:
            return load(tag)
        except Skip as exc:
            reasons.append(f"{tag}: {exc}")
    older = len(reasons) - 1
    more = f" (and {older} older tag{'s' if older > 1 else ''})" if older else ""
    raise Skip(reasons[0] + more)


def released(main):
    """{minor: [tag, ...]} for the tags on `main`, best first, and the tags with no spec."""
    found, none = [], []
    for tag in git("tag", "--list", "v*", "--merged", main).decode().split():
        if not TAG.fullmatch(tag):
            continue
        try:
            m = VERSION.search(git("show", f"{tag}:SPEC.md").decode())
        except subprocess.CalledProcessError:
            m = None
        if m:
            found.append((tag, ".".join(m.groups())))
        else:
            none.append(tag)
    return candidates(found), sorted(none, key=tag_key)


def carries(rev, path):
    """Does the tree at `rev` hold `path`?"""
    return subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{rev}:{path}"],
                          capture_output=True).returncode == 0


def spec_minor(rev):
    """The spec major.minor the tree at `rev` states, or None."""
    try:
        m = VERSION.search(git("show", f"{rev}:SPEC.md").decode())
    except subprocess.CalledProcessError:
        return None
    return f"{m[1]}.{m[2]}" if m else None


def sequence(rev):
    """How many commits `rev` has behind it, itself included: what tools/export.py takes as
    --sequence. A shallow clone counts only what it fetched, which is a plausible smaller
    number, so it is refused."""
    if git("rev-parse", "--is-shallow-repository").decode().strip() != "false":
        raise Refuse("this clone is shallow, so a commit's sequence cannot be counted. Fetch "
                     "the whole history (actions/checkout: fetch-depth 0)")
    return git("rev-list", "--count", rev).decode().strip()


@functools.lru_cache(maxsize=None)
def commit_facts(root, commit):
    """(carries the channel's key, the spec minor it states) for one commit of the repository
    at `root`, which is ROOT and is here only to key the answer.

    REMEMBERED FOR THE BUILD. Every format's walk passes over the same commits of main, and
    an answer is two git calls: 13.6 ms a commit on a Mac on 2026-12-21. Asked again by each
    format, that is formats x commits, and at this repository's pace it would have passed the
    deploy job's 10 minutes in about two years."""
    return carries(commit, CHANNEL_KEY), spec_minor(commit)


def channel_commits(minor, tag, main):
    """The commits that may hold `minor`'s newest catalog, newest first: main's first-parent
    line back to `tag`, then the tag's own commit, keeping those whose SPEC.md states `minor`.
    A commit of a later minor is passed over, which is what leaves a format main has moved on
    from with its last catalog. The walk ends at the first commit without the channel's key
    (CHANNEL_KEY): that tree predates the channel, as does every one before it, and a tag
    can be among them."""
    line = git("rev-list", "--first-parent", f"{tag}..{main}").decode().split()
    for commit in [*line, git("rev-parse", f"{tag}^{{commit}}").decode().strip()]:
        has_key, stated = commit_facts(ROOT, commit)
        if not has_key:
            return
        if stated == minor:
            yield commit


def run_exporter(tree, commit, out, strict):
    """The bytes `tree`'s exporter writes for `commit`. Skip when --strict finds an identifier
    still awaiting its recorded run. Refuse on any other failure: falling back to an older
    commit would hide a broken exporter for as long as nobody read this build's log. Without
    --strict nothing is awaited, so every failure is a refusal."""
    cmd = [sys.executable, str(pathlib.Path(tree) / EXPORTER), *(["--strict"] if strict else []),
           "--commit", commit, "--sequence", sequence(commit), "--out", str(out)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=EXPORT_TIMEOUT,
                              env={**os.environ, "AI_DETECTION_SPEC_TELEMETRY": "0"})
    except subprocess.TimeoutExpired as exc:
        raise Refuse(f"{commit[:12]}: {EXPORTER} wrote no catalog in {EXPORT_TIMEOUT}s") from exc
    if strict and proc.returncode == PENDING:
        waiting = sum(line.startswith("  ") for line in proc.stderr.splitlines())
        raise Skip(f"{waiting} identifier{' awaits' if waiting == 1 else 's await'} a "
                   f"recorded run")
    if proc.returncode:
        last = (proc.stderr.strip().splitlines() or ["no message"])[-1]
        raise Refuse(f"{commit[:12]}: {EXPORTER} exited {proc.returncode}: {last}")
    return pathlib.Path(out).read_bytes()


def export_at(commit):
    """The catalog `commit`'s own exporter writes from its own tree, every current identifier
    proved, or Skip while one is not.

    ITS OWN EXPORTER, IN A WORKTREE OF ITS OWN TREE. The exporter reads the catalog, the route
    registry and every scenario's recorded observations beside itself, and the head's exporter
    over an older tree would read that tree's files by today's rules. What runs is a commit on
    main's first-parent line, reviewed as the head was, in a job that holds no secret."""
    with tempfile.TemporaryDirectory() as tmp:
        tree = pathlib.Path(tmp) / "tree"
        try:
            git("worktree", "add", "--detach", str(tree), commit)
        except subprocess.CalledProcessError as exc:
            raise Refuse(f"{commit[:12]}: git could not check it out: "
                         f"{exc.stderr.decode().strip()}") from exc
        try:
            return run_exporter(tree, commit, pathlib.Path(tmp) / CATALOG, strict=True)
        finally:
            git("worktree", "remove", "--force", str(tree))


def newest_catalog(commits, export_at=export_at):
    """(commit, bytes, passed) for the first of `commits` whose catalog is proved in full,
    where `passed` says why each newer one was not it. Skip when none is."""
    passed = []
    for commit in commits:
        try:
            return commit, export_at(commit), passed
        except Skip as exc:
            passed.append(f"{commit[:12]}: {exc}")
    if not passed:
        raise Skip("no commit on main since its tag carries both this format and the "
                   "channel's key")
    older = len(passed) - 1
    raise Skip(passed[0] + (f" (and {older} older commit{'s' if older > 1 else ''})"
                            if older else ""))


def schema_errors(doc, schema):
    """Where `doc` fails the schema whose bytes are `schema`, by bin/classify's own check:
    what a consumer running the reference matcher applies before it reads a catalog."""
    loader = importlib.machinery.SourceFileLoader("classify", str(ROOT / "bin" / "classify"))
    spec = importlib.util.spec_from_loader("classify", loader)
    classify = importlib.util.module_from_spec(spec)
    loader.exec_module(classify)
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "catalog.schema.json"
        path.write_bytes(schema)
        try:
            return classify.schema_errors(doc, path)
        except SystemExit as exc:  # how it reports a missing jsonschema
            raise Refuse(str(exc.code)) from exc


def channel_catalog(minor, commit, data, schema, validate=schema_errors):
    """`data` if it is the catalog `minor`'s channel may publish from `commit`, or Refuse.

    AGAINST THE SCHEMA PUBLISHED BESIDE IT, which is the tag's, while the catalog may come from
    a later commit. A patch changes no requirement (SPEC.md section 10), so the two must agree;
    where they do not, main changed the schema without moving the minor, and every consumer
    that vendored the released schema would refuse this catalog."""
    try:
        doc = json.loads(data)
    except ValueError as exc:
        raise Refuse(f"{commit[:12]}: its exported catalog is not JSON: {exc}") from exc
    want = f"ai-detection-spec/{minor}"
    if not isinstance(doc, dict) or doc.get("format") != want:
        raise Refuse(f"{commit[:12]}: its catalog is not format {want!r}, the only one "
                     f"/{minor}/ may serve")
    source = doc.get("source") or {}
    said, counted = (source.get("commit"), source.get("sequence")), (commit, sequence(commit))
    if said != counted:
        raise Refuse(f"{commit[:12]}: its catalog names commit and sequence {said}, not "
                     f"{counted}, so a consumer could not order it")
    errors = validate(doc, schema)
    if errors:
        raise Refuse(f"{commit[:12]}: its catalog does not validate against the {SCHEMA} "
                     f"published at /{minor}/: " + "; ".join(errors[:5]))
    return data


def released_channel(versions, main, export_at=export_at, validate=schema_errors, say=print):
    """The Channel a deploy publishes: for each version, the newest proved catalog on main."""
    current = spec_minor(main)
    if current is None:
        raise Refuse(f"{main}: SPEC.md states no version, so the index could not say which "
                     f"format is current")
    catalogs = {}
    for v in versions:
        try:
            if SCHEMA not in v.files:
                raise Skip(f"{v.label} publishes no {SCHEMA} to validate it against")
            commit, data, passed = newest_catalog(channel_commits(v.minor, v.rev, main), export_at)
        except Skip as exc:
            say(f"skip: {v.minor} catalog: {exc}")
            continue
        for reason in passed:
            say(f"wait: {v.minor} catalog: {reason}")
        catalogs[v.minor] = (commit, channel_catalog(v.minor, commit, data, v.files[SCHEMA],
                                                     validate))
    return Channel(current, sequence(main), catalogs)


def tree_channel(version, validate=schema_errors):
    """The Channel a pull request's build checks and deploys nowhere: the working tree's
    catalog, from the working tree's exporter. Not --strict, because the identifiers a pull
    request adds have no recorded run until it merges, and their shape is what is checked."""
    head = git("rev-parse", "HEAD").decode().strip()
    with tempfile.TemporaryDirectory() as tmp:
        data = run_exporter(ROOT, head, pathlib.Path(tmp) / CATALOG, strict=False)
    return Channel(version.minor, sequence(head),
                   {version.minor: (head, channel_catalog(version.minor, head, data,
                                                          version.files[SCHEMA], validate))})


def channel_index(channel):
    """catalog/index.json's bytes: what pages.yml signs, and all a consumer trusts before it
    has checked a catalog against the sha256 here. No field without a reader: `version` is
    refused when unknown, `current` tells a format that has stopped moving from one with
    nothing new, `sequence` refuses an index older than the last one accepted, and `sha256`
    is the catalog."""
    def number(minor):
        return tuple(int(x) for x in minor.split("."))
    doc = {"version": INDEX_VERSION, "current": channel.current, "sequence": channel.sequence,
           "formats": {minor: {"sha256": hashlib.sha256(channel.catalogs[minor][1]).hexdigest()}
                       for minor in sorted(channel.catalogs, key=number)}}
    return (json.dumps(doc, indent=2) + "\n").encode()


def render(markdown):
    """Markdown as github.com renders a file. `markdown` mode, never `gfm`: see the docstring."""
    req = urllib.request.Request(
        API, method="POST", data=json.dumps({"text": markdown, "mode": "markdown"}).encode(),
        headers={"Accept": "application/vnd.github+json", "Content-Type": "application/json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ai-detection-spec-site"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    # OSError, not URLError: a timeout while reading the response raises TimeoutError, which
    # urllib does not wrap, and would surface as a traceback instead of this message.
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read().decode()
    except OSError as exc:
        raise Refuse(f"GitHub's Markdown API did not render SPEC.md: {exc}") from exc


def count_headings(markdown):
    """ATX headings outside fenced code: what the rendered page must carry an anchor for.
    As CommonMark closes a fence: on a run of its own character at least as long as the one
    that opened it, with nothing after, so a ``` line inside a ```` block is content."""
    n, fence = 0, None  # (character, length) while inside a fenced block
    for line in markdown.splitlines():
        m = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", line)
        if m:
            run, rest = m.groups()
            if fence is None:
                fence = (run[0], len(run))
            elif run[0] == fence[0] and len(run) >= fence[1] and not rest.strip():
                fence = None
            continue
        if fence is None and re.match(r" {0,3}#{1,6}(\s|$)", line):
            n += 1
    return n


def cited(rev):
    """The SPEC.md anchors a tree links to, in any tracked file."""
    proc = subprocess.run(["git", "-C", str(ROOT), "grep", "-ohE", CITED, *([rev] if rev else [])],
                          capture_output=True, text=True)
    if proc.returncode not in (0, 1):  # 1 is no match, which is a tree citing nothing
        raise Refuse(f"git grep failed: {proc.stderr.strip()}")
    return set(CITED_ANCHOR.findall(proc.stdout))


def page_body(v, rendered, anchors_cited):
    """The rendered spec with github.com's anchor ids, or Refuse."""
    markdown = v.files["SPEC.md"].decode()
    ids = ANCHOR.findall(rendered)
    headings = count_headings(markdown)
    if len(ids) != headings:
        raise Refuse(f"{v.label}: SPEC.md has {headings} headings and the rendered page "
                     f"{len(ids)} anchors, so a section link would land nowhere")
    missing = sorted(anchors_cited - set(ids))
    if missing:
        raise Refuse(f"{v.label}: the tree links to SPEC.md anchors its rendered page lacks: "
                     + ", ".join(missing))
    # github.com prefixes ids in the page and strips the prefix in the browser; a static page
    # must carry the id a link names.
    body = rendered.replace('id="user-content-', 'id="').replace('href="#user-content-', 'href="#')
    return re.sub(r"</?markdown-accessiblity-table>", "", body)


CSS = """
:root{color-scheme:light dark;--fg:#1f2328;--muted:#59636e;--bg:#fff;--line:#d1d9e0;--code:#f6f8fa;--link:#0969da}
@media (prefers-color-scheme:dark){:root{--fg:#f0f6fc;--muted:#9198a1;--bg:#0d1117;--line:#3d444d;--code:#151b23;--link:#4493f8}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
header,main{max-width:860px;margin:0 auto;padding:0 16px}
header{padding-top:16px;padding-bottom:12px;border-bottom:1px solid var(--line);color:var(--muted);font-size:14px}
header a{margin-right:12px}
a{color:var(--link)}
table{border-collapse:collapse;display:block;overflow-x:auto;margin:16px 0}
th,td{border:1px solid var(--line);padding:6px 12px;vertical-align:top;text-align:left}
code{background:var(--code);padding:.1em .3em;border-radius:4px;font-size:90%;overflow-wrap:anywhere}
pre{background:var(--code);padding:12px;overflow-x:auto;border-radius:6px}
pre code{padding:0;background:none;overflow-wrap:normal}
.markdown-heading{position:relative}
h1,h2,h3,h4{line-height:1.25;margin:1.6em 0 .6em}
h2{border-bottom:1px solid var(--line);padding-bottom:.3em}
.anchor{position:absolute;left:-1em;top:50%;transform:translateY(-50%);text-decoration:none;opacity:0}
.anchor::before{content:"#"}
.markdown-heading:hover .anchor,.anchor:focus{opacity:1}
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="canonical" href="{canonical}">
<style>{css}</style>
</head>
<body>
<header>{nav}</header>
<main>
{body}
</main>
</body>
</html>
"""


def link(href, text):
    return f'<a href="{html.escape(href)}">{html.escape(text)}</a>'


def version_page(v, body, extra=()):
    origin = (f"from {link(f'{v.source}/tree/{v.rev}', v.rev)}" if v.rev and v.source
              else f"from {html.escape(v.label)}")
    nav = " ".join([link("../", "All versions"),
                    f"<span>Version {html.escape(v.full)}, {origin}</span><br>",
                    *(link(p, p) for p in sorted([*v.files, *extra]))])
    return PAGE.format(title=f"ai-detection-spec {v.minor}", canonical=html.escape(v.url),
                       css=CSS, nav=nav, body=body)


def index_page(versions, root, channel=None):
    rows = "\n".join(
        f"<tr><td>{link(f'{v.minor}/', v.minor)}</td><td>{html.escape(v.full)}</td>"
        f"<td>{html.escape(v.label)}</td></tr>" for v in versions)
    source = next((v.source for v in versions if v.source), None)
    body = ("<h1>ai-detection-spec</h1>\n"
            "<p>Every released version of the specification, each beside its schemas and "
            "conformance vectors. A catalog's <code>format</code> names the version it "
            "is written to.</p>\n"
            "<table><thead><tr><th>Version</th><th>Text</th><th>Built from</th></tr></thead>"
            f"<tbody>\n{rows}\n</tbody></table>\n"
            + (f"<p>The newest catalog in a version's format is its <code>{CATALOG}</code>. "
               f"{link(INDEX, INDEX)} lists each one's SHA-256 and is signed.</p>\n"
               if channel else "")
            + (f"<p>Source: {link(source, source)}</p>\n" if source else ""))
    return PAGE.format(title="ai-detection-spec", canonical=html.escape(root), css=CSS,
                       nav=link(f"{versions[0].minor}/", f"Newest: {versions[0].minor}"),
                       body=body)


def build(out, versions, render=render, cited=cited, channel=None):
    """Write each version's directory and the index under `out`, and `channel`'s catalogs and
    index with them."""
    if not versions:
        raise Refuse("nothing to publish: no tag on main carries a spec whose schemas name "
                     "their URL. Cut a release first; an empty site would replace the "
                     "published one")
    roots = {v.url[:-len(f"{v.minor}/")] for v in versions}
    if len(roots) != 1:
        raise Refuse(f"versions name different sites: {sorted(roots)}")
    # Everything under `out` is deployed, so a file left by an earlier build would publish a
    # version no tag carries any more.
    if out.exists() and any(out.iterdir()):
        raise Refuse(f"{out} is not empty, and whatever is in it would be deployed")
    versions = sorted(versions, key=lambda v: tuple(int(x) for x in v.full.split(".")),
                      reverse=True)
    for v in versions:
        body = page_body(v, render(v.files["SPEC.md"].decode()), cited(v.rev))
        for path, data in v.files.items():
            dest = out / v.minor / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        extra = [CATALOG] if channel and v.minor in channel.catalogs else []
        if extra:
            (out / v.minor / CATALOG).write_bytes(channel.catalogs[v.minor][1])
        (out / v.minor / "index.html").write_text(version_page(v, body, extra))
    if channel:
        (out / INDEX).parent.mkdir(parents=True, exist_ok=True)
        (out / INDEX).write_bytes(channel_index(channel))
    (out / "index.html").write_text(index_page(versions, roots.pop(), channel))
    return versions


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument("--tree", action="store_true",
                    help="build the working tree's version only, as a pull request does")
    ap.add_argument("--main", default="origin/main",
                    help="publish only tags this ref contains (default: origin/main)")
    args = ap.parse_args()
    try:
        if args.tree:
            try:
                versions = [version_from(None, read_files(None))]
            except Skip as exc:
                raise Refuse(f"the working tree cannot be published: {exc}") from exc
            channel = tree_channel(versions[0]) if (ROOT / CHANNEL_KEY).is_file() else None
        else:
            by_minor, none = released(args.main)
            if none:
                print(f"skip: {len(none)} tags carry no versioned SPEC.md "
                      f"({none[0]} to {none[-1]})")
            versions = []
            for minor, tags in sorted(by_minor.items()):
                try:
                    versions.append(first_publishable(
                        tags, lambda tag: version_from(tag, read_files(tag))))
                except Skip as exc:
                    print(f"skip: {minor}: {exc}")
            # A main that carries the key always publishes an index, with no formats when no
            # catalog qualifies yet, so the signing job never has to guess why one is absent.
            channel = (released_channel(versions, args.main)
                       if versions and carries(args.main, CHANNEL_KEY) else None)
        built = build(args.out, versions, channel=channel)
    except Refuse as exc:
        # stdout, like the skip lines before it: on stderr it printed ahead of them in CI's
        # buffered log, above the lines that explain it.
        print(f"build_site: FAIL -- {exc}")
        return 1
    for v in built:
        print(f"built: {v.url} ({v.full}, {v.label}, {len(v.files)} files)")
        if channel and v.minor in channel.catalogs:
            commit = channel.catalogs[v.minor][0]
            print(f"built: {v.url}{CATALOG} ({commit[:12]}, sequence {sequence(commit)})")
    if channel:
        print(f"built: {INDEX} (current {channel.current}, sequence {channel.sequence}, "
              f"{len(channel.catalogs)} format{'' if len(channel.catalogs) == 1 else 's'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
