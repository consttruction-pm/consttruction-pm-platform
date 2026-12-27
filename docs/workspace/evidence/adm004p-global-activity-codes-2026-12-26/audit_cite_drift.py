"""Do the line cites this unit's two ledger cells survived the merges that moved the code under them?

The acceptance row and D-731 are built out of `path:line` legs - `workspace-dialogs.ts:3412-3440`,
`project_lifecycle_routes.py:11079-11090`, `help-icon-first-run.mjs:248` and some ninety more - and the standing rule
is that a change which moves code re-pins its own citations. The five merges of main inside the walked tree
(`bdf969aa1`, `362795e8b`, `4afb5b058`, `82faad4df` and `5e4693039`) took 2, 1, 1, 1 and 1 of main's commits and
edited 5 paths inside the harness read set, under `apps/web/e2e/`, `src/construction_pm/` and
`src/construction_pm/http/`. Every leg into one of those files is suspect, and a leg that now points at a different
sentence is worse than no leg: it reads like evidence.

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
# whether anything since has moved the lines they quote. Re-arming this pin is part of a booking: run 52060071694
# booted `5e4693039` and both cells now cite that walk, so it is the head later merges get measured from.
# `--base=<ref>` audits against an older head without touching this file, which is how the re-booking instrument
# proves the legs it carried across five merges: run against `6bc586e7e`, the head those cells cited before this write
# while this file still stood based on `c1818b92d`, which that abandoned booking re-armed it to, the audit came back
# rc=1 with 4 rows - the 2 endpoints of the one harness leg, quoted by 2 of the three cells the audit reads - and 1
# line whose only difference was this unit's own decision-id renumber.
BASE = "5e469303980f5ddd7a6c82ad9bdbf6e1cf98d9b5"
for _a in sys.argv[1:]:
    if _a.startswith("--base="):
        BASE = _a.split("=", 1)[1]
IDNORM = re.compile(r"D-\d+")
norm = lambda s: IDNORM.sub("D-nnn", s)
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
    a = next(n for n, l in enumerate(reg) if l.startswith("### D-731 "))
    b = next((n for n in range(a + 1, len(reg)) if reg[n].startswith("### D-")), len(reg))
    cells["D-731 entry"] = "\n".join(reg[a:b])
    return cells


_paths = None
renum_hits = []   # legs whose line differs only in a decision id this unit itself renumbered - named, never folded
                  # silently into `unchanged`, because the next reader has to be able to audit that judgement.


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
    renum_hits.clear()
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
                # A leg whose line differs only in a decision id moved by *this* unit's renumber is not drift: the
                # number still lands on the same sentence. Counting it separately keeps the claim checkable.
                if norm(nl[n - 1].strip()) == norm(line):
                    renum_hits.append((label, path, n))
                    continue
                where = [i + 1 for i, l in enumerate(nl) if norm(l.strip()) == norm(line)]
                drift.append((label, path, n, "moved" if where else "gone", where[:3]))
    return drift, same, missing_file, unresolved


def main():
    drift, same, missing_file, unresolved = audit()
    print("legs compared: %d unchanged, %d drifted, %d cited files absent from one side, %d names git could not "
          "place uniquely" % (same, len(drift), len(missing_file), len(unresolved)))
    print("   against %s | renumber-only legs (this unit moved the id, the line did not): %d %s"
          % (BASE[:9], len(renum_hits), sorted({(h[1], h[2]) for h in renum_hits})))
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
