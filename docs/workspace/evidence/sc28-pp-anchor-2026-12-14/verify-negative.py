"""SC-28 negative control: prove the anchor comparator reads real pages instead of agreeing with whatever is written.

A gate that reports 18/18 ANCHOR-AGREE is only worth what its failure mode is worth. So this script plants a wrong
address in place of one honest anchor and asks whether the comparator notices. The planted range is not arbitrary:
`corpus 15720-15800` is 69 lines further into the same sheet, so it passes every structural check (same file, same
`corpus NNNNN-NNNNN` form, resolvable endpoints, endpoints inside a booklet the cite could plausibly mean) and is
wrong only about which printed pages those lines are on. If the comparator still returns ANCHOR-AGREE for that row,
the SC-28 PASS means nothing.

Nothing is edited inside the checkout. The planted side is a scratch copy of the in-scope files under
%LOCALAPPDATA%\cubi-gates\sc28-build\planted-tree, built from the worktree, and the pristine side is rebuilt from
`git archive HEAD` exactly as verify-anchors.py does it. The expected outcome is one row moving to ANCHOR-DISAGREE
and every other row keeping its verdict; anything else - including a planted row that stays AGREE - is reported and
drives the exit code.

Usage: py -3 verify-negative.py <worktree> <out.txt> [base-ref]
Exit: 1 means the control was caught (the good outcome, matching how the run is quoted in the register);
      0 means the comparator accepted a wrong anchor, i.e. the anchoring evidence is void.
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
# Same reason as verify-anchors.py: the pristine side has to be named, not defaulted to HEAD, once the unit is
# committed.
BASE_REF = sys.argv[3] if len(sys.argv) > 3 else "HEAD"
HERE = os.path.dirname(os.path.abspath(__file__))
GATES = os.environ.get("SC28_SCRATCH") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "cubi-gates", "sc28-build")
BASE = os.path.join(GATES, "base-tree")
PLANT = os.path.join(GATES, "planted-tree")
CK_NAME = os.path.join("docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS_REL = "docs/reference/help/engineering-v26/pages.txt"
CITE_PP = re.compile(r"\bp{1,2}\.\s?(\d{1,3})(?:\s?-\s?(?:p{1,2}\.\s?)?(\d{1,3}))?\b")
# the row to corrupt, the honest anchor text it carries, and a wrong range from the same sheet
TARGET_REL = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
HONEST = "corpus 15651-15687"
PLANTED = "corpus 15720-15800"
EXPECT_PAGES = ("26", "27")


def load(root):
    spec = importlib.util.spec_from_file_location("ckn", os.path.join(root, CK_NAME))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def paths_in_scope(root):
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


def rebuild_base():
    HEAD = subprocess.run(["git", "-C", WT, "rev-parse", BASE_REF], capture_output=True, text=True).stdout.strip()
    scope = sorted(set(paths_in_scope(WT) + [CORPUS_REL, CK_NAME.replace(os.sep, "/")]))
    for d in (BASE, PLANT):
        if os.path.isdir(d):
            shutil.rmtree(d)
    os.makedirs(BASE)
    p = subprocess.run(["git", "-C", WT, "archive", "--format=tar", HEAD] + scope, capture_output=True)
    if p.returncode:
        raise SystemExit("ABORT git archive: " + p.stderr.decode("utf-8", "replace")[:300])
    tar = os.path.join(GATES, "planted-base.tar")
    open(tar, "wb").write(p.stdout)
    q = subprocess.run(["tar", "-xf", tar, "-C", BASE], capture_output=True)
    if q.returncode:
        raise SystemExit("ABORT tar extract: " + q.stderr.decode("utf-8", "replace")[:300])
    return HEAD, scope


def build_planted(scope):
    """Same selection, taken from the edited worktree rather than from HEAD, so only the anchor text differs."""
    os.makedirs(PLANT)
    for rel in scope:
        src = os.path.join(WT, rel.replace("/", os.sep))
        if not os.path.isfile(src):
            raise SystemExit("ABORT in-scope file missing from the worktree: %s" % rel)
        dst = os.path.join(PLANT, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)


def scan(root):
    ck = load(root)
    ck.CITE = CITE_PP
    return ck.scan(ck.Corpus(os.path.join(root, CORPUS_REL)), root, "v3")


def ordinal_rows(rows):
    by_ord, seen = {}, {}
    for r in sorted(rows, key=lambda x: (x["rel"], x["line"])):
        k = (r["rel"], r["cited"], r["cited_to"])
        n = seen.get(k, 0)
        seen[k] = n + 1
        by_ord[k + (n,)] = r
    return by_ord


HEAD, scope = rebuild_base()
build_planted(scope)
tgt = os.path.join(PLANT, TARGET_REL.replace("/", os.sep))
text = open(tgt, encoding="utf-8", newline="").read()
n = text.count(HONEST)
if n != 1:
    raise SystemExit("ABORT the honest anchor text appears %d times in %s, expected 1 - the control would not be local"
                     % (n, TARGET_REL))
open(tgt, "w", encoding="utf-8", newline="").write(text.replace(HONEST, PLANTED))

fb, rb, sb = scan(BASE)
fa, ra, sa = scan(WT)
fp, rp, sp = scan(PLANT)
rel_b = sorted(os.path.relpath(x, BASE).replace(os.sep, "/") for x in fb)
rel_p = sorted(os.path.relpath(x, PLANT).replace(os.sep, "/") for x in fp)

OB, OA, OP = ordinal_rows(rb), ordinal_rows(ra), ordinal_rows(rp)
# Two comparisons, and only the second one is the control. base -> honest is the unit's own effect (18 rows move,
# which is what verify-anchors.py certifies). honest -> planted differs by one anchor string and nothing else, so it
# must move exactly one row; if more move, the plant is not local and a DISAGREE there proves nothing about the
# anchor it replaced.
moved = [(k, OB[k]["kind"], OP[k]["kind"]) for k in OB if k in OP and OB[k]["kind"] != OP[k]["kind"]]
local = [(k, OA[k]["kind"], OP[k]["kind"]) for k in OA if k in OP and OA[k]["kind"] != OP[k]["kind"]]

o = []
w = o.append
w("head %s | paths archived %d | planted side %d files copied from the worktree" % (HEAD[:9], len(scope), len(fp)))
w("base   : %d files | %d rows | %d skipped" % (len(fb), len(rb), sb))
w("edited : %d files | %d rows | %d skipped" % (len(fa), len(ra), sa))
w("planted: %d files | %d rows | %d skipped" % (len(fp), len(rp), sp))
w("selection identical (base vs planted): %s" % (rel_b == rel_p))
w("planted in %s: %r -> %r (occurrences replaced: %d)" % (TARGET_REL, HONEST, PLANTED, n))
w("")
w("honest -> planted, rows that changed kind: %d" % len(local))
for k, a0, a1 in sorted(local):
    hits = ", ".join("l%d:p%s/%s" % h for h in (OP[k].get("hits") or []))
    w("  %s:%d pp.%d-%d  %s -> %s | anchor -> %s" % (k[0], OP[k]["line"], k[1], k[2], a0, a1, hits))
w("")
w("base -> planted, rows that changed kind: %d (the unit's 18 anchors plus the one corrupt row)" % len(moved))
w("")
planted_key = next((k for k in OP if k[0] == TARGET_REL and k[1] == 24 and k[2] == 25 and OP[k]["line"] == 3), None)
got = OP[planted_key]["kind"] if planted_key else "MISSING"
pages = tuple(str(h[1]) for h in (OP[planted_key].get("hits") or [])) if planted_key else ()
# everything except the corrupted row must be untouched by the plant
agree_a = sum(1 for k in OA if OA[k]["kind"] == "ANCHOR-AGREE")
agree_p = sum(1 for k in OP if OP[k]["kind"] == "ANCHOR-AGREE")
w("planted row verdict: %s (ANCHOR-DISAGREE means the comparator read the pages, not just the notation)" % got)
w("planted endpoints resolve to printed pages %s of 61, expected %s" % ("/".join(pages) or "-", "/".join(EXPECT_PAGES)))
w("rows moved by the plant alone: %d, expected exactly 1" % len(local))
w("ANCHOR-AGREE over all rows: honest %d -> planted %d, expected a drop of exactly 1" % (agree_a, agree_p))
caught = (got == "ANCHOR-DISAGREE" and pages == EXPECT_PAGES and len(local) == 1 and agree_a - agree_p == 1)
w("")
w("VERDICT %s" % ("CONTROL-CAUGHT" if caught else "COMPARATOR-BLIND"))
w("exit %d (1 = the control was caught, which is the outcome the register quotes)" % (1 if caught else 0))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
sys.exit(1 if caught else 0)
