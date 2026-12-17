#!/usr/bin/env python3
"""SC-25 census: attribute every checker-row change between the base tree and the patched one.

Two roots, one checker, one corpus:

  base    = the commit this branch was cut from (25f96e7ee), checked out detached
  patched = this working tree, after the four page corrections and the corpus bands

Code files are keyed by (rel, line, cited, cited_to, occurrence) because every SC-25 edit there replaced text
line-for-line (git diff shows equal insertion and deletion counts per file), so a moved verdict is a real change
of evidence, not a renumbering. The audit log is prose: SC-25's five paragraph rewrites changed its line count, so
those rows are compared as a multiset of (rel, cited, cited_to, kind) with the line dropped, which attributes the
kind changes without pretending the line numbers are stable. Both sections print the rows they counted, so the
attribution can be checked against the diff by hand.

Usage: py -3 census-sc25.py [base_root]
"""
import collections
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
PATCHED = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
BASE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(
    os.environ.get("LOCALAPPDATA", ""), "cubi-gates", "sc25-base")
CHECKER = os.path.join(PATCHED, "docs", "workspace", "evidence",
                       "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS_REL = os.path.join("docs", "reference", "help", "engineering-v26", "pages.txt")
CODE = (".py", ".ts", ".tsx", ".mjs")

spec = importlib.util.spec_from_file_location("enumerate_cites3_census", CHECKER)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)


def scan(root):
    corpus = os.path.join(root, CORPUS_REL)
    if not os.path.isfile(corpus):
        raise SystemExit("ABORT no corpus under %s" % root)
    files, rows, skipped = ck.scan(ck.Corpus(corpus), root, "v3")
    return rows, skipped, len(files)


def src_line(root, rel, line):
    try:
        return ck.read_text(os.path.join(root, rel)).split(chr(10))[line - 1].strip()
    except Exception:
        return "?"


base_rows, base_skip, base_files = scan(BASE)
pat_rows, pat_skip, pat_files = scan(PATCHED)
print("base    %s | files %d | rows %d | skipped %d" % (BASE, base_files, len(base_rows), base_skip))
print("patched %s | files %d | rows %d | skipped %d" % (PATCHED, pat_files, len(pat_rows), pat_skip))
print()


def keyed(rows):
    seen, out = {}, {}
    for r in rows:
        k = (r["rel"], r["line"], r["cited"], r["cited_to"])
        n = seen.get(k, 0)
        seen[k] = n + 1
        out[k + (n,)] = r
    return out


def show(kind_counts):
    return "  ".join("%s=%d" % (k, v) for k, v in sorted(kind_counts.items()))


for label, code_only in (("all files", False), ("code files", True)):
    b = collections.Counter((r["kind"] for r in base_rows if not code_only or r["rel"].endswith(CODE)))
    p = collections.Counter((r["kind"] for r in pat_rows if not code_only or r["rel"].endswith(CODE)))
    keys = sorted(set(b) | set(p))
    print("=== tally, %s ===" % label)
    print("  base    " + show(b))
    print("  patched " + show(p))
    print("  delta   " + "  ".join("%s=%+d" % (k, p[k] - b[k]) for k in keys if p[k] != b[k]))
    print()

print("=== A. code-file rows that changed verdict (line-keyed, both trees agree on line numbers) ===")
bk = {k: r for k, r in keyed(base_rows).items() if k[0].endswith(CODE)}
pk = {k: r for k, r in keyed(pat_rows).items() if k[0].endswith(CODE)}
moved = []
for k in sorted(set(bk) & set(pk)):
    if bk[k]["kind"] != pk[k]["kind"]:
        moved.append((k, bk[k]["kind"], pk[k]["kind"]))
gone = [k for k in sorted(set(bk) - set(pk))]
new = [k for k in sorted(set(pk) - set(bk))]
for k, a, b in moved:
    print("%-14s -> %-14s %s:%d cites p.%d-%d" % (a, b, k[0], k[1], k[2], k[3]))
    print("      base    %s" % src_line(BASE, k[0], k[1])[:150])
    print("      patched %s" % src_line(PATCHED, k[0], k[1])[:150])
for k in gone:
    print("REMOVED        %s:%d cites p.%d-%d | %s" % (k[0], k[1], k[2], k[3], bk[k]["kind"]))
for k in new:
    print("ADDED          %s:%d cites p.%d-%d | %s" % (k[0], k[1], k[2], k[3], pk[k]["kind"]))
print("code rows changed=%d removed=%d added=%d (of %d base / %d patched code rows)"
      % (len(moved), len(gone), len(new), len(bk), len(pk)))
print()

print("=== B. audit-log rows that changed verdict (multiset, line dropped) ===")


def multiset(rows):
    return collections.Counter((r["rel"], r["cited"], r["cited_to"], r["kind"]) for r in rows
                               if not r["rel"].endswith(CODE))


bm, pm = multiset(base_rows), multiset(pat_rows)
for key in sorted(set(bm) | set(pm)):
    d = pm[key] - bm[key]
    if d:
        print("%+d  %s cites p.%d-%d  %s" % (d, key[0].split("/")[-1], key[1], key[2], key[3]))
print("prose rows: base %d | patched %d | delta %+d" % (sum(bm.values()), sum(pm.values()),
                                                        sum(pm.values()) - sum(bm.values())))
print()

print("=== C. the rows the checker convicts, per tree ===")
for label, rows in (("base", base_rows), ("patched", pat_rows)):
    bad = [r for r in rows if r["kind"] in ("DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "AMBIGUOUS")]
    per = collections.Counter(r["rel"] for r in bad)
    print("%-8s convicting rows %d | %s" % (label, len(bad), "  ".join("%s=%d" % kv for kv in per.most_common())))
    for r in bad:
        print("         %-15s %s:%d cites p.%d | %s" % (r["kind"], r["rel"], r["line"], r["cited"], ck.show(r["phrase"])))
sys.exit(0)
