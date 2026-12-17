"""Additive-only scope control for the evidence-bundle appendix unit (line 3, 2026-12-16).

`ledger-matrix-scope.py` in the reconcile bundle cannot certify a later PR: its expectations are
hard-coded to PR #2492's own five rows, which is why it reports CHECK against this tree
(`ledger-scope-drift.txt`). This tool asks the narrower question that belongs to this change - is the
matrix edit an insertion and nothing else?

  1. the requirement table is byte-identical between `origin/main` and the working copy;
  2. the history table is the base table with exactly one row inserted at the top;
  3. the appendix block in the file is the emitted output of `ledger-bundle-map.py --emit`, byte for
     byte, so the table is instrument output rather than prose written by hand;
  4. the edit arrives as two insertion runs and zero deleted or replaced lines, counted from the diff
     opcodes instead of assumed;
  5. the inserted text is free of Arabic, CJK and Arabic-Indic digit codepoints;
  6. five planted mutations - retoken a requirement cell, delete a history row, reword an appendix
     cell, rename the section 3 anchor, insert a Persian word - are each caught.

Mutations run against in-memory copies, so the file is never at risk. Read-only apart from the
transcript named as the first argument.

  py -3 ledger-map-scope.py ledger-map-scope.txt
"""
import difflib
import hashlib
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.abspath(
    os.path.join(HERE, *[os.pardir] * 4))
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
EMIT = os.path.join(HERE, "bundle-appendix.md")
SEC3 = "## 3. Window completion checklist"
SEC22 = "### 2.2 Evidence bundles on `main` that no requirement row named"
NEW_ROW_OPEN = "| 2026-12-16 | evidence-bundle traceability"
APP_HDR = "| Evidence bundle |"
PIPE = chr(124)
BS = chr(92)
CELL = re.compile("(?<!" + BS + BS + ")" + BS + PIPE)
SCRIPT = re.compile(u"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\u3000-\u303f\u4e00-\u9fff\ufffb-\uffff]")
INDIC = re.compile(u"[\u0660-\u0669\u06f0-\u06f9]")
EXPECT_RUNS = 2


class Tee:
    def __init__(self, fh, stream):
        self.fh, self.stream = fh, stream

    def write(self, s):
        self.fh.write(s)
        self.stream.write(s)

    def flush(self):
        self.fh.flush()
        self.stream.flush()


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip(PIPE))]


def tables(lines):
    """Requirement rows, history rows, and the index of the section 3 anchor."""
    ri = next(i for i, l in enumerate(lines) if l.startswith("| ID | Requirement |"))
    req, i = [], ri + 2
    while i < len(lines) and lines[i].startswith(PIPE):
        req.append(lines[i])
        i += 1
    hi = next(i for i, l in enumerate(lines) if l.startswith("| Date | ID |"))
    hist, i = [], hi + 2
    while i < len(lines) and lines[i].startswith(PIPE):
        hist.append(lines[i])
        i += 1
    a3 = next((i for i, l in enumerate(lines) if l.strip() == SEC3), -1)
    return req, hist, a3


def appendix_block(lines):
    """The emitted table as it stands in the file: header through last pipe row of that run."""
    try:
        h = next(i for i, l in enumerate(lines) if l.startswith(APP_HDR))
    except StopIteration:
        return []
    out, i = [lines[h]], h + 1
    while i < len(lines) and lines[i].startswith(PIPE):
        out.append(lines[i])
        i += 1
    return out


def insertion_runs(base, head):
    """(count, opening line) per non-equal diff opcode, tagged."""
    sm = difflib.SequenceMatcher(None, base, head, autojunk=False)
    runs, other = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "insert":
            runs.append((j2 - j1, head[j1]))
        else:
            other.append((tag, i2 - i1, j2 - j1))
    return runs, other, [l for tag, i1, i2, j1, j2 in sm.get_opcodes()
                         if tag != "equal" for l in head[j1:j2]]


def classify(base, head, emitted):
    """Every invariant in one place, so each control below tests the real judgement."""
    problems = []
    rb, hb, a3b = tables(base)
    rh, hh, a3h = tables(head)
    if "\n".join(rb) != "\n".join(rh) or len(rb) != len(rh):
        problems.append("requirement table changed (%d -> %d rows)" % (len(rb), len(rh)))
    if not hh or not hh[0].startswith(NEW_ROW_OPEN):
        problems.append("history row 1 is not this unit's row")
    if hh[1:] != hb:
        problems.append("history tail is not the base table verbatim")
    block = appendix_block(head)
    if [l.rstrip() for l in block] != [l.rstrip() for l in emitted]:
        problems.append("appendix block differs from the emitted table (%d vs %d lines)"
                        % (len(block), len(emitted)))
    bad = [len(cells(l)) for l in block if len(cells(l)) != 6]
    if bad:
        problems.append("appendix cells not 6 in %d rows" % len(bad))
    if sum(1 for l in base if l.startswith(SEC22)) != 0:
        problems.append("section 2.2 already existed on the base")
    if sum(1 for l in head if l.startswith(SEC22)) != 1:
        problems.append("section 2.2 heading is not unique")
    if a3h < 0:
        problems.append("section 3 anchor missing")
    runs, other, added = insertion_runs(base, head)
    if other:
        problems.append("%d deleted or replaced diff regions" % len(other))
    if len(runs) != EXPECT_RUNS:
        problems.append("%d insertion runs, expected %d" % (len(runs), EXPECT_RUNS))
    if any(SCRIPT.search(l) or INDIC.search(l) for l in added):
        problems.append("inserted text carries Arabic, CJK or Arabic-Indic codepoints")
    info = {"req_rows": len(rh), "hist_base": len(hb), "hist_head": len(hh),
            "runs": runs, "inserted": sum(r[0] for r in runs),
            "deletes": len(other), "appendix": len(block) - 2, "added_lines": len(added)}
    return problems, info


def main():
    out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "ledger-map-scope.txt"
    fh = io.open(out, "w", encoding="utf-8", newline="\n")
    sys.stdout = Tee(fh, sys.__stdout__)
    sha = subprocess.run(["git", "rev-parse", "--short", "origin/main"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    print("base_ref=origin/main@%s" % sha)
    base = subprocess.run(["git", "show", "origin/main:" + NAME], cwd=ROOT,
                          capture_output=True, check=True).stdout.decode("utf-8").split("\n")
    raw = io.open(os.path.join(ROOT, NAME), "rb").read()
    print("working_file crlf=%d lone_lf=%d (this host checks out CRLF; the blob is LF)" % (
        raw.count(b"\r\n"), raw.count(b"\n") - raw.count(b"\r\n")))
    head = raw.decode("utf-8").replace("\r\n", "\n").split("\n")
    emitted = io.open(EMIT, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    emitted = [l for l in emitted if l.strip()]
    print("matrix_lines base=%d head=%d" % (len(base), len(head)))
    print("section_2_2_headings base=%d head=%d" % (
        sum(1 for l in base if l.startswith(SEC22)), sum(1 for l in head if l.startswith(SEC22))))
    print("section_3_anchor_line head=%s" % ([i + 1 for i, l in enumerate(head) if l.strip() == SEC3]))

    problems, info = classify(base, head, emitted)
    print("requirement_rows=%d" % info["req_rows"])
    print("history_rows base=%d head=%d delta=%+d" % (info["hist_base"], info["hist_head"],
          info["hist_head"] - info["hist_base"]))
    print("appendix_data_rows=%d (matches emitted=%s)" % (info["appendix"], info["appendix"] == len(emitted) - 2))
    print("insertion_runs=%d lines=%d  %s" % (len(info["runs"]), info["inserted"],
          "; ".join("%d opening %r" % (n, f[:44]) for n, f in info["runs"])))
    print("deleted_or_replace_regions=%d" % info["deletes"])
    print("git_numstat=%s" % (subprocess.run(["git", "diff", "--numstat", "origin/main", "--", NAME],
          cwd=ROOT, capture_output=True, text=True).stdout.strip() or "(clean)"))

    print()
    print("negative controls (each mutation must be caught by classify)")

    def retoken(L):
        i = next(k for k, l in enumerate(L) if l.startswith("| ID | Requirement |")) + 2
        end = i
        while end < len(L) and L[end].startswith(PIPE):
            end += 1
        for k in range(i, end):
            cs = cells(L[k])
            for n, c in enumerate(cs):
                if c.split(" ")[0] in ("WIRED_WRITE", "WIRED_READ", "SHELL_ONLY", "NOT_AUDITED"):
                    cs[n] = "VERIFIED"
                    L[k] = PIPE + " " + " | ".join(cs) + " " + PIPE
                    return
        raise AssertionError("no status cell found in the requirement table")

    def drop_hist(L):
        h = next(k for k, l in enumerate(L) if l.startswith("| Date | ID |"))
        del L[h + 3]

    def reword_appendix(L):
        a = next(k for k, l in enumerate(L) if l.startswith(PIPE + " `"))
        L[a] = L[a].replace("landing commit subject", "landing commit title", 1)
        if L[a] == head[a]:
            L[a] = L[a][:24] + "MUTATED"

    def drop_anchor(L):
        k = next(i for i, l in enumerate(L) if l.strip() == SEC3)
        L[k] = SEC3 + " (renamed)"

    def insert_persian(L):
        k = next(i for i, l in enumerate(L) if l.startswith(SEC22))
        L[k + 1] = L[k + 1] + u" \u0645\u0627\u0645\u0644"

    caught = 0
    for label, mut in (("retoken a requirement cell", retoken),
                       ("delete a history row", drop_hist),
                       ("reword an appendix cell", reword_appendix),
                       ("rename the section 3 anchor", drop_anchor),
                       ("insert a Persian word", insert_persian)):
        m = list(head)
        mut(m)
        p, _ = classify(base, m, emitted)
        caught += 1 if p else 0
        print("  %-28s caught=%s  %s" % (label, bool(p), ("; ".join(p)[:90] or "MISSED")))
    print("negative_controls_caught=%d of 5" % caught)
    again = io.open(os.path.join(ROOT, NAME), "rb").read()
    print("matrix_untouched_by_controls=%s sha256=%s" % (
        again == raw, hashlib.sha256(again).hexdigest()[:12]))
    b_ar = sum(1 for l in base if SCRIPT.search(l) or INDIC.search(l))
    h_ar = sum(1 for l in head if SCRIPT.search(l) or INDIC.search(l))
    i_ar = sum(1 for l in insertion_runs(base, head)[2] if SCRIPT.search(l) or INDIC.search(l))
    print("arabic_or_cjk_lines base=%d head=%d newly_added=%d (the %d already on main are other units' "
          "quoted Persian UI strings, untouched here)" % (b_ar, h_ar, i_ar, b_ar))
    print("problems=%s" % ("; ".join(problems) if problems else "none"))
    ok = not problems and caught == 5
    print("VERDICT=" + ("GREEN" if ok else "RED"))
    fh.flush()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
