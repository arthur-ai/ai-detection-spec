"""The two routes a macOS job's `runs-on` may take, and the proof that they route as
docs/macos-runners.md says.

PINNED, NOT INTERPRETED. tools/check_workflows.py holds every macOS job's `runs-on` to one
of the two forms below, token for token, so formatting is free and nothing else is.
test/test_runs_on.py evaluates both forms in every state a run can be in and compares
them with `expected_route`. On #187 a lint that evaluated whatever expression it was given
had to copy GitHub's expression language, and each copied rule (type conversion, number
parsing, format() escapes) was another place to differ from GitHub. Pinning the text
leaves the evaluator two known expressions to read, and it refuses anything else.

TO CHANGE A ROUTE, edit the form here and the workflow together; the lint prints the form a
job must read.
"""
import json
import re

# A scenario job: the variable, the dispatch input and the split list choose the pool.
# <SPLIT> is the job's split list, needs.scope.outputs.<output_key('self_hosted', job)>.
SCENARIO = ("(inputs.runners == 'self-hosted' || (inputs.runners != 'hosted' && "
            "inputs.runners != 'split' && vars.MACOS_SCENARIO_RUNNERS == 'self-hosted') || "
            "contains(fromJSON(<SPLIT> || '[]'), matrix.scenario)) && "
            "!github.event.pull_request.head.repo.fork && "
            "fromJSON(format('[\"self-hosted\",\"arthur-{0}\"]', matrix.os)) || matrix.os")
# Any other macOS job: the variable alone, and <OS> the same GitHub label on both sides.
RUNTIME = ("vars.MACOS_SCENARIO_RUNNERS == 'self-hosted' && "
           "!github.event.pull_request.head.repo.fork && "
           "fromJSON('[\"self-hosted\",\"arthur-<OS>\"]') || '<OS>'")

_TOK = re.compile(r"\s*(?:('(?:[^']|'')*')|(==|!=|&&|\|\||[!(),.])|([A-Za-z_][\w-]*)|(\S))")
_FUNCS = {"fromjson": (1, 1), "format": (2, 2), "contains": (2, 2)}  # (min, max) arguments


def _tokens(src):
    toks = []
    for s, op, ident, bad in _TOK.findall(src):
        if bad:
            raise ValueError(f"unsupported token {bad!r}")
        toks.append(("s", s[1:-1].replace("''", "'")) if s else ("o", op) if op else ("i", ident))
    return toks


def _inner(runs_on):
    m = re.fullmatch(r"\s*\$\{\{(.*)\}\}\s*", str(runs_on), re.S)
    return m[1] if m else None


def form_problem(runs_on, scenario_job, split_key):
    """None, or why `runs_on` is not the form this job must use. A scenario job uses
    SCENARIO; any other macOS job RUNTIME, with the label it names last."""
    inner = _inner(runs_on)
    try:
        got = _tokens(inner) if inner is not None else None
    except ValueError:
        got = None
    if scenario_job:
        want = SCENARIO.replace("<SPLIT>", split_key)
    else:
        label = got[-1][1] if got and got[-1][0] == "s" else "<OS>"
        want = RUNTIME.replace("<OS>", label)
    if got != _tokens(want):
        kind = "scenario" if scenario_job else "runtime"
        return f"is not the {kind} route tools/runs_on.py pins; it must read ${{{{ {want} }}}}"
    return None


# THE EVALUATOR, for the two forms only. It reads what they use and refuses the rest: an
# unknown token, function or context path, a mixed-type `==` other than null against a
# word, a format() brace other than `{N}`. A refusal is an error, never a guess.
def parse(src):
    toks, pos = _tokens(src), 0

    def peek():
        return toks[pos] if pos < len(toks) else (None, None)

    def take(kind=None, val=None):
        nonlocal pos
        t = peek()
        if t[0] is None or (kind and t[0] != kind) or (val and t[1] != val):
            raise ValueError(f"expected {val or kind or 'a token'}, got {t[1]!r}")
        pos += 1
        return t

    def primary():
        kind, val = take()
        if kind == "s":
            return ("lit", val)
        if (kind, val) == ("o", "("):
            node = or_()
            take("o", ")")
            return node
        if kind != "i" or val in ("true", "false", "null"):
            raise ValueError(f"unexpected {val!r}")
        if peek() == ("o", "("):
            take()
            args = [or_()]
            while peek() == ("o", ","):
                take()
                args.append(or_())
            take("o", ")")
            lo, hi = _FUNCS.get(val.lower(), (1, 0))
            if not lo <= len(args) <= hi:
                raise ValueError(f"{val}() with {len(args)} argument(s) is not supported")
            return ("call", val.lower(), args)
        path = [val]
        while peek() == ("o", "."):
            take()
            path.append(take("i")[1])
        return ("path", ".".join(path))

    def unary():  # `!` binds tighter than `==`, as in GitHub's precedence table
        if peek() == ("o", "!"):
            take()
            return ("!", unary())
        return primary()

    def compare():
        node = unary()
        if peek() in (("o", "=="), ("o", "!=")):
            node = (take()[1], node, unary())
        return node

    def chain(sub, op):
        def parse_chain():
            node = sub()
            while peek() == ("o", op):
                take()
                node = (op, node, sub())
            return node
        return parse_chain

    and_ = chain(compare, "&&")
    or_ = chain(and_, "||")
    node = or_()
    if pos != len(toks):
        raise ValueError(f"unexpected {toks[pos][1]!r}")
    return node


def truthy(v):
    return v not in (None, False, "", 0)


def equal(a, b):
    """`==` as GitHub has it, for what the forms compare. Two strings ignore case. Null
    against a word is GitHub's number conversion: null 0, '' 0, a word NaN."""
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()
    if a is None and b is None:
        return True
    s = b if a is None else a if b is None else None
    if isinstance(s, str) and re.fullmatch(r"\s*|\s*[A-Za-z][\w-]*\s*", s):
        return not s.strip()
    raise ValueError(f"== between {a!r} and {b!r} is not supported")


def evaluate(node, ctx):
    tag = node[0]
    if tag == "lit":
        return node[1]
    if tag == "path":
        if node[1] not in ctx:
            raise ValueError(f"context {node[1]!r} is not modelled")
        return ctx[node[1]]
    if tag == "!":
        return not truthy(evaluate(node[1], ctx))
    if tag in ("&&", "||"):  # GitHub returns an operand, not a boolean
        left = evaluate(node[1], ctx)
        return (evaluate(node[2], ctx) if truthy(left) else left) if tag == "&&" else \
            (left if truthy(left) else evaluate(node[2], ctx))
    if tag in ("==", "!="):
        eq = equal(*(evaluate(n, ctx) for n in node[1:]))
        return eq if tag == "==" else not eq
    name, args = node[1], [evaluate(n, ctx) for n in node[2]]
    if name == "fromjson" and isinstance(args[0], str):
        return json.loads(args[0])
    if name == "format" and isinstance(args[0], str) and isinstance(args[1], str):
        if re.sub(r"\{0\}", "", args[0]).count("{") or re.sub(r"\{0\}", "", args[0]).count("}"):
            raise ValueError(f"format() reads only {{0}}, not {args[0]!r}")
        return args[0].replace("{0}", args[1])
    if name == "contains" and isinstance(args[0], list):
        return any(equal(x, args[1]) for x in args[0])
    raise ValueError(f"unsupported use of {name}()")


def expected_route(var, runners, fork, listed, splits):
    """docs/macos-runners.md's routing, as 'lab' or 'hosted'. A fork's pull request is
    GitHub's whatever else is set. A dispatch's `runners` overrides the variable unless it
    is `variable`. `split` sends a scenario job to the lab when its split list names its
    scenario; any other job, like `Runtime on macOS`, stays GitHub's under `split`."""
    if fork:
        return "hosted"
    mode = runners if runners in ("hosted", "self-hosted", "split") else var
    if mode == "self-hosted" or (mode == "split" and splits and listed == '["s"]'):
        return "lab"
    return "hosted"


def route_problem(runs_on, os_label, input_options, split_key, splits):
    """None, or how `runs_on` departs from expected_route in some state: each value of the
    variable, each of `input_options` (the workflow's `runners` dispatch options), a push, a
    pull request and a fork, the split list set and unset. The lab is exactly
    [self-hosted, arthur-<os_label>] and GitHub's runner exactly [<os_label>]. `splits` is
    whether the job must route by its split list, said from what the job is."""
    inner = _inner(runs_on)

    def where(var, runners, fork, listed):
        ctx = {"vars.MACOS_SCENARIO_RUNNERS": var, "inputs.runners": runners,
               "github.event.pull_request.head.repo.fork": fork,
               "matrix.os": os_label, "matrix.scenario": "s", split_key: listed}
        r = evaluate(node, ctx) if node else runs_on
        return sorted([r] if isinstance(r, str) else list(r) if isinstance(r, list) else [r])

    try:
        node = parse(inner) if inner is not None else None
        want = {"hosted": [os_label], "lab": sorted(["self-hosted", f"arthur-{os_label}"])}
        # fork: None is a push, schedule or dispatch, which has no pull_request; a pull
        # request has no inputs, but a fork is held to GitHub's under every input anyway.
        for fork in (None, False, True):
            for var in ("", "hosted", "self-hosted", "split"):
                for runners in [None] + list(input_options):
                    mode = runners if runners in ("hosted", "self-hosted", "split") else var
                    # The scope job writes the list only when the run is split, as
                    # scenarios.yml's `lab` step does; a fork is tried with it regardless.
                    lists = [None, '["s"]', "[]"] if fork or mode == "split" else [None]
                    for listed in lists:
                        exp = expected_route(var, runners, fork, listed, splits)
                        got = where(var, runners, fork, listed)
                        if got != want[exp]:
                            event = {None: "a push", False: "a pull request",
                                     True: "a fork's pull request"}[fork]
                            return (f"asks for {got} on {event} with the variable "
                                    f"{var or 'unset'}, input {runners}, split list {listed}; "
                                    f"the route is {exp}, {want[exp]}")
    except (ValueError, IndexError, TypeError, json.JSONDecodeError) as e:
        return f"cannot be evaluated: {e}"
    return None
