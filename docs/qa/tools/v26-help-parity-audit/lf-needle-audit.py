#!/usr/bin/env python3
"""HS-032: find instruments whose verdict depends on the host's line regime, by AST, not by grep.

usage: python docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py
          [--report-only] [--check] [--all] [--file=PATH]... [--dir=PATH] [--repo=PATH] [--json=OUT]
          [--control] [--except=LIST]

Why a reader and not a grep: HS-030's real defect (tests/test_user_preference_register_v26.py before 50d8bfb45)
was `dialogs.index("\\n}\\n", start)` where `dialogs` came from `_source("workspace-dialogs.ts")`, and `_source`
returned `path.read_bytes().decode("utf-8")`. The read and the needle sit two lines apart in different scopes, so
a line-shaped census cannot see the hazard at all - D-736 could only say "Seven other test files share that
unnormalised read pattern" and book the census for the next unit, file by file. The AST resolves the hop: it
follows the name from the read, through the helper that returns it, to the needle that consumes it.

Two read shapes hand back text whose line endings still come from the checkout, and both are taint sources. The
census below is structural - ast nodes matched by shape, not `grep`, which counted 44 lines carrying the string
`read_bytes().decode` in `tests/` and 67 carrying `newline=` while most of those are writes, arguments, or prose:
36 `X.read_bytes().decode(...)` call sites in 17 files, plus 32 `newline=<str>` keywords on an open-family call of
which 30 are reads in 14 files (28 `newline=""`, 2 `newline="\n"`; the 2 writes sit on `w`/`a` modes and cannot
taint a verdict). 66 sources across 31 files, against 401 `read_text()` calls that translate on their own. The
Auditor gets 28 of them into a name or a return in 16 files (18 names, 10 functions) and carries 58 tainted names
from those through the fixpoint.

Three claims, one per entry in CLAIMS:
  lf-needle-on-raw-read      a needle literal containing \\n matched against such text
  bare-lf-split-on-raw-read  text read raw split on exactly "\\n", whose pieces keep a trailing CR on CRLF
  crlf-needle-on-read        a literal containing \\r\\n matched against such text outside a regime probe

The third needs the probe rule. `raw.split("\\r\\n" if "\\r\\n" in raw else "\\n")` - which is what
tests/test_matrix_row_shape.py:97 and tests/test_register_decision_numbers.py:59 both do - asks the host which
separator to use, so its verdict no longer depends on the host. Flagging that would be an over-claim, and this
fence met it on its first run over the tree: 2 findings, both this shape, 0 genuine. `splitlines()` is likewise
absent from SPLIT_METHODS because it breaks on CRLF too, so its pieces never carry a CR on either host.

`--control` plants one falsification per claim in a temp dir and exits non-zero if any plant cannot bite; the
legs in tests/test_line_regime_needles_v26.py call the same code paths with a byte-exact copy of HS-030's own
pre-fix defect, which is the only proof that a fence added after the bug actually catches the bug.

HS-036 closed a seam this fence carried against itself. With no flag it printed its findings and exited 0, so the
walk the usage line invites - `python docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py`, nothing after it -
answered green on a tree that had just named a hazard. That is the shape of the defect the fence reports: the verdict
depended on an argument rather than on the finding. A walk now refuses on any surviving finding, `--report-only` is
the explicit opt-out for the audit use, and `--check` is accepted and means nothing so the leg in
tests/test_line_regime_needles_v26.py that spells the gate `--check` keeps its spelling. No workflow calls this file:
`git grep -l lf-needle-audit` returns the register row, the tool's README row, the tool, and that test file, and
ci.yml reaches it through `python -m pytest -q`.

The exception list had the same seam one layer out. `--except=LIST` accepted an entry that sheltered nothing: a
listed file the walk covered but no longer finds is a carve-out that outlived the defect it named, and the only thing
that noticed was one leg in tests/test_line_regime_needles_v26.py quoting the suppressed count as a literal. The tool
now prints `listed exceptions sheltering nothing: ...` for a listed file it did walk and did not find, and refuses on
it, so the ratchet bites wherever the fence runs and not only under pytest.

One layer out again: the same shape survived in how the list itself is read. `--except=LIST` asked for the path with
`os.path.exists` and, when the answer was no, carried on with an empty set - so a walk whose caller named a list that
was not there printed the same `0 findings` and exit 0 as a walk that had honoured one. Three conditions reached that
silence: the file is gone (PUB-001f deleted `lf-needle-audit.exceptions` at its source, and every caller that still
spells the flag is now naming a path that does not exist), the path is not a file, or the file reads with no entries
in it. A fourth made the first three reachable from one command and invisible from another: `--except` resolved
against the current directory while `--file`, `--dir` and `--all` resolve against `--repo`, so the same invocation is
honoured from the checkout root and silently ignored from anywhere else. `read_exception_list` now resolves the name
the way every other path argument does and returns the condition it found; a list that did not read prints
`exception list: <status> (<path>)`, counts one refusal of its own, and keeps that line and that refusal under
`--report-only`, which opts out of the exit code and says so rather than out of being told. A named list is a claim
that something is sheltered; the tool no longer accepts the claim when it read nothing.
"""
import argparse
import ast
import json
import os
import sys
import tempfile

CLAIMS = {
    "lf-needle-on-raw-read": 'a needle literal containing "\\n" is matched against text this checkout reads '
                             "through the host's line regime",
    "bare-lf-split-on-raw-read": 'text read raw is split on exactly "\\n" and its pieces are used whole, so a CRLF '
                                 "worktree hands them a trailing CR",
    "crlf-needle-on-read": 'a literal containing "\\r\\n" is matched against a read outside a regime probe, '
                           "pinning the verdict to one host's line regime",
}
NEEDLE_METHODS = {"index", "find", "rindex", "rfind", "startswith", "endswith", "count", "partition",
                  "rpartition", "removeprefix", "removesuffix", "split", "rsplit"}
# `splitlines()` is deliberately absent: it breaks on CRLF as well, so its pieces never keep a CR on either
# host, and calling it a hazard would be a claim this fence cannot defend.
SPLIT_METHODS = {"split", "rsplit"}


def repo_root(start):
    """Walk up to the checkout that holds a `tests` dir; works in a shallow clone and from scratch."""
    d = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(d, "tests")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.path.abspath(start)
        d = up


def is_norm_call(node):
    """`X.replace("\\r\\n", "\\n")` - the read that clears the regime, and one of the two things that clear taint."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "replace":
        consts = [x.value for x in node.args if isinstance(x, ast.Constant) and isinstance(x.value, str)]
        if len(consts) == 2 and consts[0] == "\r\n" and consts[1] == "\n":
            return True
    return False


def is_regime_probe(node):
    """`A if "\\r\\n" in X else B` - the read that *asks* the host which regime it is in, so the verdict stops
    depending on it.  HS-032's own calibration: four of the tree's raw reads do this on purpose
    (tests/test_matrix_row_shape.py:97, tests/test_register_decision_numbers.py:59,
    tests/test_key_matrix_chord_guard.py:197 and :358) and none of them can answer differently on Linux, so a
    fence that flags them is over-claiming.  The literal sits on either side of the `in` - `"\r\n" in raw` and
    `raw in ...` are both written here - so both operands are inspected."""
    if not isinstance(node, (ast.IfExp, ast.If)):
        return False
    test = node.test
    if not isinstance(test, ast.Compare) or not isinstance(test.ops[0], (ast.In, ast.NotIn)):
        return False
    sides = [test.left] + list(test.comparators)
    if not any(isinstance(s, ast.Constant) and isinstance(s.value, str) and "\r" in s.value for s in sides):
        return False
    if isinstance(node, ast.IfExp):
        return True
    # a plain `if` only clears what its branches do with the regime, so it is not counted as a resolution here
    return False


def demands_a_line_end(needle):
    """Does this needle require a character to sit immediately before one of its newlines?

    That is the only way a "\\n"-bearing needle can fail to match a CRLF subject: the subject has "\\r" in the slot
    the needle wants the character to occupy. A needle that only ever *starts* a line ("\\n{rid}\\t") matches on both
    hosts, because the CR precedes the LF the needle begins with.
    """
    for i, ch in enumerate(needle):
        if ch == "\n" and i > 0 and needle[i - 1] != "\n":
            return True
    return False


def keeps_regime_read(node):
    """Does this expression hand back text whose line endings still come from the checkout?"""
    src = ast.dump(node)
    if "read_bytes" in src and "decode" in src:
        return True
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        f = sub.func
        if not (isinstance(f, ast.Name) and f.id == "open"
                or isinstance(f, ast.Attribute) and f.attr in ("open", "TextIOWrapper")):
            continue
        for kw in sub.keywords:
            if kw.arg == "newline" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                # newline="" or newline="\n" or newline="\r\n" all disable universal-newline translation
                return True
    return False


def str_consts(node, out=None):
    """Every string constant inside an expression, with the node that carried it (for line numbers)."""
    if out is None:
        out = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            out.append(sub)
    return out


class Auditor:
    def __init__(self, path, text):
        self.path = path
        self.text = text
        self.findings = []
        self.raw_names = {}     # name -> line, assigned from an unnormalised read
        self.raw_funcs = {}     # function name -> line, returns an unnormalised read
        self.tainted = {}       # any name -> line, derived from a raw read (one hop at a time, repeated)
        self.probe_tests = set()  # id() of every `"\r\n" in X` test that asks the host instead of trusting it

    def uses_raw_read(self, node):
        """Does this expression hand back text whose line endings still come from this checkout?"""
        return keeps_regime_read(node) and not is_norm_call(node) and not self.normalised_in(node) \
            and not self.probed_in(node)

    def normalised_in(self, node):
        return any(is_norm_call(sub) for sub in ast.walk(node) if isinstance(sub, ast.Call))

    def probed_in(self, node):
        """Is the regime asked here, so what comes back no longer depends on the host?"""
        return any(is_regime_probe(sub) for sub in ast.walk(node) if isinstance(sub, (ast.IfExp, ast.If)))

    def tainted_expr(self, node):
        """Is this expression's value text that came from an unnormalised read?"""
        if isinstance(node, ast.Name):
            return node.id in self.tainted or node.id in self.raw_names
        if isinstance(node, ast.Attribute):
            return self.tainted_expr(node.value)
        if isinstance(node, ast.Subscript):
            return self.tainted_expr(node.value)
        if isinstance(node, ast.IfExp):
            if is_regime_probe(node):
                # `"\r\n" if "\r\n" in raw else "\n"` picks the host's own separator: not a dependency
                return False
            return self.tainted_expr(node.body) or self.tainted_expr(node.orelse)
        if isinstance(node, ast.Call):
            if is_norm_call(node):
                return False
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr in SPLIT_METHODS:
                if any(is_regime_probe(a) for a in node.args):
                    return False
                return self.tainted_expr(f.value)
            if isinstance(f, ast.Attribute) and f.attr in ("join", "strip", "lstrip", "rstrip", "replace",
                                                           "format", "lower", "upper", "split", "splitlines"):
                base = self.tainted_expr(f.value)
                if f.attr in ("join", "format") and node.args:
                    return base or any(self.tainted_expr(a) for a in node.args)
                return base
            if isinstance(f, ast.Name) and f.id in self.raw_funcs:
                return True
            if isinstance(f, ast.Name) and f.id not in ("open", "codecs"):
                return False
            # any other call over tainted args (e.g. chr(10).join(x), list(x)), or an open(...) handle
            return any(self.tainted_expr(a) for a in node.args) or (
                isinstance(node.func, ast.Attribute) and self.tainted_expr(node.func.value)) or (
                keeps_regime_read(node) and not self.probed_in(node))
        if isinstance(node, ast.BinOp):
            return self.tainted_expr(node.left) or self.tainted_expr(node.right)
        if isinstance(node, (ast.List, ast.Tuple)):
            return any(self.tainted_expr(e) for e in node.elts)
        return False

    def note(self, claim, line, detail):
        self.findings.append({"claim": claim, "file": self.path, "line": line, "detail": detail})

    def run(self):
        tree = ast.parse(self.text)
        # pass 1: raw reads, and functions that hand one back
        for node in ast.walk(tree):
            if isinstance(node, (ast.IfExp, ast.If)) and is_regime_probe(node):
                self.probe_tests.add(id(node.test))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and self.uses_raw_read(node.value):
                for tgt in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                    if isinstance(tgt, ast.Name):
                        self.raw_names[tgt.id] = node.lineno
                        self.tainted[tgt.id] = node.lineno
            if isinstance(node, ast.For) and self.uses_raw_read(node.iter):
                if isinstance(node.target, ast.Name):
                    self.tainted[node.target.id] = node.lineno
            if isinstance(node, ast.With):
                for item in node.items:
                    if item.context_expr is not None and self.uses_raw_read(item.context_expr):
                        if isinstance(item.optional_vars, ast.Name):
                            self.tainted[item.optional_vars.id] = node.lineno
            if isinstance(node, ast.FunctionDef) and self.func_returns_raw(node):
                self.raw_funcs[node.name] = node.lineno
        # pass 2: propagate taint through derived names, to a fixpoint (helpers, slices, joins)
        for _ in range(6):
            grew = False
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and self.tainted_expr(node.value):
                    for tgt in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                        if isinstance(tgt, ast.Name) and tgt.id not in self.tainted:
                            self.tainted[tgt.id] = node.lineno
                            grew = True
            if not grew:
                break
        # pass 3: needles
        for node in ast.walk(tree):
            self.needles(node)
        return self.findings

    def func_returns_raw(self, fn):
        for sub in ast.walk(fn):
            if isinstance(sub, ast.Return) and sub.value is not None:
                if self.uses_raw_read(sub.value) or (isinstance(sub.value, ast.Name)
                                                     and sub.value.id in self.raw_names):
                    if not self.normalised_in(sub.value):
                        return True
        return False

    def needles(self, node):
        if id(node) in self.probe_tests:
            return
        # X.index("\n}\n") / X.split("\n") / X.split("\n---\n") / X.partition("a\nb") / X.count("\n\n")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            base, attr = node.func.value, node.func.attr
            if attr in NEEDLE_METHODS and self.tainted_expr(base):
                probe = any(is_regime_probe(x) for x in node.args)
                for a in node.args:
                    for c in str_consts(a):
                        if "\r\n" in c.value:
                            if not probe:
                                self.note("crlf-needle-on-read", c.lineno,
                                          "%s.%s(%r)" % (src_name(base), attr, c.value))
                        elif c.value == "\n" and attr in SPLIT_METHODS:
                            if not probe:
                                self.note("bare-lf-split-on-raw-read", node.lineno,
                                          '%s.%s("\\n")' % (src_name(base), attr))
                        elif "\n" in c.value and demands_a_line_end(c.value):
                            self.note("lf-needle-on-raw-read", c.lineno, '%s.%s("%s")' % (
                                src_name(base), attr, c.value.replace("\n", "\\n")[:60]))
        # "<literal>" in X,  X == "<literal>",  X != "<literal>"
        if isinstance(node, ast.Compare):
            for op, other in zip(node.ops, node.comparators):
                if isinstance(op, (ast.In, ast.NotIn)):
                    target, needle = (node.left, other) if self.tainted_expr(node.left) else (other, node.left)
                    if not self.tainted_expr(target):
                        continue
                    for c in str_consts(needle):
                        self.check_const(c, target, membership=True)
                elif isinstance(op, (ast.Eq, ast.NotEq)):
                    for target, needle in ((node.left, other), (other, node.left)):
                        if self.tainted_expr(target):
                            for c in str_consts(needle):
                                self.check_const(c, target)

    def check_const(self, const, target, membership=False):
        if not isinstance(const.value, str) or "\n" not in const.value:
            return
        if membership and not demands_a_line_end(const.value):
            # `"\n{rid}\t" not in carried`: CRLF is "\r" *before* the "\n", so the needle still matches on this
            # host and the verdict does not move. Only a needle that pins what comes immediately BEFORE a
            # newline ("foo\n", "a\nb") fails to match a CRLF subject. HS-030's real needle "\n}\n" is caught
            # either way, because "}\n" is demanded. Measured, not assumed:
            # test_only_a_needle_that_pins_a_line_boundary_is_h1 plants both sides.
            return
        who = src_name(target)
        op = "in" if membership else "=="
        if "\r\n" in const.value:
            self.note("crlf-needle-on-read", const.lineno, "%s %s %r" % (who, op, const.value))
        else:
            self.note("lf-needle-on-raw-read", const.lineno,
                      '%s %s "%s"' % (who, op, const.value.replace("\n", "\\n")[:60]))


def src_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return "%s.%s" % (src_name(node.value), node.attr)
    if isinstance(node, ast.Call):
        return "%s(...)" % src_name(node.func)
    if isinstance(node, ast.Subscript):
        return "%s[...]" % src_name(node.value)
    return type(node).__name__


def files_under(root):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git", "node_modules")]
        for fn in filenames:
            if fn.endswith(".py"):
                out.append(os.path.join(dirpath, fn))
    return sorted(out)


def audit_file(path):
    # HS-030's own lesson, aimed at this tool: read the subject normalised, or the census changes with the host.
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    text = text.replace("\r\n", "\n")
    return Auditor(path, text).run()


def control():
    """Plant one falsification per claim, in a temp dir; a claim that cannot bite is a defect here."""
    fixtures = {
        "lf-needle-on-raw-read": 'def _s(n):\n    return (R / n).read_bytes().decode("utf-8")\n'
                                 'src = _s("a.ts")\nstart = src.index("\\n}\\n", 3)\n',
        "bare-lf-split-on-raw-read": 'src = (R / "m.tsv").read_bytes().decode("utf-8")\n'
                                     'rows = src.split("\\n")\nassert rows[2] == "a|b"\n',
        "crlf-needle-on-read": 'src = (R / "m.tsv").read_bytes().decode("utf-8")\nassert "\\r\\n" in src\n',
    }
    unfixed = []
    with tempfile.TemporaryDirectory(prefix="lfneedle-control-") as td:
        for claim, code in fixtures.items():
            tmp = os.path.join(td, "_planted_lf_needle_fixture.py")
            with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(code)
            hits = audit_file(tmp)
            if not any(h["claim"] == claim for h in hits):
                unfixed.append(claim)
    for claim in CLAIMS:
        sys.stdout.write("  %s: %s (%s)\n" % (claim, "does not bite" if claim in unfixed else "bites",
                                              CLAIMS[claim]))
    nlist = 4
    with tempfile.TemporaryDirectory(prefix="lfneedle-list-control-") as td:
        # the three conditions a caller can hand the tool by accident, plus the one good list that proves the reader is
        # not simply reporting everything it is given. A plant here that reads as anything else is a defect in the
        # reader, and the run that cannot tell a missing list from a real one is the defect HS-037 closes.
        with open(os.path.join(td, "ok.list"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("sheltered.py\n")
        with open(os.path.join(td, "empty.list"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write("# a list with no entries in it\n")
        os.mkdir(os.path.join(td, "dir.list"))
        for arg, want in (("no-such-file.list", "missing"), ("dir.list", "unreadable"),
                          ("empty.list", "empty"), ("ok.list", "read")):
            entries, status, resolved = read_exception_list(arg, td)
            ok = status == want and (bool(entries) == (want == "read")) and resolved.startswith(td)
            sys.stdout.write("  exception-list-%s: %s\n" % (want, "bites" if ok else "does not bite"))
            if not ok:
                unfixed.append("exception-list-%s" % want)
    sys.stdout.write("control %d plants, %d not biting\n" % (len(fixtures) + nlist, len(unfixed)))
    return 1 if unfixed else 0


def read_exception_list(path, repo):
    """Resolve `--except` the way every other path argument is resolved and name the condition actually found.

    Returns `(entries, status, resolved)`. `status` is `read` only when the caller's list was found, was a file,
    decoded, and carried at least one entry; otherwise it is `missing`, `unreadable` or `empty` and `entries` is
    empty. A relative name is taken against `repo` because `--file`, `--dir` and `--all` all are: a flag that
    resolved against the current directory was honoured from the checkout root and silently ignored from anywhere
    else, which is the same seam one layer out from the one HS-036 closed.
    """
    resolved = os.path.abspath(path if os.path.isabs(path) else os.path.join(repo, path))
    if not os.path.exists(resolved):
        return set(), "missing", resolved
    if os.path.isdir(resolved):
        return set(), "unreadable", resolved
    try:
        with open(resolved, encoding="utf-8", newline="") as fh:
            body = fh.read()
    except (OSError, UnicodeDecodeError):
        return set(), "unreadable", resolved
    entries = {x.strip().replace("\\", "/") for x in body.splitlines() if x.strip() and not x.startswith("#")}
    if not entries:
        return set(), "empty", resolved
    return entries, "read", resolved


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="accepted and unused: the fence has refused on findings since HS-036")
    ap.add_argument("--report-only", action="store_true",
                    help="print the findings and exit 0 anyway, for an audit walk that is not a gate")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--dir", default=None)
    ap.add_argument("--repo", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--except", dest="except_", default=None,
                    help="named list of files this walk scores but does not refuse; a relative name resolves against "
                         "--repo, and a list that is missing, unreadable or empty is a refusal rather than a no-op")
    a = ap.parse_args()
    repo = os.path.abspath(a.repo) if a.repo else repo_root(os.path.dirname(os.path.abspath(__file__)))
    if a.control:
        sys.exit(control())
    exceptions = set()
    list_status = list_path = None
    if a.except_:
        exceptions, list_status, list_path = read_exception_list(a.except_, repo)
    targets = []
    if a.file:
        targets = [f if os.path.isabs(f) else os.path.join(repo, f) for f in a.file]
    elif a.dir:
        targets = files_under(a.dir if os.path.isabs(a.dir) else os.path.join(repo, a.dir))
    elif a.all:
        targets = files_under(repo)
    else:
        targets = files_under(os.path.join(repo, "tests"))
    findings = []
    for t in targets:
        findings += audit_file(t)
    raw_count = len(findings)

    def relp(p):
        return os.path.relpath(p, repo).replace("\\", "/")

    walked = {relp(t) for t in targets}
    sheltering = {relp(f["file"]) for f in findings}
    stale = sorted(x for x in exceptions if x in walked and x not in sheltering) if a.except_ else []
    if a.except_:
        findings = [f for f in findings if relp(f["file"]) not in exceptions]
    by_claim = {c: [f for f in findings if f["claim"] == c] for c in CLAIMS}
    list_bad = 1 if (a.except_ and list_status != "read") else 0
    refusing = 0 if a.report_only else len(findings) + len(stale) + list_bad
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"files": len(targets), "claims": list(CLAIMS), "by_claim": {k: len(v) for k, v in
                                                                                     by_claim.items()},
                       "stale_exceptions": stale, "refusing": refusing, "findings": findings,
                       "exception_list": None if not a.except_ else
                       {"status": list_status, "path": list_path, "entries": len(exceptions)}}, fh, indent=2)
    sys.stdout.write("audited %d files, %d findings: %s\n" % (
        len(targets), len(findings), ", ".join("%s=%d" % (c, len(by_claim[c])) for c in CLAIMS)))
    if a.except_ and list_bad:
        shown = relp(list_path)
        if shown.startswith(".."):
            shown = list_path
        sys.stdout.write("exception list: %s (%s)\n" % (list_status, shown.replace("\\", "/")))
    elif a.except_:
        # one walk reports both sides, so a leg can assert the list suppressed something without paying for a
        # second pass over the whole tree (the count of files a walk covers moves with main, so it is never quoted
        # here as a constant). A list that did not read gets the line above instead: saying "0 suppressed" here would
        # report the caller's request as granted when nothing was read to grant it.
        sys.stdout.write("before exceptions: %d findings, %d suppressed by %s\n" % (
            raw_count, raw_count - len(findings), os.path.basename(a.except_)))
        sys.stdout.write("listed exceptions sheltering nothing: %s\n" % (", ".join(stale) if stale else "none"))
    for f in findings:
        sys.stdout.write("  %s:%d %s  %s\n" % (
            relp(f["file"]), f["line"], f["claim"], f["detail"][:90]))
    if refusing:
        if findings:
            sys.stdout.write("refusing: %d instrument(s) can answer differently on a different host\n"
                             % len(findings))
        if stale:
            sys.stdout.write("refusing: %d listed exception(s) the walk covered and sheltered nothing\n"
                             % len(stale))
        if list_bad:
            sys.stdout.write("refusing: the named exception list reads %s, so nothing it was asked to shelter was "
                             "read\n" % list_status)
    sys.stdout.write("%d claims, %d refusing%s\n" % (
        len(CLAIMS), refusing, " (report-only)" if a.report_only and (findings or stale or list_bad) else ""))
    if refusing:
        sys.exit(1)


if __name__ == "__main__":
    main()
