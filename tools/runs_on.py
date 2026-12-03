"""Where a macOS job's `runs-on` sends it, evaluated as GitHub evaluates it, and how that
departs from docs/macos-runners.md's routing. tools/check_workflows.py runs it on every
macOS job; test/test_runs_on.py breaks it.

EVALUATED, NOT MATCHED, AND COMPARED WITH THE WHOLE RULE. On #187, substring rules each
passed an expression that routed wrongly, and so did asserting a few cases. So the labels
a job asks for, in every state a run can be in, must equal `expected_route`'s.

THE PARSER TAKES THE SUBSET THE WORKFLOWS USE. Any other token, function or context path,
or a wrong argument count, is a ValueError rather than a guess: an unmodelled path read as
null would silently drop the branch it guards.
"""
import json
import re

_TOK = re.compile(r"\s*(?:('(?:[^']|'')*')|(==|!=|&&|\|\||[!(),.])|([A-Za-z_][\w-]*)|(\S))")
_FUNCS = {"fromjson": (1, 1), "format": (1, 99), "contains": (2, 2)}  # (min, max) arguments


def parse(src):
    toks = []
    for s, op, ident, bad in _TOK.findall(src):
        if bad:
            raise ValueError(f"unsupported token {bad!r}")
        toks.append(("s", s[1:-1].replace("''", "'")) if s else ("o", op) if op else ("i", ident))
    pos = 0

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
        if kind != "i":
            raise ValueError(f"unexpected {val!r}")
        if val in ("true", "false", "null"):
            return ("lit", {"true": True, "false": False, "null": None}[val])
        if peek() == ("o", "("):
            take()
            args = []
            if peek() != ("o", ")"):
                args.append(or_())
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


def _number(v):
    """GitHub's conversion for `==` across types: null 0, booleans 1 and 0, a string its
    number ('' is 0, text NaN), an array or object NaN. So `fork == '1'` is true there."""
    if v is None or isinstance(v, (bool, int, float)):
        return float(v or 0)
    if isinstance(v, str):
        try:
            return float(v) if v.strip() else 0.0
        except ValueError:
            return float("nan")
    return float("nan")


def equal(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return a.lower() == b.lower()  # GitHub ignores case
    if isinstance(a, (list, dict)) or isinstance(b, (list, dict)):
        return a is b  # by reference; NaN against anything else
    if type(a) is type(b):
        return a == b
    return _number(a) == _number(b)


def paths(node):
    """Every context path the expression reads."""
    if node[0] == "path":
        return {node[1]}
    kids = node[2] if node[0] == "call" else node[1:] if node[0] != "lit" else ()
    return set().union(*(paths(k) for k in kids if isinstance(k, tuple)))


def evaluate(node, ctx):
    tag = node[0]
    if tag == "lit":
        return node[1]
    if tag == "path":
        if node[1] not in ctx:
            raise ValueError(f"context {node[1]!r} is not modelled by this check")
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
    if name == "fromjson":
        return json.loads(args[0])
    if name == "format":
        return re.sub(r"\{(\d+)\}", lambda m: str(args[1 + int(m[1])]), args[0])
    if name == "contains" and isinstance(args[0], list):
        return any(str(x).lower() == str(args[1]).lower() for x in args[0])
    raise ValueError(f"unsupported use of {name}()")


def expected_route(var, runners, fork, listed, splits):
    """docs/macos-runners.md's routing, as 'lab' or 'hosted'. A fork's pull request is
    GitHub's whatever else is set. A dispatch's `runners` overrides the variable unless it
    is `variable`. `split` sends a job to the lab only when it reads its split list and the
    list names its scenario; a job that reads none, like `Runtime on macOS`, stays GitHub's."""
    if fork:
        return "hosted"
    mode = runners if runners in ("hosted", "self-hosted", "split") else var
    if mode == "self-hosted" or (mode == "split" and splits and listed == '["s"]'):
        return "lab"
    return "hosted"


def route_problem(runs_on, os_label, input_options, split_key):
    """None, or how `runs_on` departs from expected_route in some state.

    os_label: the matrix's `os` entry, or None for a job with no matrix, whose GitHub label
    is then whatever it asks for on a plain push. Ours must be `arthur-<that label>`, so
    both pools promise the same OS. input_options: the workflow's `runners` dispatch
    options, empty when it has none. split_key: the context path of the job's split list."""
    m = re.fullmatch(r"\s*\$\{\{(.*)\}\}\s*", str(runs_on), re.S)

    def where(var, runners, fork, listed):
        ctx = {"vars.MACOS_SCENARIO_RUNNERS": var, "inputs.runners": runners,
               "github.event.pull_request.head.repo.fork": fork,
               "matrix.os": os_label, "matrix.scenario": "s", split_key: listed}
        r = evaluate(node, ctx) if node else runs_on
        return sorted([r] if isinstance(r, str) else list(r) if isinstance(r, list) else [r])

    try:
        node = parse(m[1]) if m else None
        splits = bool(node) and split_key in paths(node)
        if os_label is None:
            hosted = where("", None, None, None)
            if len(hosted) != 1 or "macos" not in str(hosted[0]):
                return (f"asks for {hosted} on a push with the variable unset, not one of "
                        f"GitHub's macOS labels")
            os_label = hosted[0]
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
