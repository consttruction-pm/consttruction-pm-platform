"""SC-28 verification: did the anchors actually move the 19 rows, and did nothing else move?

The checker walks files from a root directory, so "before" and "after" have to be two roots with the *same*
selection — not one scan compared to a remembered count. The pristine side is therefore rebuilt from git blobs
(`git archive HEAD`) for exactly the paths the checker's own `SUBS`/name rule selects, and both trees are scanned
by the same imported `scan()` with the same widened pattern. Three things must hold:

1. every Engineering row among the 19 newly-reached sites ends as ANCHOR-AGREE (the unit's purpose),
2. no row that the widened rule already judged on the base tree changes kind (the anchors must not re-decide
   someone else's evidence), and
3. the row population is unchanged, because an anchor that accidentally writes a new `p.N` token adds a cite row.

Rows are matched by (file, cited range, occurrence order), not by line number: several anchors were added by
rewrapping a comment, which shifts the lines below it, and a line-number key would report that as a removed cite
plus an added one. The ordinal is stable because an edit that adds no new cite cannot reorder the others.

Usage: py -3 verify-anchors.py <worktree> <out.txt> [base-ref]
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

WT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
# The pristine side is a ref, not "HEAD", because after this unit is committed HEAD carries the
# anchors too and the deltas would collapse to zero. The recorded run compares against 1cbb18702.
BASE_REF = sys.argv[3] if len(sys.argv) > 3 else "HEAD"
# Scratch lives outside the checkout on purpose: this script materialises a second tree to scan, and an
# untracked directory inside a worktree is not a deliverable. The inventory it reads sits next to the script.
HERE = os.path.dirname(os.path.abspath(__file__))
GATES = os.environ.get("SC28_SCRATCH") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "cubi-gates", "sc28-build")
BASE = os.path.join(GATES, "base-tree")
os.makedirs(GATES, exist_ok=True)
CK_NAME = os.path.join("docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS_REL = "docs/reference/help/engineering-v26/pages.txt"
CITE_PP = re.compile(r"\bp{1,2}\.\s?(\d{1,3})(?:\s?-\s?(?:p{1,2}\.\s?)?(\d{1,3}))?\b")
ADMIN = "tests/e2e_baseline_inactivation_witness.py"


def load(root):
    spec = importlib.util.spec_from_file_location("ck", os.path.join(root, CK_NAME))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def paths_in_scope(root):
    """Ask the committed module which files its own walk would take, so the archive matches the selection exactly."""
    ck = load(root)
    keep = []
    for sub in ck.SUBS:
        d = os.path.join(root, sub)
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
                keep.append(os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/"))
    return keep


HEAD = subprocess.run(["git", "-C", WT, "rev-parse", BASE_REF], capture_output=True, text=True).stdout.strip()
scope = sorted(set(paths_in_scope(WT) + [CORPUS_REL, CK_NAME.replace(os.sep, "/")]))
if os.path.isdir(BASE):
    shutil.rmtree(BASE)
os.makedirs(BASE)
p = subprocess.run(["git", "-C", WT, "archive", "--format=tar", HEAD] + scope, capture_output=True)
if p.returncode:
    raise SystemExit("ABORT git archive: " + p.stderr.decode("utf-8", "replace")[:300])
tar = os.path.join(GATES, "base-tree.tar")
open(tar, "wb").write(p.stdout)
q = subprocess.run(["tar", "-xf", tar, "-C", BASE], capture_output=True)
if q.returncode:
    raise SystemExit("ABORT tar extract: " + q.stderr.decode("utf-8", "replace")[:300])

o = []
w = o.append
w("head: %s | paths archived: %d | files landed: %d"
  % (HEAD[:9], len(scope), sum(len(f) for _, _, f in os.walk(BASE))))


def scan(root):
    ck = load(root)
    ck.CITE = CITE_PP
    return ck.scan(ck.Corpus(os.path.join(root, CORPUS_REL)), root, "v3")


fb, rb, sb = scan(BASE)
fa, ra, sa = scan(WT)
rel_a = sorted(os.path.relpath(x, WT).replace(os.sep, "/") for x in fa)
rel_b = sorted(os.path.relpath(x, BASE).replace(os.sep, "/") for x in fb)
w("base tree   : %d files | %d rows | %d skipped" % (len(fb), len(rb), sb))
w("edited tree : %d files | %d rows | %d skipped" % (len(fa), len(ra), sa))
w("selection identical: %s" % (rel_a == rel_b))
w("")


def ordinal_rows(rows):
    """(rel, cited, cited_to, nth-occurrence) -> row, plus the position index the tracked sites key into."""
    by_ord, by_pos = {}, {}
    seen = {}
    for r in sorted(rows, key=lambda x: (x["rel"], x["line"])):
        k = (r["rel"], r["cited"], r["cited_to"])
        n = seen.get(k, 0)
        seen[k] = n + 1
        ok = k + (n,)
        by_ord[ok] = r
        by_pos.setdefault((r["rel"], r["line"], r["cited"], r["cited_to"]), []).append(ok)
    return by_ord, by_pos


KB, POS_B = ordinal_rows(rb)
KA, _ = ordinal_rows(ra)
added = sorted(set(KA) - set(KB))
removed = sorted(set(KB) - set(KA))
w("rows added by the edits: %d %s" % (len(added), [a[:4] for a in added[:6]]))
w("rows removed by the edits: %d %s" % (len(removed), [a[:4] for a in removed[:6]]))
w("")

sites = []
inv = next(x for x in (os.path.join(HERE, "inventory-pp-sites.out"),
                     os.path.join(GATES, "inventory-pp-sites.out")) if os.path.isfile(x))
for l in open(inv, encoding="utf-8").read().split("newly reached ---")[-1].splitlines():
    m = re.match(r"\s+(\S+?):(\d+) cites pp\.(\d+)-(\d+) -> (\S+)", l)
    if m:
        sites.append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)))
eng = [s for s in sites if s[0] != ADMIN]
oth = [s for s in sites if s[0] == ADMIN]
w("tracked sites from the inventory: %d  (engineering %d, other booklet %d)" % (len(sites), len(eng), len(oth)))
w("")
w("=== per-site verdict, base -> edited")
ok = bad = 0
tracked_ords = set()
for rel, ln, a, b, kind0 in sites:
    ords = POS_B.get((rel, ln, a, b)) or []
    if len(ords) != 1:
        w("  %-52s:%-5d pp.%d-%d  UNMATCHED (%d base rows at that position)" % (rel, ln, a, b, len(ords)))
        bad += 1
        continue
    ordk = ords[0]
    tracked_ords.add(ordk)
    r1 = KA.get(ordk)
    got = r1["kind"] if r1 else "MISSING"
    note = " | anchor -> %s" % ", ".join("l%d:p%s/%s" % h for h in (r1.get("hits") or [])) if r1 and r1.get("hits") else ""
    shift = "  [line %d]" % r1["line"] if r1 and r1["line"] != ln else ""
    if rel == ADMIN:
        # disposition: the other booklet's cite stays unadjudicated by this sheet rather than borrowing Engineering lines
        w("  %-52s:%-5d pp.%d-%d  %-14s -> %-14s [G57530-01: must stay %s]" % (rel, ln, a, b, kind0, got, kind0))
        if got == kind0:
            ok += 1
        else:
            bad += 1
        continue
    w("  %-52s:%-5d pp.%d-%d  %-14s -> %-14s%s%s" % (rel, ln, a, b, kind0, got, note, shift))
    if got == "ANCHOR-AGREE":
        ok += 1
    else:
        bad += 1
w("")
w("sites at their required verdict: %d | not: %d" % (ok, bad))
w("")

changed = [(k, KB[k]["kind"], KA[k]["kind"]) for k in KB if k in KA and KB[k]["kind"] != KA[k]["kind"]]
w("rows whose kind changed: %d" % len(changed))
for k, a0, a1 in sorted(changed):
    w("  %s:%d pp.%d-%d  %s -> %s%s" % (k[0], KB[k]["line"], k[1], k[2], a0, a1,
                                         "" if k in tracked_ords else "   <-- OUTSIDE TRACKED SET"))
strays = [c for c in changed if c[0] not in tracked_ords]
w("changed rows outside the tracked sites: %d" % len(strays))
w("")

# The same comparison under the pattern the checkout actually ships. Rewrapping a comment moves the lines around
# it, and pairing windows are ±2/±4 lines, so an anchor added for a plural cite could in principle re-decide a
# neighbouring singular cite. That must be measured, not assumed.
ck_b2 = load(BASE)
fb2, rb2, sk2 = ck_b2.scan(ck_b2.Corpus(os.path.join(BASE, CORPUS_REL)), BASE, "v3")
ck_a2 = load(WT)
fa2, ra2, sk2a = ck_a2.scan(ck_a2.Corpus(os.path.join(WT, CORPUS_REL)), WT, "v3")
OB, _ = ordinal_rows(rb2)
OA, _ = ordinal_rows(ra2)
sh_changed = [(k, OB[k]["kind"], OA[k]["kind"]) for k in OB if k in OA and OB[k]["kind"] != OA[k]["kind"]]
w("shipped (singular) rule: base %d rows | edited %d rows | rows only one side reaches %d/%d | kind changes %d"
  % (len(rb2), len(ra2), len(set(OA) - set(OB)), len(set(OB) - set(OA)), len(sh_changed)))
for k, a0, a1 in sorted(sh_changed)[:10]:
    w("  %s:%d p.%d-%d %s -> %s" % (k[0], OB[k]["line"], k[1], k[2], a0, a1))
w("")


def blind(rows, code_only):
    from collections import Counter
    sel = [r for r in rows if (not r["rel"].endswith(".md")) or not code_only]
    t = Counter(r["kind"] for r in sel)
    return t, t["NO-QUOTE"] + t["NOT-IN-CORPUS"], len(sel)


for label, rows_b, rows_a in (("widened rule", rb, ra), ("shipped rule", rb2, ra2)):
    for scope, code_only in (("all rows", False), ("code rows only", True)):
        tb, nb, tot_b = blind(rows_b, code_only)
        ta, na, tot_a = blind(rows_a, code_only)
        w("%s, %s: rows %d -> %d | blind (NO-QUOTE+NOT-IN-CORPUS) %d -> %d | ANCHOR-AGREE %d -> %d"
          % (label, scope, tot_b, tot_a, nb, na, tb["ANCHOR-AGREE"], ta["ANCHOR-AGREE"]))
w("")
need = len(eng)  # every engineering site must be ANCHOR-AGREE
verdict = "PASS" if (bad == 0 and ok == len(sites) and not strays and not added and not removed
                     and not sh_changed) else "REVIEW"
w("checks: engineering anchors AGREE %d/%d | all sites as required %d/%d | strays %d | population drift +%d/-%d"
  " | shipped-rule kind changes %d"
  % (ok - len(oth), need, ok, len(sites), len(strays), len(added), len(removed), len(sh_changed)))
w("VERDICT %s" % verdict)
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
sys.exit(0 if verdict == "PASS" else 1)
