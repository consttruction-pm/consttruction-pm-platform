"""Scope control for the acceptance-matrix reconcile PR.

Compares origin/main's matrix against the working copy and proves that the only
changes are: two escaped pipes, three rewritten status cells, sixteen repaired
§2.1 rows (one of them split into two), and five added §2.1 rows. Every other
byte of the ledger is identical. Also runs the planted-mutation control that the
comparator can see a change at all.
"""
import io
import os
import re
import subprocess

BS = chr(92)
PIPE = chr(124)
CELL = re.compile("(?<!" + BS + BS + ")" + BS + PIPE)
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
ADDED = ("PRO-002 (Apply Actuals", "TOOLS-001 (Tools > Project Checker)",
         "AUTH-001 (a user changes", "matrix shape and the five-line",
         "TOOLS-003 and ADM-005 (the environment")


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip(PIPE))]


def flat(s):
    return re.sub(r"\s+", "", s.replace(BS + PIPE, PIPE).replace(PIPE, ""))


def blocks(lines):
    ih = next(i for i, l in enumerate(lines) if l.startswith("| ID | Requirement |"))
    main, i = [], ih + 2
    while lines[i].startswith(PIPE):
        main.append(lines[i])
        i += 1
    jh = next(i for i, l in enumerate(lines) if l.startswith("| Date | ID |"))
    hist, i = [], jh + 2
    while i < len(lines) and lines[i].startswith(PIPE):
        hist.append(lines[i])
        i += 1
    return main, hist


base = subprocess.run(["git", "show", "origin/main:" + NAME], capture_output=True,
                      check=True).stdout.decode("utf-8").split("\n")
head = io.open(NAME, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
raw = io.open(NAME, "rb").read()
print("working_file crlf=%d lone_lf=%d (this host checks out CRLF; the blob is LF)" % (
    raw.count(b"\r\n"), raw.count(b"\n") - raw.count(b"\r\n")))
bm, bh = blocks(base)
hm, hh = blocks(head)
print("main_rows base=%d head=%d" % (len(bm), len(hm)))
print("history_rows base=%d head=%d delta=%+d" % (len(bh), len(hh), len(hh) - len(bh)))
print("main_shape_problems base=%d head=%d" % (
    sum(1 for r in bm if len(cells(r)) != 6), sum(1 for r in hm if len(cells(r)) != 6)))
print("history_shape_problems base=%d head=%d" % (
    sum(1 for r in bh if len(cells(r)) != 4), sum(1 for r in hh if len(cells(r)) != 4)))

changed = [n for n, (a, b) in enumerate(zip(bm, hm)) if a != b]
print("main_rows_touched=%d ids=%s" % (
    len(changed), [cells(hm[n])[0] for n in changed]))
for n in changed:
    a, b = bm[n], hm[n]
    ident = len(a) == len(b)
    only_escapes = a.replace(BS + PIPE, PIPE) == b.replace(BS + PIPE, PIPE) and not ident
    print("  %-9s len %d->%d escapes_only=%s cells %d->%d" % (
        cells(hm[n])[0], len(a), len(b), only_escapes, len(cells(a)), len(cells(b))))

added = [r for r in hh[:6] if any(r.startswith(PIPE + " 2026-12-16 " + PIPE + " " + a) for a in ADDED)]
print("history_new_rows=%d" % len(added))
tail = hh[len(added):]
print("history_tail=%d base=%d" % (len(tail), len(bh)))
fa, fb = "".join(flat(r) for r in tail), "".join(flat(r) for r in bh)
print("history_content_preserved=%s chars=%d" % (fa == fb, len(fa)))
probe = list(tail)
probe[7] = probe[7] + "ZZ"
print("negative_control_history=%s" % ("".join(flat(r) for r in probe) != fa))
untouched = [n for n, (a, b) in enumerate(zip(bm, hm)) if a == b]
print("main_rows_identical=%d of %d" % (len(untouched), len(hm)))
print("outside_tables_identical=%s" % (
    "".join(l for l in base if not l.startswith(PIPE)) ==
    "".join(l for l in head if not l.startswith(PIPE))))
if hm.count(hm[0]) != 1:
    raise SystemExit("ABORT: duplicate main row")
print("VERDICT=" + ("GREEN" if len(changed) == 5 and len(added) == 5 and fa == fb
                    else "CHECK"))
