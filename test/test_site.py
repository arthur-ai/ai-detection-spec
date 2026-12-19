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
    so does one into a directory that is not empty, whose leftovers would be deployed.
"""
import copy
import json
import pathlib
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


def main():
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

    print(f"\nsite: {'PASS' if not failures else f'FAIL ({len(failures)})'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
