"""ADM-004n: print, from the shipped artifacts, the pair the two repaint instruments were written to separate.

`count_marks.py` is the instrument that *made* the harness report the tally: it patches the observer, it does not read
a result. Nothing in this unit printed the result back out of an artifact, which is how a booked sentence came to name
a script that could not produce the number it was cited for. This does.

For every `witness*.json` in the scratch directory it prints the head the walk served, whether the bundle had been
rebuilt at that head (`gitHead == testedCodeSha`), the three source blobs that head carried, and the three fields a
rerun is free to move: `paintsAfterSave`, the length of `bodiesAfterSave`, and `paintGapReads`. The blobs are the
point of printing the head at all. Two artifacts whose source blobs are identical and whose tallies are not are the
evidence that a run-dependent figure cannot live in a tracked comment: the product did not change, the sentence about
it went false anyway. When only one generation's artifact survives - which is the case here, because the booked
`witness_final.json` is a byte copy of the last run - the same argument is made shorter by the transcripts, so the
script also prints the repaint-gap line over every kept `witness_run*.log` and says how many distinct values one
branch's passes produced for it. An artifact whose head git no longer holds (a branch rewritten by rebase) is printed
as UNRESOLVED rather than asserted on, so the census survives a gc.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
SRC = Path("D:/Temp/adm004n")
BLOBS = ["apps/web/src/main.ts", "apps/web/src/workspace-administration.ts",
         "apps/web/src/workspace-administration.test.ts"]
HARN = "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"


def blob(ref: str, rel: str) -> str:
    out = subprocess.run(["git", "rev-parse", f"{ref}:{rel}"], cwd=REPO, capture_output=True, text=True)
    return out.stdout.strip()[:9] if out.returncode == 0 else "UNRESOLVED"


def main() -> int:
    rows = []
    for path in sorted(SRC.glob("witness*.json")):
        art = json.loads(path.read_text(encoding="utf-8"))
        scen = {s["id"]: s for s in art["scenarios"]}
        two = scen["02"]
        rows.append({
            "file": path.name, "head": art["gitHead"][:9], "rebuilt": art["gitHead"] == art["testedCodeSha"],
            "status": art["status"], "passed": art["passed"], "failed": art["failed"],
            "paints": two["paintsAfterSave"], "marks": len(two["bodiesAfterSave"]),
            "bodies": two["bodiesAfterSave"], "gap": art["paintGapReads"],
            "blobs": [blob(art["gitHead"], b) for b in BLOBS],
            "harn": blob(art["gitHead"], HARN),
        })
    assert rows, "no witness artifact in the scratch directory"
    for r in rows:
        print(f"{r['file']:>22}  head {r['head']}  rebuilt-at-head {r['rebuilt']}  {r['status']} "
              f"{r['passed']}+{r['failed']}  paints {r['paints']}  marks {r['marks']}  gap {r['gap']}")
        print(f"{'':>22}  bodies {json.dumps(r['bodies'])}")
        print(f"{'':>22}  source blobs {' '.join(r['blobs'])}  harness {r['harn']}")

    # the product triple is only half of "one instrument, two passes": if a head's harness moved executable bytes, its
    # run measures a different script rather than the same one on a different day. `strip_comments` is the function
    # `header_walk.py` uses to prove its own edit inert, so both scripts mean the same thing by "executable bytes".
    sys.path.insert(0, str(SRC))
    from header_walk import strip_comments

    def harness_text(ref: str) -> str:
        return subprocess.run(["git", "show", f"{ref}:{HARN}"], cwd=REPO, capture_output=True,
                              text=True, encoding="utf-8", errors="replace").stdout

    here = strip_comments(harness_text("HEAD"))
    for r in rows:
        held = harness_text(r["head"])
        r["exec_same"] = strip_comments(held) == here if held else None
        print(f"{r['file']:>26}  harness {r['harn']}  executed bytes identical to HEAD's: {r['exec_same']}")

    # Invariant 2 - no run-dependent tally in a tracked comment - needs two artifacts on one product to be worth
    # anything, and git cannot tell you which pair that is: `final_pass.sh` copies the booked artifact, so two names
    # can be one generation, and a rebase can rewrite a head so its blobs no longer resolve. So the pairs are grouped
    # by the blob triple rather than by filename, and a pair whose triples differ is printed as the witness while a
    # pair whose triples agree is printed as what it is: the same measurement twice.
    groups = {}
    for r in rows:
        if "UNRESOLVED" not in r["blobs"]:
            groups.setdefault(tuple(r["blobs"]), []).append(r)
    witnesses = []
    for blobs, rs in groups.items():
        triples = {(x["paints"], x["marks"], x["gap"]) for x in rs}
        print(f"blobs {' '.join(blobs)}: {len(rs)} artifact(s) ({', '.join(x['file'] for x in rs)}) over "
              f"{len(triples)} distinct paint/mark/gap triple(s)")
        if len(triples) > 1:
            for x in rs:
                print(f"  {x['file']:>26} head {x['head']}  triple {x['paints']}/{x['marks']}/{x['gap']}  "
                      f"harness bytes as HEAD's {x['exec_same']}")
            witnesses.append(rs)
        elif len(rs) > 1:
            print("  one generation, not two: these files are the same pass printed twice, so they evidence the "
                  "figures the scenarios assert to a constant and nothing about a rerun")
    # a moving tally across two *instruments* says nothing about a rerun; the witness has to be one instrument whose
    # executed bytes are the same, which is what the HEAD comparison above establishes
    strong = [g for g in witnesses if sum(1 for x in g if x["exec_same"]) >= 2]
    if strong:
        print("verdict: the artifacts above carry identical source blobs, identical executed harness bytes and "
              "different tallies, so a tracked comment naming any of them would be false on one of these trees")
    else:
        print("verdict: no two surviving artifacts share a product triple and differ in tally; the header's rule "
              "would be asserted rather than evidenced")
    assert strong, ("no artifact pair here shows one instrument on one product with two tallies, so the bundle would "
                    "be booking invariant 2 on prose alone")

    runs = []
    for path in sorted(list(SRC.glob("witness_run*.log")) + list(SRC.glob("witness_ci*.log"))):
        m = re.search(r"post-write reads that landed in a repaint gap: (\d+)",
                      path.read_text(encoding="utf-8", errors="replace"))
        if m:
            num = int(re.search(r"(\d+)", path.name).group(1))
            runs.append((0 if path.name.startswith("witness_run") else 1, num, int(m.group(1))))
    runs.sort()
    if runs:
        print("transcript census of the repaint-gap line: "
              + ", ".join(("run " if k == 0 else "ci run ") + f"{n} read {v}" for k, n, v in runs))
        values = sorted({v for _, _, v in runs})
        print(f"  {len(values)} distinct value(s) {values} over {len(runs)} transcripts of one harness")
        if len(values) > 1:
            print("  the figure moves between passes, so no tracked comment may name it; its values live here")
        else:
            print("  the kept transcripts do not show it moving - the header rule is asserted, not evidenced")
    print("MARKS-CENSUS ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
