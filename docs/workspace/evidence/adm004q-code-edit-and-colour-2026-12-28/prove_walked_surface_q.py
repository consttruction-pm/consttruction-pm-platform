"""Prove the tree that landed still contains the exact surface run 52606381358 booted.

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

The booked claim this instrument exists to keep honest is in D-746 and in section 2.1's row for
ADM-004q: main landed 371ce8b8d (#2885), 38e754924 (#2886), ac69e2149 (#2888) and ef4d11c9b (#2889)
after the first walk, and `git diff --name-only 8a541ad60 8f1cd1fbd -- src apps/web` names nothing
- run 52230245371 was proved to have booted the same bundle as the merged tree, over the whole read
set and not just those two paths. What that reading could not cover is the branch's own later edit:
8ff510ead moved 15 comment lines across 8 paths inside this file's read set, because main's #2888
published `### D-740` for HS-034 while this unit's booking was uncommitted and its references had
to shift to D-741. A comment line is still a byte the walk imports, so the 8a541ad60 certificate
stopped describing the tree that lands and the witness was re-dispatched on 8ff510ead as run
52250994738. The instrument did its job on both sides: it is what said the merge was free, and it
is what said the renumber was not. Two further main landings then cost the walk nothing - 843c636be
(#2890), a 38-line landing paragraph on D-740's own row, carried by bd80a0905 as one differing path
and no read-set path, and 2a4ebced6 (#2891, KB-05) with its 10 documents and one test file, carried
by a0bd39c05 and again moving no read-set path. The third renumber did. main's fe23e4fff (#2892,
HS-035) published `### D-741` for its own row, so 17a20f064 moved this unit's 26 remaining
references across 14 tracked files to D-742 - the same 8 read-set paths and the same 15 lines as
the first renumber, because it is the same text moving one more place - which voided run
52250994738 and made run 52276185402 the third dispatch. Two of main's own landings then cost runs
that this unit's numbering had nothing to do with: a6bc9a525 (#2887, the assistant's output
contracts) moved 21 paths under `src/construction_pm` and was carried in by f5662d170, which voided
52276185402 and made 52359691177 the fourth dispatch; and f42ec8ede (#2895, the activities tab
reading the schedule it is served) moved 11 paths of which one - `apps/web/e2e/preview-e2e.mjs` -
is a scope this file names, carried in by 33f6c1806, which voided 52359691177 and made 52372959365
the fifth. The third landing that cost a run was nobody's numbering either: e846835f1 (#2872, line3
PUB-001d) moved 66 paths by +5,949/-88 lines, 25 of them documents, and 8 of them inside this read
set - 4 under `src/construction_pm` (deployment/migrations.py, http/project_website_routes.py,
project_website.py, project_website_persistence.py) and 4 under `apps/web/src` (the project-website
api and workspace pair) - carried in by 1b1c412aa, which voided 52372959365 and made 52386537841
the sixth. main's next landing 057f49c20 (#2896, KB-06) is the other kind: 12 paths by +2,572/-328
lines, 11 of them documents and one test file, and no path inside these six scopes, which is why
the branch merged it in 52f89fa3f without costing the walk a run. The two landings after it are
that kind too - 0e048ea02 (#2898, line5 KB-06f) re-derives the carry provenance on main over 2
paths and 317b54142 (#2899) re-emits the key-matrix carry over 3, none of them inside these six
scopes, and the branch took both in ad1c63b79, which moved 5 paths with none of them inside these
six scopes. Three further landings came and only the last cost a run: 19a0d31c3 (#2901) came in
through 4b681178f over 7 paths (5 of them documents) and e0a8bde6b (#2902) through 9d1635c5b over 9
(8 documents), neither with a path inside these scopes, while 94b776b56 (#2900) - main's unified
provider router channel and activation validation - came in through fbb8b1cff over 31 paths by
+6,264/-32 lines, 5 of them documents and 14 inside these scopes: 13 under `src/construction_pm`
(11 of them the new `ai_providers` package, plus `production_composition.py` and
`project_lifecycle_routes.py`) and the walk's own boot module `apps/web/e2e/preview-e2e.mjs`. That
voided run 52386537841 and made run 52495153123 the seventh dispatch; `ff01f05aa` moved D-742 to
D-745 over 15 comment lines inside the read set, voiding run 52495153123 and making run 52523564562
the eighth dispatch; `7ad59808e` moved D-745 to D-746 over 15 comment lines inside the read set,
voiding run 52523564562 and making run 52589342182 the ninth dispatch; and main's `04e2cc63f`
(#2904) came in through the merge `df6dc7bdf` over 10 paths, 1 of them inside these scopes, voiding
run 52589342182 and making run 52606381358 the tenth dispatch. Run 52606381358, booted on
`df6dc7bdf`, is the certificate WITNESSED_HEAD below pins.

Prints, for each scope, the paths that differ between the two revs, and refuses on a nonzero count anywhere in
the read set. Docs, tests, the help corpus and other lines' harnesses are outside it by precedent (ADM-004n,
ADM-004o and ADM-004p all landed on that reading), so they are reported but not refused.

Usage: py -3 -I prove_walked_surface_q.py [rev-to-compare-against]   (default: origin/main)
Exit: 0 = the walked surface landed byte-for-byte; 1 = it moved, re-dispatch before booking anything on it.

Where to point it, because a REFUSE from this tool has two very different meanings. Run against an
un-landed main it must refuse: the branch's own product work sits inside the read set, so a main
that has not taken the squash differs from the witnessed head in `src/construction_pm` and
`apps/web/src` by design. The two readings that matter are `HEAD`, which asks whether anything
merged into the branch moved the walked surface (for #2882 the twenty merges of main move the
walked surface five times - `f5662d170` took `a6bc9a525` and moved 58 paths with 21 inside the read
set; `33f6c1806` took `f42ec8ede` and moved 11 paths with 1 inside the read set; `1b1c412aa` took
`e846835f1` and moved 66 paths with 8 inside the read set; `fbb8b1cff` took `94b776b56` and moved
31 paths with 14 inside the read set; `df6dc7bdf` took `04e2cc63f` and moved 10 paths with 1 inside
the read set - and this unit's four renumber commits move it four more, each of them the same 15
comment lines across the same 8 paths (`8ff510ead`, `17a20f064`, `ff01f05aa`, `7ad59808e`); the
other fifteen merges moved between 1 and 20 paths with nothing inside the six scopes (`321a08000`
took `38e754924` over 8 paths, `8f1cd1fbd` took `ef4d11c9b` over 20 paths, `bd80a0905` took
`843c636be` over 1 path, `a0bd39c05` took `2a4ebced6` over 11 paths, `466672a68` took `fe23e4fff`
over 4 paths, `61c741b87` took `cdd1f4806` over 4 paths, `52f89fa3f` took `057f49c20` over 12
paths, `ad1c63b79` took `317b54142` over 5 paths, `4b681178f` took `19a0d31c3` over 7 paths,
`9d1635c5b` took `e0a8bde6b` over 9 paths, `985eed7fd` took `e7ba5f940` over 4 paths, `76041e1a4`
took `0f35b08af` over 20 paths, `5648d7d88` took `2c27d98cf` over 15 paths, `eb1c9fdf1` took
`4ba52e7c5` over 2 paths, `1eb35758f` took `54baf1537` over 1 path)), and the default `origin/main`
after the squash, which asks whether the landed tree still carries what the browser booted. """
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
WITNESSED_HEAD = "df6dc7bdfe3978807d77b31707955ae73c4ffd9f"   # run 52606381358's own gitHead/testedCodeSha
# That head is this branch's merge of main's `04e2cc63f` (#2904), and it is the head the booked run
# stamped in both gitHead and testedCodeSha. It is not the branch's tip: three later merges of main
# sit above it (`5648d7d88` took `2c27d98cf` (#2907), `eb1c9fdf1` took `4ba52e7c5` (#2905),
# `1eb35758f` took `54baf1537` (#2908)), each of them moving paths with nothing inside the six
# scopes, so the head pinned below is still the newest commit on this branch that changed what the
# walk imports. Nine heads sit behind it with certificates of their own, each voided by the first
# later commit that moved a path inside the six scopes below: `8ff510ead`, this unit's D-740 ->
# D-741 renumber, voided run 52230245371 on `8a541ad60` by rewriting 15 comment lines across 8
# paths inside the six scopes; `17a20f064`, this unit's D-741 -> D-742 renumber, voided run
# 52250994738 on `8ff510ead` by rewriting 15 comment lines across 8 paths inside the six scopes;
# main's `a6bc9a525` (#2887) carried in by the merge `f5662d170` voided run 52276185402 on
# `17a20f064`, moving 21 of the 58 paths it brought in from main; main's `f42ec8ede` (#2895)
# carried in by the merge `33f6c1806` voided run 52359691177 on `f5662d170`, moving 1 of the 11
# paths it brought in from main; main's `e846835f1` (#2872) carried in by the merge `1b1c412aa`
# voided run 52372959365 on `33f6c1806`, moving 8 of the 66 paths it brought in from main; main's
# `94b776b56` (#2900) carried in by the merge `fbb8b1cff` voided run 52386537841 on `1b1c412aa`,
# moving 14 of the 31 paths it brought in from main; `ff01f05aa`, this unit's D-742 -> D-745
# renumber, voided run 52495153123 on `fbb8b1cff` by rewriting 15 comment lines across 8 paths
# inside the six scopes; `7ad59808e`, this unit's D-745 -> D-746 renumber, voided run 52523564562
# on `985eed7fd` by rewriting 15 comment lines across 8 paths inside the six scopes; main's
# `04e2cc63f` (#2904) carried in by the merge `df6dc7bdf` voided run 52589342182 on `76041e1a4`,
# moving 1 of the 10 paths it brought in from main. Four of the voiders are this unit's own
# renumber commits and five are merges of a main landing, and the instrument treats them the same
# way - a comment line is a byte the walk imports, and so is a harness module. The earliest
# dispatch on the same harness, run 52215418973, is the aborted one (verdict RED, 4 pass / 5 fail)
# and books no certificate.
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
