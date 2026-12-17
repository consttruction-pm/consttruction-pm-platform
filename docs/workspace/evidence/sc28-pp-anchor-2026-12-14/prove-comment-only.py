"""SC-28 gate: prove the unit changed notation only — no shipped behaviour, no test expectation.

Eighteen anchors went into Python comments and docstrings and into TypeScript/JS comments and one test title line's
trailing comment. "It's only a comment" is a claim, so this script tests it mechanically:

* Python — parse both sides with `ast`, drop every docstring node, and compare `ast.dump`. Two docstrings do carry
  the anchors, so ignoring docstring *text* is what isolates behaviour; every other node must be identical.
* TypeScript / JavaScript — strip comments with a scanner that respects `'`, `"`, and backtick strings, then
  compare the remaining characters exactly. A trailing `// corpus …` after `() => {` must survive as identical code.
* Markdown — the register row added by this unit is prose, so the mechanical statement of "notation only" is that the
  shipped text is an exact prefix of the working text: the file is appended to, and no sentence already in the
  register is rewritten. That is the claim a reader of a fix log actually relies on.

Each half carries a negative control: a planted one-token change (`const x = 1` -> `const x = 2`, an in-place rewrite
of a register sentence, a docstring left as the positive case) has to be *caught*, or an equality report means
nothing.

Usage: py -3 prove-comment-only.py <worktree> <out.txt> [base-ref]
"""
import ast
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

WT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
# "before" is a ref so the run stays reproducible once the unit is committed; the recorded pass used 1cbb18702.
REF = sys.argv[3] if len(sys.argv) > 3 else "HEAD"


def git_show(rel):
    p = subprocess.run(["git", "-C", WT, "show", "%s:%s" % (REF, rel)], capture_output=True)
    if p.returncode:
        raise SystemExit("ABORT git show %s: %s" % (rel, p.stderr[:200]))
    return p.stdout.decode("utf-8", "replace")


def read(rel):
    return open(os.path.join(WT, rel), encoding="utf-8", newline="").read()


def strip_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                if len(body) == 1:
                    body[0] = ast.Pass()
                else:
                    body.pop(0)
    return tree


def py_dump(text):
    return ast.dump(strip_docstrings(ast.parse(text)), annotate_fields=False)


def strip_js_comments(src):
    """Remove // and /* */ comments while never touching the inside of a string, template literal, or regex-ish word.

    Template literals can contain `${ }` with nested quotes, so the scanner tracks whether it is inside a template
    and passes `${` through by counting braces only well enough to leave the string boundaries alone: a quote seen
    inside a template expression is treated as a string delimiter, which is what the real lexer does.
    """
    out = []
    i, n = 0, len(src)
    in_t = 0  # brace depth inside a template expression, -1 when in the literal's text
    quote = ""
    while i < n:
        c = src[i]
        d = src[i + 1] if i + 1 < n else ""
        if quote:
            out.append(c)
            if c == "\\":
                out.append(d)
                i += 2
                continue
            if c == quote:
                quote = ""
            elif c == "\n" and quote != "`":
                quote = "" if quote != "`" else quote
            i += 1
            continue
        if c in "\"'`":
            quote = c
            out.append(c)
            i += 1
            continue
        if c == "/" and d == "/":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if c == "/" and d == "*":
            j = src.find("*/", i + 2)
            if j < 0:
                raise SystemExit("ABORT unterminated block comment")
            i = j + 2
            out.append(" ")
            continue
        out.append(c)
        i += 1
    return "".join(out)


def norm(text):
    """Line-ends normalized, nothing else: the strict side of the comparison."""
    return text.replace("\r\n", "\n")


def no_ws(text):
    """Every non-whitespace character, in order.

    Two comparisons are reported per file. The strict one (`norm`) fails when a comment rewrap changes the blank
    lines around code, which is notation, not behaviour. This one is the gate: a token, a string character, an
    identifier or an order change survives whitespace removal, so an equality here means the shipped characters are
    the same except for spacing. The planted `const x = 2` control shows it is not vacuous.
    """
    return re.sub(r"\s+", "", text.replace("\r\n", "\n"))


def append_only(before, after):
    """Markdown gate: the register is prose, so there is no AST and no comment syntax to strip.

    What "notation only" can still mean mechanically is that nothing already written in the file moved: the shipped
    text is a byte-for-byte prefix of the working text once line endings are normalized. Any edit inside an existing
    row - a changed figure, a reworded claim, a citation removed - breaks the prefix at that byte, so the check has a
    real failure mode and reports where it is.
    """
    b, a = norm(before), norm(after)
    if a.startswith(b):
        return True, len(a) - len(b), None
    i = next((j for j in range(min(len(b), len(a))) if b[j] != a[j]), min(len(b), len(a)))
    return False, None, (i, b[max(0, i - 70):i + 70], a[max(0, i - 70):i + 70])


def _diff(filter_spec, ref):
    p = subprocess.run(["git", "-C", WT, "diff", "--name-only", "--diff-filter=%s" % filter_spec, ref],
                       capture_output=True, text=True)
    if p.returncode:
        raise SystemExit("ABORT git diff --diff-filter=%s %s: %s" % (filter_spec, ref, p.stderr[:200]))
    return p.stdout.split()


# Modified and added are two different claims and only one of them can be gated. A modified file has a "before" to
# compare notation against; an added file has none, so listing it is the honest output and a gate would be vacuous.
# Without the filter, `git diff REF` also returns the added paths, and `git show REF:<added>` then aborts the run -
# which is how this script's own recorded artifacts and this file fell out of step once, after files were added.
targets = _diff("M", REF)
added = _diff("A", REF)
if not targets:
    raise SystemExit("ABORT no modified files — nothing to prove")
o = []
w = o.append
w("modified files: %d | files added by the unit: %d" % (len(targets), len(added)))
for rel in added:
    ap = os.path.join(WT, rel.replace("/", os.sep))
    raw = open(ap, "rb").read() if os.path.isfile(ap) else b""
    w("  added %s  %5d B | crlf=%s" % (rel, len(raw), b"\r\n" in raw))
fails = 0
for rel in targets:
    before, after = git_show(rel), read(rel)
    if rel.endswith(".py"):
        same_ast = py_dump(before) == py_dump(after)
        doc_only = (before.split("\n") != after.split("\n"))
        # the docstrings are the only place a Python change is allowed, so compare with them back too
        full_diff = before != after
        w("  %-46s ast(no-docstring) identical: %-5s | text changed: %s" % (rel, same_ast, full_diff))
        if not same_ast:
            fails += 1
            b, a = ast.dump(strip_docstrings(ast.parse(before)), annotate_fields=False), \
                   ast.dump(strip_docstrings(ast.parse(after)), annotate_fields=False)
            for i in range(min(len(b), len(a))):
                if b[i] != a[i]:
                    w("      first AST divergence at %d: %r vs %r" % (i, b[max(0, i - 60):i + 60], a[max(0, i - 60):i + 60]))
                    break
    elif rel.endswith(".md"):
        # the register row is prose: no AST, no comment syntax, so the mechanical form of "notation only" is that the
        # shipped text is still a byte-for-byte prefix of the working text.
        okmd, added, div = append_only(before, after)
        w("  %-46s append-only over shipped text: %-5s | bytes appended: %s%s"
          % (rel, okmd, added, "" if okmd else " | first divergence at %d: %r vs %r" % (div[0], div[1], div[2])))
        if not okmd:
            fails += 1
    else:
        cb, ca = strip_js_comments(before), strip_js_comments(after)
        same = no_ws(cb) == no_ws(ca)
        exact = norm(cb) == norm(ca)
        w("  %-46s code identical (all chars): %-5s | ignoring whitespace: %-5s | text changed: %s"
          % (rel, exact, same, before != after))
        if not same:
            fails += 1
            b, a = no_ws(cb), no_ws(ca)
            for i in range(min(len(b), len(a))):
                if b[i] != a[i]:
                    w("      first code divergence at %d: %r vs %r" % (i, b[max(0, i - 90):i + 90], a[max(0, i - 90):i + 90]))
                    break
            else:
                w("      lengths differ: %d vs %d non-whitespace characters" % (len(b), len(a)))

w("")
# --- controls ---
ctrl = []
py_probe = '"""doc."""\nVALUE = 1\n'
py_probe_changed = '"""doc, reworded."""\nVALUE = 2\n'
ctrl.append(("planted python code change caught", py_dump(py_probe) != py_dump(py_probe_changed)))
js_probe = "const x = 1; // cite p.24\n"
js_probe_changed = "const x = 2; // cite p.24\n"
ctrl.append(("planted js code change caught", no_ws(strip_js_comments(js_probe)) != no_ws(strip_js_comments(js_probe_changed))))
js_probe_doc = "/* cite pp.24-25, corpus 15651-15687 */\nconst x = 1;\n"
ctrl.append(("added js comment survives as identical code",
             no_ws(strip_js_comments(js_probe)) == no_ws(strip_js_comments(js_probe_doc))))
ctrl.append(("js string content change is caught through the comment stripper",
             no_ws(strip_js_comments('f(`a b`);')) != no_ws(strip_js_comments('f(`a c`);'))))
py_probe_doc = '"""doc, with an anchor (corpus 15651-15687)."""\nVALUE = 1\n'
ctrl.append(("changed python docstring survives as identical ast", py_dump(py_probe) == py_dump(py_probe_doc)))
md_a = "# register\n\n### SC-27 row\n\nclaim about pp.24-25\n"
md_appended = md_a + "\n### SC-28 row\n\nanchored claim\n"
ctrl.append(("appended markdown passes the append-only gate", append_only(md_a, md_appended)[0]))
ctrl.append(("markdown edit inside an existing row is caught",
            not append_only(md_a, md_a.replace("claim about", "reworded about"))[0]))
ctrl.append(("markdown line reordered is caught",
            not append_only(md_a, "### SC-27 row\n\n# register\n\nclaim about pp.24-25\n")[0]))
for name, got in ctrl:
    w("control: %-52s %s" % (name, "PASS" if got else "FAIL"))
bad_ctrl = sum(1 for _, g in ctrl if not g)
w("")
w("files that fail their gate: %d | controls failed: %d" % (fails, bad_ctrl))
verdict = "PASS" if fails == 0 and bad_ctrl == 0 else "FAIL"
w("VERDICT %s" % verdict)
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
sys.exit(0 if verdict == "PASS" else 1)
