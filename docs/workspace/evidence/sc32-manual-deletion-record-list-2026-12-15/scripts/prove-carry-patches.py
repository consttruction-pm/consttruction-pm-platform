"""Prove what the #2480 carry did to the unit's own delta, path by path, with a live control.

Two delta pairs are compared:
  unit's own    ad586ae9a..9fea6cdaf   (SC-32 before main was carried in)
  on the head   origin/main..HEAD      (SC-32 after the carry commit)

For every path the unit touched, the literal patch text is hashed. Where the two hashes differ the script does not
shrug: it re-compares the edits with `git patch-id --stable`, which ignores hunk offsets and context, so a difference
that is only main's content arriving underneath the edit is separated from a difference in the edit itself.

Controls, because "28 of 29 identical" is the kind of line a broken comparator prints:
  * a planted extra line inside the unit's own patch must change its patch-id;
  * the run must find at least one differing path (main and the unit's base are known to differ on the probe),
    otherwise the comparison measured nothing.

Run: python prove-carry-patches.py [ROOT]
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq\wt-2480")
A_BASE, A_HEAD = "ad586ae9a", "9fea6cdaf"
B_BASE, B_HEAD = "origin/main", "HEAD"
# These four named refs replace the literals the first carry left in the tail lines. A carry proof that reports
# "main's content" from a hardcoded branch head is describing the wrong tree, and the numbers still look plausible.
CARRY1_MERGE = "d6ab651dda"   # main (9befc3418) carried into the branch the first time
CARRY2_MERGE = "6e9c762d0"    # main (fa6d97304) carried into the branch the second time
PREV_MAIN = "9befc3418"       # main when the first carry was taken


def git(*args: str, stdin: bytes | None = None) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, input=stdin)
    if r.returncode != 0:
        return ""
    return r.stdout.decode("utf-8", "replace").strip()


def patch(a: str, b: str, p: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT), "diff", "--no-color", a, b, "--", p], capture_output=True)
    return r.stdout.decode("utf-8", "replace")


def patch_id(text: str) -> str:
    out = git("patch-id", "--stable", stdin=text.encode("utf-8"))
    return out.split()[0][:12] if out else ""


def names(a: str, b: str) -> list[str]:
    return sorted(x for x in git("diff", "--name-only", a, b).splitlines() if x)


A, B = names(A_BASE, A_HEAD), names(B_BASE, B_HEAD)
only_b, only_a = sorted(set(B) - set(A)), sorted(set(A) - set(B))
print("paths, unit's own delta:", len(A), "| delta against current main:", len(B))
print("added by the repair commits on top of the carry:", len(only_b))
for p in only_b:
    print("   +", p)
print("lost across the carry:", len(only_a))
for p in only_a:
    print("   -", p)

identical, differing = [], []
for p in sorted(set(A) & set(B)):
    x, y = patch(A_BASE, A_HEAD, p), patch(B_BASE, B_HEAD, p)
    hx, hy = hashlib.sha256(x.encode("utf-8")).hexdigest()[:12], hashlib.sha256(y.encode("utf-8")).hexdigest()[:12]
    (identical if hx == hy else differing).append((p, hx, hy, patch_id(x), patch_id(y)))

print("patch text identical for both deltas:", len(identical), "of", len(set(A) & set(B)))
for p, hx, hy, ix, iy in differing:
    print("   DIFFERS", p, hx, "->", hy, "| patch-id", ix, "->", iy, "= edit survived" if ix == iy else "= EDIT CHANGED")

# Control 1: the comparator must notice a mutation inside the unit's own patch.
if differing:
    p = differing[0][0]
else:
    p = next((x for x in A if x.endswith(".py")), A[0])
base_patch = patch(A_BASE, A_HEAD, p)
mutated = base_patch.replace(r"\ No newline at end of file", "", 1)
lines = mutated.splitlines(keepends=True)
# Insert an extra added line inside the first hunk so it is part of the edit, not trailing noise.
for i, ln in enumerate(lines):
    if ln.startswith("@@"):
        j = i + 1
        while j < len(lines) and not lines[j].startswith(("+", "-")):
            j += 1
        lines.insert(j, "+    # planted control line\n")
        break
pid_clean, pid_mut = patch_id(base_patch), patch_id("".join(lines))
print("control: planted line changes the patch-id:", pid_clean, "->", pid_mut, pid_clean != pid_mut)

# Control 2: the differing path must really be a path where main's content entered, not an unexplained drift.
probe = "apps/web/e2e/projects-scenario-e2e.mjs"
if probe in [d[0] for d in differing]:
    merged_content = patch(B_BASE, B_HEAD, probe)
    unit_content = patch(A_BASE, A_HEAD, probe)
    added_unit = [l for l in unit_content.splitlines() if l.startswith("+") and not l.startswith("+++")]
    present = sum(1 for l in added_unit if l in merged_content.splitlines())
    print("control: the unit's own probe additions still present against main:", present, "of", len(added_unit))
    moved_in = sum(1 for l in patch(A_HEAD, B_HEAD, probe).splitlines() if l.startswith("+") and not l.startswith("+++"))
    print("   lines main brought into the probe at this head:", moved_in)

# Control 3 / attribution: a comparator that finds no difference measured nothing, and a difference it cannot
# explain is a defect. Two legitimate reasons exist on this branch: main's content arrived underneath the edit
# (patch-id survives), or this unit deliberately edited the file again in the repair commits on top of the carry.
repair = set(names(A_HEAD, B_HEAD))
explained = []
for p, _hx, _hy, ix, iy in differing:
    if ix and ix == iy:
        explained.append((p, "main arrived underneath the edit; the edit itself is unchanged"))
    elif p in repair:
        explained.append((p, "repaired by this unit after the carry: " + git("diff", "--shortstat", A_HEAD, B_HEAD, "--", p)))
    else:
        explained.append((p, "UNEXPLAINED"))
for p, why in explained:
    print("   attribution", p, "->", why)
saw_difference = bool(differing) and all("UNEXPLAINED" not in w for _p, w in explained)
print("control: the comparison was not vacuous, and every difference is attributed:", saw_difference)

ok = (not only_a and len(identical) + len(differing) == len(set(A) & set(B)) and pid_clean != pid_mut
      and saw_difference)
print("files changed, ins, del (unit's own):", git("diff", "--shortstat", A_BASE, A_HEAD))
print("files changed, ins, del (against main):", git("diff", "--shortstat", B_BASE, B_HEAD))
print("measured carry:", CARRY2_MERGE, "(main", PREV_MAIN, "->", git("rev-parse", "--short", B_BASE) + ")",
      "| branch tip compared:", git("rev-parse", "--short", B_HEAD))
print("main's new content for this carry:", git("diff", "--shortstat", PREV_MAIN, B_BASE))
mlist = git("log", "--oneline", "%s..%s" % (PREV_MAIN, B_BASE)).splitlines()
print("commits main has beyond the previous carry's main:", len(mlist))
for l in mlist:
    print("   main:", l[:120])
print("this unit's own work after authoring (repairs + carries):", git("diff", "--shortstat", A_HEAD, B_HEAD))
print("commits on top of the second carry:", len(git("rev-list", "%s..%s" % (CARRY2_MERGE, B_HEAD)).splitlines()) if CARRY2_MERGE else 0)
print("VERDICT:", "CARRY PROVEN" if ok else "CARRY RED")
sys.exit(0 if ok else 1)
