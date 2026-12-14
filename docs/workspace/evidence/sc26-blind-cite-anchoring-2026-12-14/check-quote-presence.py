#!/usr/bin/env python3
"""SC-26: every quotation that code prose attributes to the Help is checked verbatim against the sheet.

The committed pairing checker (SC-22's `enumerate-cites3.py`) only reads a quotation when it is the candidate it pairs
with a page cite, and only when that quotation survives its reach limits: the 25-character floor in `QUOTE`, a quote
pair on one physical line, a ±2-line pairing window, and quotation marks as the only carrier — a Help topic named in
italics is not a quotation to it at all. `checker-reach-base.out` runs the committed checker over the base tree and
reads its verdict at each of the six sites SC-26 corrected; none of them convicts:

  * `scenario_repository.py:5` cites p.19-22 for a Help topic named "About reflection projects". At 25 characters the
    string is exactly at the floor, so the checker does see it — and answers NOT-IN-CORPUS, a blind class that no gate
    turns red on. The sheet prints no such title anywhere; the chapter is "Creating and Using Reflections"
    (printed p.19-24, TOC corpus 569).
  * `:8` attributes "is linked to the source project" to "that text" and `:13` attributes "copies changes from the
    reflection project into the source project" to the same sentence. Both are quoted wording the sheet never prints —
    it says "Internally, contains a link to the source project" at corpus 15357 — and at 31 and 66 characters they are
    well over the floor, but the nearest cite is line 5, so the pairing window is what hides them: no census row exists.
  * `:209` wraps "Review the merge log to see which activities / were not merged" across two comment lines, out of the
    window again, and `scenario_merge.py:505`'s "review the merge log" is 20 characters, under the floor. Neither
    phrase prints anywhere in the sheet.
  * `scenario_api.py:7-8` names *About reflection projects* / *Merge with source project* in italics, so its p.19-22
    cite pairs with no quotation and reports NO-QUOTE, while the sheet's own titles are "Create a Reflection" (p.19),
    "Printing a reflection difference report" (p.20) and "Merging a Reflection with the Source project" (p.21).

So this probe asks the wider question independently of pairing: take prose that *invokes* the Help (a blob containing
Help / sheet / corpus / printed / a G-number), pull every quotation out of it, and ask whether the sheet prints it.
A quotation the sheet does not print is a fabricated citation whatever the neighbouring page number says. Executable
string literals are excluded because they are not offered as Help evidence (SC-25 counted 66 of those separately), and
`docs/audit/fix-log-scenario.md` is excluded because SC-25's page-truth audit already measures the register.

Python prose comes from `tokenize` comments plus `ast` docstrings; TypeScript/JavaScript prose from `//` runs grouped
into blocks and from `/* */` comments. A `//` inside a string literal is not a comment, so the scanner tracks quote
state across the line rather than splitting on the first slash pair.

Exit code: 1 if any Help-facing quotation is absent from the sheet, 0 if all of them print.

Usage: py -3 check-quote-presence.py [root] [--all]
"""
import ast
import importlib.util
import io
import os
import re
import sys
import tokenize

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--")
                       else r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc26")
SHOW_ALL = "--all" in sys.argv
FLOOR = 12                      # the committed checker's floor is 25; that gap is one of the findings
QUOTE = re.compile('["\u201c]([^"\u201c\u201d]{%d,220})["\u201d]' % FLOOR)
TITLE = re.compile(r"(?<!\*)\*([^*\n]{6,60})\*(?!\*)")
ATTR_WORD = r"(?:\bHelp\b|\bsheet\b|booklet|G575\d\d|\bcorpus\b|\bprinted\b|\bFAQ\b|that text|\bdescribes\b|\bpromises\b|equivalent of)"
ATTR_CLAUSE = re.compile(ATTR_WORD + r"[^\"\u201d]*$")
LOOKBACK = 160
BULLET = re.compile(r"^\s*(?:[*+\u2022-]|\d+[.)])\s+")
HELP_FACE = re.compile(r"\bHelp\b|\bsheet\b|\bcorpus\b|\bprinted\b|G5753\d|\bv26\b")
REJECT = re.compile(r"[\\{}]|=>|===|->|https?:|\.(?:js|py|ts|tsx|json|mjs|sql)\b|\bSELECT\b|^\s*/|\d+\s*px")
CITE_RE = re.compile(r"\bp\.\s?\d")
SUBS = ("src/construction_pm", "tests", "apps/web/src", "apps/web/e2e", "docs/audit")
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("enumerate_cites3_sc26quotes", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)


def python_blobs(text):
    """(line, blob) for every comment and every docstring; consecutive comments are not merged (each is a claim)."""
    out = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                out.append((tok.start[0], tok.string))
    except (tokenize.TokenError, IndentationError) as exc:
        out.append((-1, "# tokenize failed: %s" % exc))
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        out.append((-1, "# parse failed: %s" % exc))
        return out
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                out.append((node.body[0].lineno if node.body else 1, doc))
    return out


def script_blobs(text):
    """(line, blob) for // runs (merged when consecutive) and /* */ comments, ignoring // inside string literals."""
    out = []
    pending, pending_start = [], 0
    for i, line in enumerate(text.split("\n"), 1):
        seg = comment_segment(line)
        if seg:
            if i == pending_start + len(pending):
                pending.append(seg)
            else:
                if pending:
                    out.append((pending_start, "\n".join(pending)))
                pending, pending_start = [seg], i
        else:
            if pending:
                out.append((pending_start, "\n".join(pending)))
                pending = []
    if pending:
        out.append((pending_start, "\n".join(pending)))
    for m in re.finditer(r"/\*(.*?)\*/", text, re.S):
        out.append((text[:m.start()].count("\n") + 1, m.group(1)))
    return out


def shape(inner):
    """WRAP-PARITY when the marks pair across a line break, CODEISH when the span carries code, PROSE otherwise.

    A wrapped span is usually the checker's pairing parity talking, not an author: an unmatched close-quote at the end
    of one sentence pairs with the next open-quote and the text between them is quoted against its will. That is
    WRAP-PARITY, and it starts with a space, a digit or punctuation. A wrapped span that opens with a capital is a
    quotation the author reflowed across lines (WRAP-QUOTE) — `scenario_repository.py:209` is exactly that, and
    excluding it would hide a fabricated sentence. A single-line span is PROSE, a deliberate quotation.
    """
    if chr(10) in inner:
        if inner[:1].isalpha() and inner[:1].isupper():
            return "WRAP-QUOTE"
        return "WRAP-PARITY"
    if re.search(r"[<>=|.]|\bconst\b|\bself\b|\bassert\b|_|%s|\bdef \b|\blet \b", inner):
        return "CODEISH"
    return "PROSE"


def comment_segment(line):
    """The text after a real `//`, or None when the line has no comment outside quotes."""
    quote = None
    j = 0
    while j < len(line):
        ch = line[j]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
        elif ch == "/" and line.startswith("//", j):
            return line[j + 2:]
        j += 1
    return None


corpus = ck.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))
joined = corpus.joined

# Same selection as the committed census (enumerate-cites3.scan), asserted not assumed: two probes of different
# denominators cannot be read side by side.
selected = []
for sub in SUBS:
    d = os.path.join(ROOT, sub)
    if not os.path.isdir(d):
        continue
    for dirpath, dirnames, filenames in os.walk(d):
        for name in sorted(filenames):
            if not name.endswith((".py", ".ts", ".tsx", ".mjs", ".md")):
                continue
            if "scenario" not in name and "e2e" not in name and "reflection" not in name:
                continue
            if sub == "docs/audit" and name != "fix-log-scenario.md":
                continue
            selected.append(os.path.relpath(os.path.join(dirpath, name), ROOT).replace("\\", "/"))
census_files = sorted(os.path.relpath(p, ROOT).replace("\\", "/") for p in ck.scan(corpus, ROOT, "v3")[0])


def sets_equal(a, b):
    return sorted(a) == sorted(b)


same = sets_equal(selected, census_files)
dropped = [p for p in selected if p != "src/construction_pm/scenario_merge.py"]
control = sets_equal(dropped, census_files)      # must be False: the comparator has to be able to see a difference
print("root %s" % ROOT)
print("files selected %d | census files %d | identical sets: %s | negative control (drop one path, must be False): %s"
      % (len(selected), len(census_files), same, not control))
if not same or control:
    raise SystemExit("ABORT the probe is not measuring the census population")

rows = []
blobs = help_blobs = scanned = checked = shape_skipped = 0
by_class = {}


def clause_before(blob, pos):
    """The words between the quote and the last sentence terminator ahead of it.

    SC-22's own rule, turned around: a `.` `:` `;` `!` `?` closes a claim. "…at 15392). Three reflections … read
    "Tower Block A - Reflection 1"" quotes the product's own output, not the Help, because the Help belongs to the
    sentence that already ended. Without this cut every quotation in a Help-facing docstring is treated as the Help's
    words and the gate flags fixture names.
    """
    seg = blob[max(0, pos - 400):pos]
    cut = 0
    for m in re.finditer(r"[.:;!?]\s|\n[ \t]*\n", seg):
        cut = m.end()
    return seg[cut:]


def list_intro(blob, pos):
    """A list-introducing sentence attributes every bullet under it, which is how scenario_repository.py:8 and :13
    promise Help wording without repeating the word on each line. Walk up over bullets and their continuations and
    test the first prose line above them; a bullet line is the base indent, deeper lines continue it."""
    seg = blob[:pos].split(chr(10))
    own = seg[-1]
    if not BULLET.match(own):
        return False
    base = len(own) - len(own.lstrip())
    i = len(seg) - 2
    while i >= 0:
        line = seg[i]
        s = line.strip()
        if not s:
            i -= 1
            continue
        indent = len(line) - len(line.lstrip())
        if indent > base or BULLET.match(line):
            i -= 1
            continue
        return bool(re.search(ATTR_WORD, s))
    return False


def record(rel, start, blob, pos, inner, words, lines, cite_lines, title=False):
    """One quotation: does the sheet print it, and was it offered as the Help's own wording?"""
    global checked
    checked += 1
    present = ck.norm(inner) in joined
    qline = start + blob.count(chr(10), 0, pos)
    near = any(abs(qline - cl) <= 2 for cl in cite_lines)
    attributed = near or bool(ATTR_CLAUSE.search(clause_before(blob, pos))) or list_intro(blob, pos)
    klass = "TITLE-ITALIC" if title else shape(inner)
    if not present or SHOW_ALL:
        rows.append((rel, qline, words, len(inner), present, near, attributed, klass, inner,
                     lines[qline - 1].strip()[:120] if 0 < qline <= len(lines) else ""))

for rel in selected:
    if rel.endswith(".md"):
        continue
    text = ck.read_text(os.path.join(ROOT, rel))
    scanned += 1
    lines = text.split("\n")
    cite_lines = {n for n, line in enumerate(lines, 1) if CITE_RE.search(line)}
    for start, blob in (python_blobs(text) if rel.endswith(".py") else script_blobs(text)):
        blobs += 1
        if not HELP_FACE.search(blob):
            continue
        help_blobs += 1
        for m in QUOTE.finditer(blob):
            inner = m.group(1)
            words = re.findall(r"[A-Za-z][A-Za-z'\u2019-]+", inner)
            if len(words) < 3 or REJECT.search(inner):
                shape_skipped += 1
                continue
            record(rel, start, blob, m.start(), inner, len(words), lines, cite_lines)
        # A Help topic named in italics instead of quotes is the same claim wearing different markup, and the
        # pairing checker never sees it at all: scenario_api.py names *About reflection projects* that way. Only
        # single-star emphasis counts; `**Revision scoping.**` and `**Preview first**` are the author's own bullet
        # labels, and treating them as titles is how a gate drowns in its own false positives.
        flat = re.sub(r"(?m)^\s*\*\s+", "", blob)   # JSDoc prefixes and markdown bullets are not emphasis
        for m in TITLE.finditer(flat):
            inner = m.group(1).strip()
            words = re.findall(r"[A-Za-z][A-Za-z'\u2019-]+", inner)
            if len(words) < 2 or REJECT.search(inner) or not inner[:1].isupper():
                shape_skipped += 1
                continue
            if re.search(r"\d|[.:;,]", inner):
                shape_skipped += 1
                continue
            record(rel, start, flat, m.start(), inner, len(words), lines, cite_lines, title=True)


rows.sort(key=lambda r: (r[0], r[1]))
misses = [r for r in rows if not r[4]]
GATED = ("PROSE", "TITLE-ITALIC", "WRAP-QUOTE")
flags = [r for r in misses if r[7] in GATED and r[6]]
for r in misses:
    by_class[r[7]] = by_class.get(r[7], 0) + 1
print("code files %d | prose blobs %d | Help-facing blobs %d | quotations checked %d | absent from the sheet %d"
      % (scanned, blobs, help_blobs, checked, len(misses)))
print()
for rel, qline, words, chars, present, near, attributed, klass, inner, raw in rows:
    tag = "FLAG" if (not present and klass in GATED and attributed) else ("MISS" if not present else "ok")
    print("%-5s %s:%d | %-12s | offered as the Help's wording: %-3s | cite within 2 lines: %-3s | %d words, %d chars"
          % (tag, rel, qline, klass, "yes" if attributed else "no", "yes" if near else "no", words, chars))
    print("      quote %r" % (inner if len(inner) < 200 else inner[:200] + "..."))
    print("      line  %s" % raw)
print()
print("misses by shape: %s" % "  ".join("%s=%d" % (k, v) for k, v in sorted(by_class.items())))
print("unattributed misses (quoted wording in a Help-facing blob, not offered as the Help's): %d"
      % (len(misses) - len(flags)))
print("FLAGS (quotation attributed to the Help that the sheet does not print): %d" % len(flags))
for r in flags:
    print("  %s:%d  %r" % (r[0], r[1], r[8][:70]))
sys.exit(1 if flags else 0)
