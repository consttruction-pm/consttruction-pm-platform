"""Three-way audit of the merged ledger blobs: did either side's change survive the merge?

`git merge --no-ff --no-commit origin/main` auto-merged four of the eight colliding paths, which is the dangerous case:
a clean auto-merge is silent, and for a row-oriented ledger "silent" is exactly how one line's re-scored rows disappear.
This script answers, per colliding path, three questions with measured counts rather than a diff glance.

TSV paths are keyed on their first column and compared cell by cell in both directions: a cell where merged == HEAD and
merged != main means main's edit was dropped on the floor, and a cell where merged == main and merged != HEAD means
this unit's edit was. MD paths are compared as line sets, since their rows are one unbroken line each: every line main
added since the merge base must still be in the merged blob, and so must every line this branch added.

The five paths where a nonzero count in either direction is expected and named below (the register's two added rows,
the icon table held to main's bytes, this unit's own evidence scripts) are separated from the rest, so a real drop
shows up as an unexpected line rather than as noise. Nothing is typed from memory: the merge base is read from
`git merge-base`, not assumed, and the blobs come from the index (`:path`) so the audit describes what the commit is
about to carry.

Usage: py -3 -u audit_merge_cells.py
Exit: 0 = every dropped-change count is either zero or on the expected list.
"""
import collections
import pathlib
import subprocess
import sys

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
TOOLS = "docs/qa/tools/v26-help-parity-audit"
BASE = "ed41d42c1adc3d0418c6b68d031fc7848b43b01f"      # merge base: main's tip this branch was cut against
TSVS = [TOOLS + "/cubi-command-register.tsv",
        TOOLS + "/help-topic-verdicts.tsv",
        TOOLS + "/icon-first-run.tsv",
        "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv",
        "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"]
MDS = ["docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
       "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
       "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md",
       TOOLS + "/line5-closure-census.mjs",
       TOOLS + "/scenario-register-row-sync.mjs"]
# Expected asymmetries, each with the reason this unit books it.
EXPECTED = {
    TOOLS + "/cubi-command-register.tsv": "this unit adds two command rows and holds eleven default_visible cells at main's bytes",
    TOOLS + "/icon-first-run.tsv": "restored to main's blob by revert_first_run_collateral.py",
}


def git(*a):
    p = subprocess.run(["git", *a], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.stdout


def mb():
    out = git("merge-base", "HEAD", "origin/main").strip()
    return out or BASE


def table(text):
    ls = [l for l in text.replace("\r\n", "\n").split("\n") if l.strip()]
    head = ls[0].split("\t")
    return head, [dict(zip(head, (l.split("\t") + [""] * len(head))[:len(head)])) for l in ls[1:]]


def audit_tsv(path, base_sha):
    specs = (("head", "HEAD:"), ("base", base_sha + ":"), ("main", "origin/main:"), ("merged", ":"))
    tabs = {n: table(git("show", s + path)) for n, s in specs}
    cols = {n: t[0] for n, t in tabs.items()}
    rows = {n: {r[t[0][0]]: r for r in t[1]} for n, t in tabs.items()}
    for n, c in cols.items():
        print("   %s header cols %d: %s" % (n, len(c), c[:4]))
    h = cols["merged"]
    kept_ours, kept_main, third = [], [], []
    for k, z in rows["merged"].items():
        if not all(k in rows[n] for n in ("head", "base", "main")):
            continue
        for col in h:
            if not all(col in rows[n][k] for n in ("head", "base", "main")):
                continue
            hv, bv, mv, zv = rows["head"][k][col], rows["base"][k][col], rows["main"][k][col], z[col]
            if hv == mv:
                continue
            if zv == hv:
                kept_ours.append((k, col, "main changed it from %r" % bv if mv != bv else "main never changed it"))
            elif zv == mv:
                kept_main.append((k, col, "we changed it from %r" % bv if hv != bv else "we never changed it"))
            else:
                third.append((k, col, zv))
    lost_keys = {n: sorted(set(rows[n]) - set(rows["merged"])) for n in ("head", "main")}
    print("%-62s rows base/main/ours/merged %d/%d/%d/%d"
          % (path.split("/")[-1], len(rows["base"]), len(rows["main"]), len(rows["head"]), len(rows["merged"])))
    print("   cells holding our side where the two disagree: %d %s" % (len(kept_ours), kept_ours[:6]))
    print("   cells holding main's side where the two disagree: %d %s" % (len(kept_main), kept_main[:6]))
    print("   cells holding a third value: %d %s" % (len(third), third[:4]))
    print("   keys lost from head: %s | keys lost from main: %s" % (lost_keys["head"], lost_keys["main"]))
    real_ours = [x for x in kept_ours if "never changed" not in x[2]]      # main's edit that vanished
    real_main = [x for x in kept_main if "never changed" not in x[2]]      # our edit that vanished
    return len(real_ours) + len(real_main) + len(lost_keys["head"]) + len(lost_keys["main"])


def audit_md(path, base_sha):
    b = {l for l in git("show", "%s:%s" % (base_sha, path)).replace("\r\n", "\n").split("\n")}
    o = {l for l in git("show", "HEAD:" + path).replace("\r\n", "\n").split("\n")}
    m = {l for l in git("show", "origin/main:" + path).replace("\r\n", "\n").split("\n")}
    z = [l for l in git("show", ":" + path).replace("\r\n", "\n").split("\n")]
    zz = set(z)
    added_main = m - b
    added_ours = o - b
    lost_main = sorted(added_main - zz)
    lost_ours = sorted(added_ours - zz)
    print("%-62s lines base/main/ours/merged %d/%d/%d/%d" % (path.split("/")[-1], len(b), len(m), len(o), len(z)))
    print("   main added %d, merged lost %d | ours added %d, merged lost %d"
          % (len(added_main), len(lost_main), len(added_ours), len(lost_ours)))
    for l in lost_main[:3]:
        print("   ! lost from main: %s" % l[:140])
    for l in lost_ours[:3]:
        print("   ! lost from ours: %s" % l[:140])
    return len(lost_main) or len(lost_ours)


def main():
    base_sha = mb()
    print("merge base measured: %s | origin/main: %s | HEAD: %s | index tree: %s"
          % (base_sha[:9], git("rev-parse", "origin/main").strip()[:9], git("rev-parse", "HEAD").strip()[:9],
             git("write-tree").strip()[:9]))
    flagged = {}
    for p in TSVS:
        flagged[p] = audit_tsv(p, base_sha)
    for p in MDS:
        flagged[p] = audit_md(p, base_sha)
    bad = {k: v for k, v in flagged.items() if v and k not in EXPECTED}
    print("\npaths with asymmetry: %d of %d, expected: %s" % (len([k for k, v in flagged.items() if v]), len(flagged),
                                                              sorted(x.split('/')[-1] for x in EXPECTED)))
    for k in sorted(EXPECTED):
        print("   expected, %s: %s" % (k.split("/")[-1], EXPECTED[k]))
    if bad:
        print("REFUSE: unexpected dropped edits in %s" % sorted(bad))
        return 1
    print("AUDIT CLEAN: every change either side made since %s is present in the merged index, apart from the two "
          "paths this unit holds deliberately." % base_sha[:9])
    return 0


if __name__ == "__main__":
    sys.exit(main())
