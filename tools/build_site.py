#!/usr/bin/env python3
"""Build the spec's site: every released spec version, at the URLs its schemas name.

    python3 tools/build_site.py --out site          # each released version, from tags on main
    python3 tools/build_site.py --out site --tree   # the working tree's version only

.github/workflows/pages.yml runs --tree on every pull request, and the tag build after each
release, which it deploys to GitHub Pages.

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
import html
import json
import os
import pathlib
import re
import subprocess
import sys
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


def version_page(v, body):
    origin = (f"from {link(f'{v.source}/tree/{v.rev}', v.rev)}" if v.rev and v.source
              else f"from {html.escape(v.label)}")
    nav = " ".join([link("../", "All versions"),
                    f"<span>Version {html.escape(v.full)}, {origin}</span><br>",
                    *(link(p, p) for p in sorted(v.files))])
    return PAGE.format(title=f"ai-detection-spec {v.minor}", canonical=html.escape(v.url),
                       css=CSS, nav=nav, body=body)


def index_page(versions, root):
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
            + (f"<p>Source: {link(source, source)}</p>\n" if source else ""))
    return PAGE.format(title="ai-detection-spec", canonical=html.escape(root), css=CSS,
                       nav=link(f"{versions[0].minor}/", f"Newest: {versions[0].minor}"),
                       body=body)


def build(out, versions, render=render, cited=cited):
    """Write each version's directory and the index under `out`."""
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
        (out / v.minor / "index.html").write_text(version_page(v, body))
    (out / "index.html").write_text(index_page(versions, roots.pop()))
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
        built = build(args.out, versions)
    except Refuse as exc:
        # stdout, like the skip lines before it: on stderr it printed ahead of them in CI's
        # buffered log, above the lines that explain it.
        print(f"build_site: FAIL -- {exc}")
        return 1
    for v in built:
        print(f"built: {v.url} ({v.full}, {v.label}, {len(v.files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
