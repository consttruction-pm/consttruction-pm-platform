#!/usr/bin/env python3
"""SC-26: prove the correction moved prose and nothing else.

A unit that edits comments has no business asking a reviewer to trust "comment-only" as a claim. This script compares
the base tree against this one on the executable surface only: for Python, docstrings are stripped from the parse tree
and both versions are re-emitted with `ast.unparse`, which discards comments, formatting, and docstring text while
keeping every statement, name, and string literal; for TypeScript, `/* */` blocks and `//` runs are removed with quote
state tracked across the line, because a `//` inside a string is not a comment. Whatever survives is the code, and the
code must be byte-identical.

This is the check that a `git diff --stat` cannot do: diff line counts say how much moved, they do not say whether the
moved lines executed. It also guards the opposite direction — if an executable line had been edited, the unit would be
a behavior change wearing a docs label, and the suite it skips would be hiding it.

Usage: py -3 check-comment-only.py <base-root> <head-root> [paths...]
"""
import ast
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

BASE, HEAD = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
PATHS = sys.argv[3:] or ["src/construction_pm/scenario_repository.py", "src/construction_pm/scenario_api.py",
                         "src/construction_pm/scenario_merge.py", "apps/web/src/scenario-difference-report.ts"]
CONTROL = ("src/construction_pm/scenario_api.py", "apps/web/src/scenario-difference-report.ts")


def strip_docstrings(tree):
    """Drop the leading string expression of a module, class, or function; leave every other literal alone."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                node.body = body[1:] or [ast.Pass()]
    return tree


def executable(root, rel):
    """The code in a file, with prose removed: blank lines included are not part of it either, because a comment that
    becomes nothing must leave the comparison aligned rather than one line shorter."""
    text = open(os.path.join(root, rel), encoding="utf-8", newline="").read().replace("\r\n", "\n")
    if rel.endswith(".py"):
        if not text.endswith("\n"):
            text += "\n"
        out = ast.unparse(strip_docstrings(ast.parse(text)))
    else:
        out = strip_ts(text)
    return "\n".join(x for x in out.split("\n") if x.strip())


def strip_ts(text):
    """Remove `/* */` blocks and `//` runs, tracking quote state across the line: a `//` inside a string is not a comment."""
    out, in_block = [], False
    for line in text.split("\n"):
        i, quote, kept = 0, None, []
        while i < len(line):
            ch = line[i]
            if in_block:
                if line.startswith("*/", i):
                    in_block, i = False, i + 2
                    continue
                i += 1
                continue
            if quote:
                kept.append(ch)
                if ch == quote:
                    quote = None
                elif ch == "\\":
                    i += 1
                    if i < len(line):
                        kept.append(line[i])
                i += 1
                continue
            if ch in ("'", '"', "`"):
                quote = ch
                kept.append(ch)
                i += 1
                continue
            if line.startswith("/*", i):
                in_block = True
                i += 2
                continue
            if line.startswith("//", i):
                break
            kept.append(ch)
            i += 1
        out.append("".join(kept))
    return "\n".join(out)


def variants():
    """(label, path, text, expect_identical) — both directions a comparator has to be able to read.

    The prose variants must actually edit prose: an anchor that is not in the file would leave the variant byte-equal
    and the row would pass for the wrong reason, so each one is asserted to have changed the text below.
    """
    out = []
    for rel in CONTROL:
        raw = open(os.path.join(HEAD, rel), encoding="utf-8", newline="").read().replace("\r\n", "\n")
        if rel.endswith(".py"):
            prose = raw.replace('"""', '"""SC-26 control  ', 1)
            code = raw.rstrip("\n") + "\nsc26_control = 1\n"
            comment = raw.rstrip("\n") + "\n# sc26 control comment\n"
        else:
            prose = raw.replace("One band of the difference grid", "One band of the X grid", 1)
            code = raw.rstrip("\n") + "\nexport const sc26Control = 1;\n"
            comment = raw.rstrip("\n") + "\n// sc26 control comment\n"
        assert prose != raw, "anchor absent in %s: the prose control would prove nothing" % rel
        assert code != raw and comment != raw, "variant unchanged for %s" % rel
        out.append(("prose-only edit", rel, prose, True))
        out.append(("comment line appended", rel, comment, True))
        out.append(("executable line appended", rel, code, False))
    return out


bad = []
print("base %s" % BASE)
print("head %s" % HEAD)
print("=== controls on the comparator itself (a prose edit must vanish, a code edit must not)")
tmp = tempfile.mkdtemp(prefix="sc26-ctl-")
for label, rel, text, expect in variants():
    p = os.path.join(tmp, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8", newline="").write(text)
    a, b = executable(tmp, rel), executable(HEAD, rel)
    ident = a == b
    ok = ident == expect and len(b) > 200
    print("  %-44s %-22s | executable identical: %-5s | expected %-5s | surviving chars %6d | %s"
          % (rel, label, ident, expect, len(b), "ok" if ok else "CONTROL FAILED"))
    if not ok:
        bad.append("control %s %s" % (rel, label))
print()
same_n = line_n = 0
for rel in PATHS:
    b, h = executable(BASE, rel), executable(HEAD, rel)
    braw = open(os.path.join(BASE, rel), encoding="utf-8", newline="").read().replace("\r\n", "\n")
    hraw = open(os.path.join(HEAD, rel), encoding="utf-8", newline="").read().replace("\r\n", "\n")
    bl, hl = len(braw.split("\n")), len(hraw.split("\n"))
    same = b == h
    same_n += 1 if same else 0
    line_n += 1 if bl == hl else 0
    if bl != hl:
        bad.append("line count moved in " + rel)
    print("%-46s | file lines %4d -> %4d (%s) | executable %7d -> %7d chars | identical: %s"
          % (rel, bl, hl, "unchanged" if bl == hl else "MOVED", len(b), len(h), "yes" if same else "NO"))
    if not same:
        bad.append(rel)
        for n, (x, y) in enumerate(zip(b.split("\n"), h.split("\n")), 1):
            if x != y:
                print("   first executable difference at unparsed line %d:\n     base %r\n     head %r"
                      % (n, x[:90], y[:90]))
                break
print()
print("paths %d | executable-identical %d/%d | line-count-neutral %d/%d | control failures %d"
      % (len(PATHS), same_n, len(PATHS), line_n, len(PATHS),
         len([x for x in bad if x.startswith("control ")])))
sys.exit(1 if bad else 0)
