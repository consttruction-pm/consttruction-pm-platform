"""Prove the tree that landed still contains the exact surface run 52495153123 booted.

Carried from `docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/prove_walked_surface.py` with the
two things it pins to itself replaced - the witnessed head and the unit's own path names - and its judging legs
left alone. ADM-004q did not write a second harness: it extended ADM-004p's `adm004p-global-activity-codes-v26.mjs`
from six scenarios to nine and re-walked it, so the read set below is the same set of paths that instrument boots
and imports, and the head it pins is the one that walk stamped.

`prove_landing.py` answers "is the landed tree the gated tree". This answers the narrower question a witness row
depends on: did anything inside the harness's read set move after the browser ran? The read set is what the walk
boots and imports - `src/construction_pm`, `apps/web/src`, the harness itself, the shared e2e modules it imports,
and the workflow that runs it. If any of those differ between the witnessed head (WITNESSED_HEAD below, the sha
the artifact stamps in both `gitHead` and `testedCodeSha`) and the compared rev, the certificate is void and the
walk has to be re-dispatched on the combined tree.

The booked claim this instrument exists to keep honest is in D-745 and in section 2.1's row for ADM-004q: main landed
371ce8b8d (#2885), 38e754924 (#2886), ac69e2149 (#2888) and ef4d11c9b (#2889) after the first walk, and `git diff
--name-only 8a541ad60 8f1cd1fbd -- src apps/web` names nothing - run 52230245371 was proved to have booted the same
bundle as the merged tree, over the whole read set and not just those two paths. What that reading could not cover is
the branch's own later edit: 8ff510ead moved 15 comment lines across 8 paths inside this file's read set, because
main's #2888 published `### D-740` for HS-034 while this unit's booking was uncommitted and its references had to
shift to D-741. A comment line is still a byte the walk imports, so the 8a541ad60 certificate stopped describing the
tree that lands and the witness was re-dispatched on 8ff510ead as run 52250994738. The instrument did its job on both
sides: it is what said the merge was free, and it is what said the renumber was not. Two further main landings then
cost the walk nothing - 843c636be (#2890), a 38-line landing paragraph on D-740's own row, carried by bd80a0905 as
one differing path and no read-set path, and 2a4ebced6 (#2891, KB-05) with its 10 documents and one test file,
carried by a0bd39c05 and again moving no read-set path. The third renumber did. main's fe23e4fff (#2892, HS-035)
published `### D-741` for its own row, so 17a20f064 moved this unit's 26 remaining references across 14 tracked files
to D-745 - the same 8 read-set paths and the same 15 lines as the first renumber, because it is the same text moving
one more place - which voided run 52250994738 and made run 52276185402 the third dispatch. Two of main's own landings
then cost runs that this unit's numbering had nothing to do with: a6bc9a525 (#2887, the assistant's output contracts)
moved 21 paths under `src/construction_pm` and was carried in by f5662d170, which voided 52276185402 and made
52359691177 the fourth dispatch; and f42ec8ede (#2895, the activities tab reading the schedule it is served) moved 11
paths of which one - `apps/web/e2e/preview-e2e.mjs` - is a scope this file names, carried in by 33f6c1806, which
voided 52359691177 and made 52372959365 the fifth. The third landing that cost a run was nobody's numbering either:
e846835f1 (#2872, line3 PUB-001d) moved 66 paths by +5,949/-88 lines, 25 of them documents, and 8 of them inside this
read set - 4 under `src/construction_pm` (deployment/migrations.py, http/project_website_routes.py,
project_website.py, project_website_persistence.py) and 4 under `apps/web/src` (the project-website api and workspace
pair) - carried in by 1b1c412aa, which voided 52372959365 and made 52386537841 the sixth. main's next landing
057f49c20 (#2896, KB-06) is the other kind: 12 paths by +2,572/-328 lines, 11 of them documents and one test file,
and no path inside these six scopes, which is why the branch merged it in 52f89fa3f without costing the walk a run.
The two landings after it are that kind too - 0e048ea02 (#2898, line5 KB-06f) re-derives the carry provenance on main
over 2 paths and 317b54142 (#2899) re-emits the key-matrix carry over 3, none of them inside these six scopes, and
the branch took both in ad1c63b79, which moved 5 paths with none of them inside these six scopes. Three further
landings came and only the last cost a run: 19a0d31c3 (#2901) came in through 4b681178f over 7 paths (5 of them
documents) and e0a8bde6b (#2902) through 9d1635c5b over 9 (8 documents), neither with a path inside these scopes,
while 94b776b56 (#2900) - main's unified provider router channel and activation validation - came in through
fbb8b1cff over 31 paths by +6,264/-32 lines, 5 of them documents and 14 inside these scopes: 13 under
`src/construction_pm` (11 of them the new `ai_providers` package, plus `production_composition.py` and
`project_lifecycle_routes.py`) and the walk's own boot module `apps/web/e2e/preview-e2e.mjs`. That voided run
52386537841 and made run 52495153123 the seventh dispatch and the certificate WITNESSED_HEAD below pins.

Prints, for each scope, the paths that differ between the two revs, and refuses on a nonzero count anywhere in
the read set. Docs, tests, the help corpus and other lines' harnesses are outside it by precedent (ADM-004n,
ADM-004o and ADM-004p all landed on that reading), so they are reported but not refused.

Usage: py -3 -I prove_walked_surface_q.py [rev-to-compare-against]   (default: origin/main)
Exit: 0 = the walked surface landed byte-for-byte; 1 = it moved, re-dispatch before booking anything on it.

Where to point it, because a REFUSE from this tool has two very different meanings. Run against an un-landed main it
must refuse: the branch's own product work sits inside the read set, so a main that has not taken the squash differs
from the witnessed head in `src/construction_pm` and `apps/web/src` by design. The two readings that matter are
`HEAD`, which asks whether anything merged into the branch moved the walked surface (for #2882 the fourteen merges of
main move it six times: `321a08000` took `38e754924` and moved 8 paths, `8f1cd1fbd` took `ef4d11c9b` and moved 20
paths, `bd80a0905` took `843c636be` and moved 1 path (this register), `a0bd39c05` took `2a4ebced6` and moved 11 paths
(ten documents and a test file), `466672a68` took `fe23e4fff` and moved 4 paths, `61c741b87` took `cdd1f4806` and
moved 4 paths, `52f89fa3f` took `057f49c20` and moved 12 paths, `ad1c63b79` took `317b54142` and moved 5 paths,
`4b681178f` took `19a0d31c3` and moved 7 paths and `9d1635c5b` took `e0a8bde6b` and moved 9 paths - ten of them with
nothing inside the six scopes; while `f5662d170` took `a6bc9a525` and moved 58 paths with 21 inside the read set,
`33f6c1806` took `f42ec8ede` and moved 11 paths with 1 inside it, `1b1c412aa` took `e846835f1` and moved 66 paths
with 8 inside it and `fbb8b1cff` took `94b776b56` and moved 31 paths with 14 inside it), and the default
`origin/main` after the squash, which asks whether the landed tree still carries what the browser booted.
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
WITNESSED_HEAD = "fbb8b1cff87667517ac2f0c1c548d96af38ac728"   # run 52495153123's own gitHead/testedCodeSha
# That head is this branch's merge of main's 94b776b56 (#2900). Six heads sit behind it with certificates of their
# own, each voided by the first commit that moved a path inside the six scopes below: 8a541ad60 carried run
# 52230245371 (9 scenarios, green) and died at 8ff510ead, the D-740 renumber, which moved 8 read-set paths (4 under
# src/construction_pm, 3 under apps/web/src, 1 in the harness); 8ff510ead carried run 52250994738 and died at
# 17a20f064, the D-741 renumber, with the identical 8-path shape because it is the same text moving one place
# further; 17a20f064 carried run 52276185402 and died at f5662d170, the merge that carried main's a6bc9a525 (#2887),
# which moved 21 paths under src/construction_pm and none under apps/web/src; f5662d170 carried run 52359691177 and
# died at 33f6c1806, the merge that carried main's f42ec8ede (#2895), whose single read-set path is
# apps/web/e2e/preview-e2e.mjs - a module the preview page boots, so the count is 1 and not 0; and 33f6c1806 carried
# run 52372959365 and died at 1b1c412aa, the merge that carried main's e846835f1 (#2872), whose 8 read-set paths are
# 4 under src/construction_pm and 4 under apps/web/src; and 1b1c412aa carried run 52386537841 and died at fbb8b1cff,
# the merge that carried main's 94b776b56 (#2900), whose 14 read-set paths are 13 under src/construction_pm (11 of
# them the new ai_providers package, plus production_composition.py and project_lifecycle_routes.py) and the walk's
# own boot module apps/web/e2e/preview-e2e.mjs. The first two voiders are this unit's own commits, the last four are
# main's, and the instrument treats them the same way. The earliest dispatch on the same harness, run 52215418973, is
# the aborted one (verdict RED, 4 pass / 5 fail) and books no certificate.
READ_SET = [
    "src/construction_pm",
    "apps/web/src",
    "apps/web/e2e/adm004p-global-activity-codes-v26.mjs",
    "apps/web/e2e/preview-e2e.mjs",
    "apps/web/e2e/witness-boot.mjs",
    ".github/workflows/line5-browser-witness.yml",
]


def git(*a):
    return subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def main():
    other = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    other_sha = git("rev-parse", other).strip()
    print("comparing the witnessed head %s against %s (%s)" % (WITNESSED_HEAD[:9], other, other_sha[:9]))
    whole = [p for p in git("diff", "--name-only", WITNESSED_HEAD, other_sha).replace("\r\n", "\n").split("\n") if p]
    print("all differing paths between the two revs: %d" % len(whole))
    moved, outside = [], []
    for p in whole:
        (moved if any(p == r or p.startswith(r + "/") for r in READ_SET) else outside).append(p)
    for r in READ_SET:
        hits = [p for p in moved if p == r or p.startswith(r + "/")]
        print("  read set %-52s %s" % (r, "IDENTICAL" if not hits else "MOVED: " + ", ".join(hits[:6])))
    print("read-set paths that moved: %d" % len(moved))
    for p in moved[:20]:
        print("   !", p)
    print("moved outside the read set (reported, not refused): %d" % len(outside))
    for p in outside[:12]:
        print("   -", p)
    if moved:
        print("REFUSE: the walked surface is not the landed surface; re-dispatch the witness on the combined tree.")
        return 1
    print("PROVEN: every path the walk booted is byte-identical between %s and %s, so the booked certificate "
          "still describes the landed tree." % (WITNESSED_HEAD[:9], other_sha[:9]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
