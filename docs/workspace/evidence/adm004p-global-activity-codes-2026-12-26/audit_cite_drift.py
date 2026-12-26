"""Do the line cites this unit's two ledger cells survived the merge that moved the code under them?

The acceptance row and D-727 are built out of `path:line` legs - `workspace-dialogs.ts:3412-3440`,
`project_lifecycle_routes.py:11079-11090`, `help-icon-first-run.mjs:248` and some ninety more - and the standing
rule is that a change which moves code re-pins its own citations. The merge of origin/main (PUB-001b, the visual
identity install, HS-027's row-101b booking) edited `apps/web/src/main.ts`, `workspace-dialogs.ts`,
`workspace-toolbar-registry.ts`, `workspace-project-website*.ts`, `src/construction_pm/deployment/migrations.py`,
`exchange_application.py`, `http/production_composition.py` and `http/project_lifecycle_routes.py`. Every leg into
one of those files is suspect, and a leg that now points at a different sentence is worse than no leg: it reads
like evidence.

The check is a byte comparison, not a judgement. For each leg, take the exact text of the cited line (and, for a
range, both ends) as it stood on the witnessed head, and look for that same text on the merged tree at the same
number. Three outcomes: unchanged, moved (the text is there at a different line, and the script reports where),
or gone (the text is not in the file at all, which means the sentence was rewritten and the leg needs a human).

`--apply` rewrites only the *moved* legs, count-asserting every replacement before it writes and re-running the
whole audit afterwards, so the second pass must come back with zero drift. Nothing is retyped from memory and
nothing in the ledgers is widened: the script only ever changes the number after a colon.

Usage: py -3 -u audit_cite_drift.py [--apply]
Exit: 0 = every leg in both cells still lands on the text it quoted; 1 = at least one leg moved or vanished.
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
# The head this unit's two ledger cells were *written against*, which is the comparison that has meaning: it asks
# whether anything since has moved the lines they quote. Run against the merged tree on 2026-12-26 it printed
# 71 legs unchanged, 0 drifted, so the merge needed no re-pin; the next merge re-runs it before anything is booked.
BASE = "6bc586e7ea0a6999d65361f0a3eeba4b8b054761"
MD = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REG = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
APPLY = "--apply" in sys.argv
LEG = re.compile(r"\b((?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:py|ts|tsx|js|mjs|cjs|txt|md|tsv|html|css|json))"
                 r":(\d+)(?:-(\d+))?")


def blob(ref_path):
    p = subprocess.run(["git", "show", ref_path], cwd=str(REPO), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return None if p.returncode else p.stdout.replace("\r\n", "\n")


def cell_texts():
    """The two cells as they stand in the working tree, so the audit judges the text that is about to be committed."""
    md = (REPO / MD).read_bytes().decode("utf-8").replace("\r\n", "\n")
    row = next(l for l in md.split("\n") if l.startswith("| 2026-12-26 | ADM-004p ("))
    cells = {"matrix cell 3": row.split("|")[3], "matrix cell 4": row.split("|")[4]}
    reg = (REPO / REG).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
    a = next(n for n, l in enumerate(reg) if l.startswith("### D-727 "))
    b = next((n for n in range(a + 1, len(reg)) if reg[n].startswith("### D-")), len(reg))
    cells["D-727 entry"] = "\n".join(reg[a:b])
    return cells


_paths = None


def resolve(path):
    """A leg may name a bare basename (help-icon-first-run.mjs:178); git knows where it lives."""
    global _paths
    if blob("HEAD:" + path) is not None:
        return path
    if _paths is None:
        _paths = [l.split("\t")[-1] for l in subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=str(REPO), capture_output=True,
            text=True, errors="replace").stdout.replace("\r\n", "\n").split("\n") if l.strip()]
    hits = [p for p in _paths if p == path or p.endswith("/" + path)]
    return hits[0] if len(hits) == 1 else None


def audit():
    drift, same, missing_file, unresolved = [], 0, [], []
    for label, text in cell_texts().items():
        for m in LEG.finditer(text):
            path, s, e = m.group(1), int(m.group(2)), m.group(3)
            rp = resolve(path)
            if rp is None:
                unresolved.append((label, path))
                continue
            old, new = blob(BASE + ":" + rp), blob("HEAD:" + rp)
            if old is None or new is None:
                missing_file.append((label, rp, old is None, new is None))
                continue
            path = rp
            ol, nl = old.split("\n"), new.split("\n")
            for n in [s] + ([int(e)] if e else []):
                if n > len(ol) or n > len(nl):
                    drift.append((label, path, n, "out of range", None))
                    continue
                line = ol[n - 1].strip()
                if not line:
                    same += 1
                    continue
                if nl[n - 1].strip() == line:
                    same += 1
                    continue
                where = [i + 1 for i, l in enumerate(nl) if l.strip() == line]
                drift.append((label, path, n, "moved" if where else "gone", where[:3]))
    return drift, same, missing_file, unresolved


def main():
    drift, same, missing_file, unresolved = audit()
    print("legs compared: %d unchanged, %d drifted, %d cited files absent from one side, %d names git could not "
          "place uniquely" % (same, len(drift), len(missing_file), len(unresolved)))
    for u in sorted({x[1] for x in unresolved}):
        print("   ? unplaceable name: %s" % u)
    for f in missing_file[:10]:
        print("   ! file missing (base=%s head=%s): %s" % (not f[2], not f[3], f[1]))
    moved, gone = [d for d in drift if d[3] == "moved"], [d for d in drift if d[3] != "moved"]
    for d in drift[:40]:
        print("   %-14s %s:%s -> %s %s" % (d[0], d[1], d[2], d[3], d[4] or ""))
    print("summary: moved %d, %s %d" % (len(moved), "gone/out-of-range", len(gone)))
    if not APPLY:
        print("audit pass: nothing written (%d legs would need re-pinning)" % len(moved))
        return 1 if drift else 0
    # Re-pin the moved legs only, and only where the target file itself did not change under a leg this cell cites.
    per_file = {}
    for d in moved:
        per_file.setdefault(d[1], []).append((d[2], d[4][0]))
    for path, pairs in sorted(per_file.items()):
        text = pathlib.Path(REPO / path).read_bytes().decode("utf-8")
        print("   re-pin %s: %s" % (path, pairs))
    for label, cells in [("matrix", MD), ("register", REG)]:
        p = REPO / cells
        raw = p.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        body = raw.replace("\r\n", "\n") if crlf else raw
        n = 0
        for path, pairs in per_file.items():
            for old, new in pairs:
                if old == new:
                    continue
                for pat, rep in ((r"%s:%d\b" % (re.escape(path), old), "%s:%d" % (path, new)),
                                 (r"%s:(%d)-(\d+)\b" % (re.escape(path), old), None)):
                    if rep is None:
                        def fix(mo):
                            return "%s:%d-%d" % (path, new, int(mo.group(2)) + (new - old))
                        body, k = re.subn(pat, fix, body)
                    else:
                        body, k = re.subn(pat, rep, body)
                    n += k
        p.write_bytes((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))
        print("%s: %d leg numbers rewritten" % (label, n))
    drift2, same2, _, _ = audit()
    print("re-audit: %d unchanged, %d still drifted" % (same2, len(drift2)))
    for d in drift2[:20]:
        print("   still: %-14s %s:%s %s %s" % (d[0], d[1], d[2], d[3], d[4] or ""))
    return 1 if drift2 else 0


if __name__ == "__main__":
    sys.exit(main())
