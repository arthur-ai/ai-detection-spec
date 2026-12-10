"""The conformance vectors, read once and put in the terms each matcher takes.

A vector carries a catalog document (SPEC.md section 4), evidence rows (section 5) and the
result a conforming matcher must give (section 9). result() hands bin/classify the document
as it stands and states its answer in the vector's terms, so bin/classify and the rendered
SQL are held to one expectation rather than two. authoring_form() is bin/classify's own
reading of a document, for the SQL renderer, which works in the authoring form.

scan_outcome_ok() is the spec's outcome vocabulary, read from the evidence schema. CI's
vocabulary checks and the osquery lint call it, so no copy of how to read the schema exists.
schema_errors() is the one validation of a document against a schema, for the export's test
and for the file release.yml attaches.
"""
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
VECTORS = ROOT / "conformance" / "vectors.json"
EVIDENCE_SCHEMA = ROOT / "schema" / "evidence.schema.json"
CLASSIFY = ROOT / "bin" / "classify"
# A member a matcher must ignore (SPEC.md 5.1), carrying each row's index into the output.
ROW = "conformance_row"


def load():
    return json.loads(VECTORS.read_text())["vectors"]


def scan_outcomes():
    """The evidence schema's outcomes: (the fixed words, the patterns)."""
    anyof = json.loads(EVIDENCE_SCHEMA.read_text())["$defs"]["scan_outcome"]["anyOf"]
    return (tuple(w for o in anyof for w in o.get("enum", ())),
            tuple(o["pattern"] for o in anyof if "pattern" in o))


def scan_outcome_ok(value):
    words, patterns = scan_outcomes()
    return value in words or any(re.fullmatch(p, value) for p in patterns)


def schema_errors(doc, name):
    """Where `doc` fails schema/<name>.schema.json: bin/classify's own check, so the document
    release.yml attaches is validated exactly as the matcher will validate it."""
    loader = importlib.machinery.SourceFileLoader("classify", str(CLASSIFY))
    spec = importlib.util.spec_from_loader("classify", loader)
    classify = importlib.util.module_from_spec(spec)
    loader.exec_module(classify)
    return classify.schema_errors(doc, ROOT / "schema" / f"{name}.schema.json")


def authoring_form(classify, doc):
    """A catalog document as the catalog and route registry bin/classify works in, read by
    bin/classify itself so that no second reading of a document exists. Without the JSON
    Schema step, which result() exercises: the SQL tests run where jsonschema may not be."""
    return classify.from_document(doc, schema=None)


def result(classify, vector):
    """What `bin/classify --json` reports for a vector, in the vector's terms, plus `exit`
    and `stderr`."""
    rows = [{**r, ROW: str(i)} for i, r in enumerate(vector["rows"])]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for name, doc in (("catalog.json", vector["catalog"]), ("rows.json", rows)):
            (tmp / name).write_text(json.dumps(doc))
        proc = subprocess.run(
            [sys.executable, str(CLASSIFY), "--json", "--show-unmatched",
             "--catalog", str(tmp / "catalog.json"), str(tmp / "rows.json")],
            capture_output=True, text=True, env={**os.environ, "AI_DETECTION_SPEC_TELEMETRY": "0"})
    got = {"exit": proc.returncode, "stderr": proc.stderr}
    if proc.returncode:
        return got
    out = json.loads(proc.stdout)

    def idx(listed):
        return sorted(int(r[ROW]) for r in listed)

    matches, findings, agent_frameworks, mcp_servers = [None] * len(rows), {}, {}, {}
    # The three lists are read the same way and kept apart, as SPEC.md 6.6 reports them: a
    # finding in another class's list is the disagreement.
    for into, listed in ((findings, out["findings"]),
                         (agent_frameworks, out.get("agent_frameworks", [])),
                         (mcp_servers, out.get("mcp_servers", []))):
        for f in listed:
            evidence = [int(r[ROW]) for r in f["evidence"]]
            for i in evidence:
                matches[i] = f["id"]
            into[f["id"]] = {"evidence": evidence,
                             **{k: f[k] for k in ("running", "configured", "superseded",
                                                  "only_superseded") if k in f}}
    gap, absent = idx(out.get("gaps", [])), idx(out.get("absences", []))
    # `scans` reports each `ok` marker as {id, at}, not as the row, in input order.
    ok = [i for i, r in enumerate(rows) if r["kind"] == "scan" and i not in gap + absent]
    said = [(s["id"], s["at"]) for s in out.get("scans", [])]
    if said != [(rows[i]["id"], int(rows[i]["ver"])) for i in ok]:
        ok = [f"bin/classify reported scans {said}"]
    unmatched = idx(out.get("unmatched", []))
    # In the order the matcher reported them, NOT through idx(), which sorts: MCP server rows
    # come back in input order (SPEC.md 6.1), and a sorted list would pass a reversed one.
    mcp_server_rows = [int(r[ROW]) for r in out.get("mcp_server_rows", [])]
    seen = set(unmatched) | set(gap) | set(absent) | set(ok) | set(mcp_server_rows) | {
        i for i, a in enumerate(matches) if a}
    dropped = [i for i in range(len(rows)) if i not in seen]
    if len(dropped) != out.get("dropped", 0):
        dropped = [f"bin/classify counted {out.get('dropped', 0)} dropped"]
    got.update(matches=matches, unmatched=unmatched, dropped=dropped,
               mcp_server_rows=mcp_server_rows, scans=ok, absences=absent, gaps=gap,
               findings=findings, agent_frameworks=agent_frameworks, mcp_servers=mcp_servers)
    return got


def _finding(f):
    return {"evidence": f["evidence"], "running": f.get("running", False),
            "configured": f.get("configured", False),
            "superseded": f.get("superseded", []),
            "only_superseded": f.get("only_superseded", False)}


FINDING_KEYS = ("findings", "agent_frameworks", "mcp_servers")
EXPECT_KEYS = ("matches", "unmatched", "dropped", "mcp_server_rows", "scans", "absences",
               "gaps") + FINDING_KEYS


def compare(got, expect, keys=EXPECT_KEYS):
    """Where a matcher's result differs from a vector's expectation, as short strings.
    Only the members the vector states are compared, and only those in `keys`.

    A MEMBER NO MATCHER IS HELD TO IS A PROBLEM, whatever `keys` says. A vector that states
    its MCP servers under a name this file does not read was otherwise skipped, and passed."""
    problems = [f"{key}: the vector states a member nothing compares"
                for key in sorted(set(expect) - set(EXPECT_KEYS))]
    for key in keys:
        if key not in expect:
            continue
        want, have = expect[key], got.get(key)
        if key in FINDING_KEYS:
            want = {a: _finding(f) for a, f in want.items()}
            have = {a: _finding(f) for a, f in (have or {}).items()}
        if want != have:
            problems.append(f"{key}: got {have}, want {want}")
    return problems
