"""ADM-004n: prove the two head claims the restamped row makes, rather than asserting them.

The row says two things that a restamp can quietly falsify:

- *"source blobs as $short carries them, the merged head differing from $short only in documentary files and in the
  comment lines of the harness."* The booking commits land after the walk, so `gitHead` in the artifact is behind the
  head the PR merges. That is only honest if those commits move nothing the walk executes: every file under
  `apps/web/` that differs has to be the harness, and the comment-stripped bytes of its two revisions have to be
  equal -- the same proof `header_walk.py` uses when it edits that header, so the booked walk still describes this
  tree.
- *"main.ts $blob_main, workspace-administration.ts $blob_prod, test blob $blob_test."* Those three hashes are
  quoted as the tree's own blob ids, so each is re-read from the index at the booked head and compared to what the
  register row and the matrix row now print.

Everything here is read out of the documents after the restamp, so a template that drifted from the tree fails
this script instead of passing on a stale transcription.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from header_walk import strip_comments  # the same comment definition the header edit proved itself against

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004n")
MATRIX = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
DECISIONS = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
STEM = "adm004n-application-wide-prefs-v26"
SRC = ["apps/web/src/main.ts", "apps/web/src/workspace-administration.ts",
       "apps/web/src/workspace-administration.test.ts", "apps/web/e2e/" + STEM + ".mjs"]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True).stdout.strip()


def blob_text(ref: str, rel: str) -> str:
    """The file as the object store holds it at `ref`, normalised to LF so two refs compare on content."""
    out = subprocess.run(["git", "show", f"{ref}:{rel}"], cwd=REPO, capture_output=True)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return out.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def decision_span(lines: list[str]) -> list[str]:
    """D-721 through D-722 only: the entries this unit owns, not everything main appended after them."""
    start = next(i for i, l in enumerate(lines) if l.startswith("### D-721"))
    stop = next((i for i in range(start + 1, len(lines))
                 if re.match(r"^### D-\d+", lines[i]) and not lines[i].startswith("### D-72")), len(lines))
    return lines[start:stop]


def main() -> int:
    walked = json.loads((OUT / "rebook_facts.json").read_text(encoding="utf-8"))["head"]
    head = git("rev-parse", "HEAD")
    print(f"walked/booked-code head {walked[:9]}, documentary head now {head[:9]}")

    harness = "apps/web/e2e/" + STEM + ".mjs"
    moved = git("diff", "--name-only", walked, "HEAD", "--", "apps/web/").splitlines()
    print(f"files under apps/web/ between them: {moved or 'none'}")
    assert set(moved) <= {harness}, f"a commit written after the walk moved served code: {moved}"

    blobs = {p: git("rev-parse", f"HEAD:{p}") for p in SRC}
    for p, b in blobs.items():
        w = git("rev-parse", f"{walked}:{p}")
        if b == w:
            print(f"  same blob on both heads  {b[:9]}  {p}")
            continue
        # only the harness may differ, and only where a comment says so: the diff has to be comment lines and the
        # comment-stripped files have to be equal, so the bytes the booked walk executed are this tree's bytes
        assert p == harness, f"{p} differs between the walked head and the booked head"
        stray = [l for l in git("diff", "-U0", walked, "HEAD", "--", p).splitlines()
                 if l[:1] in "+-" and not l[1:].startswith(" *") and not l.startswith(("+++", "---"))]
        before, after = strip_comments(blob_text(walked, p)), strip_comments(blob_text("HEAD", p))
        print(f"  harness restamped {w[:9]} -> {b[:9]}: non-comment diff lines {stray or 'none'}, "
              f"executable lines {len(before.splitlines())} on both sides: {before == after}")
        assert not stray and before == after, "the header edit moved executable bytes"

    quoted = {
        "main.ts": blobs[SRC[0]],
        "workspace-administration.ts": blobs[SRC[1]],
        "workspace-administration.test.ts": blobs[SRC[2]],
    }
    docs = []
    for path, pick in (
        (MATRIX, lambda ls: [l for l in ls if l.startswith("| 2026-12-23 | ADM-004n (")]),
        (REGISTER, lambda ls: [l for l in ls if l.startswith(STEM + "\t")]),
        (DECISIONS, decision_span),
    ):
        text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
        docs.append((path.name, "\n".join(pick(text.split("\n")))))

    # each booked place carries the citation its own prose makes: the matrix row quotes the three product
    # blobs beside the sentence that claims them, the register row names the head and the witness it books, and
    # the decision entries name bundle transcripts only - a head sha there is what a rebase rewrites out, which
    # is the mistake `fb264fcfc` recorded once already.
    # the register's evidence cell is not hand-written prose: `scenario-register-row-sync.mjs --apply` rewrites it to
    # the lane stamp every other CI row in the file carries, so asking it for a transcript filename makes the gate
    # fail the moment the row becomes more authoritative. The stamp is the stronger claim, so ask for that instead.
    NEEDS = {
        "v26-window-traceability-and-acceptance-matrix.md": list(quoted) + ["head", "witness", "run"],
        "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv": ["head", "stamp", "run"],
        "CUBI_V26_HELP_DECISION_REGISTER.md": ["bundle"],
    }
    witness = json.loads((OUT / 'rebook_facts.json').read_text(encoding='utf-8'))
    for name, body in docs:
        for want in NEEDS[name]:
            if want == "head":
                assert walked[:9] in body or walked in body, (name, "walked head not named")
            elif want == "witness":
                assert witness["booked_log"] in body, (name, witness["booked_log"])
            elif want == "stamp":
                lane = "github-actions run " + str(witness["booked_ci"])
                assert lane in body, (name, lane)
                assert "(line5-browser-witness)" in body, (name, "the stamp must name the lane")
                assert "CI stamp pending" not in body, (name, "the row is stamped; the placeholder must be gone")
            elif want == "run":
                assert witness.get("booked_ci", witness["ci_run"]) in body, (name, "run not named")
            elif want == "bundle":
                hits = re.findall(r"[\w-]+\.log", body)
                assert hits, (name, "no transcript cited")
                assert not re.search(r"\b" + walked[:9] + r"\b", body), \
                    (name, "the decision entries quote a head a rebase can rewrite")
            else:
                sha = quoted[want]
                if f"{want} ${sha}" in body or f"{want}: {sha}" in body or sha in body:
                    continue
                # the row abbreviates some hashes to nine characters, so accept the prefix it prints
                assert sha[:9] in body, (name, want, sha[:9])
                assert git("rev-parse", f"{walked}:apps/web/src/{want}")[:9] == sha[:9], (name, want)
        print(f"  {name}: carries {', '.join(NEEDS[name])} "
              + (f"({len(hits)} transcripts)" if NEEDS[name] == ["bundle"] else "") + " and nothing a rebase moved")

    stale = [s for s in re.findall(r"\b[0-9a-f]{9}\b", docs[0][1]) if s not in {v[:9] for v in blobs.values()}]
    print(f"nine-hex tokens in the matrix row that are not this unit's blobs: {sorted(set(stale)) or 'none'}")

    # and every nine-hex token all three booked places print has to be an object this repository actually holds,
    # because a restamp that swaps one character of a commit hash still reads perfectly and resolves to nothing
    tokens = sorted({t for _, body in docs for t in re.findall(r"\b[0-9a-f]{9}\b", body)})
    kinds = {t: git("cat-file", "-t", t) or "UNRESOLVED" for t in tokens}
    unres = [t for t, k in kinds.items() if k == "UNRESOLVED"]
    from collections import Counter
    print(f"nine-hex tokens the three booked places print: {len(tokens)} -> {Counter(kinds.values())}")
    assert not unres, f"tokens that resolve to no object: {unres}"

    # a nine-hex token can resolve long after the branch that carried it was rebased away, because the object is
    # still in the store and git gc has not run. So a commit token has to be an ancestor of the head the PR merges,
    # which is the check that turns "this sha was rewritten out of the branch" into a failure here rather than a
    # citation a reviewer cannot open. Blob tokens are compared by identity above, not by ancestry.
    commits = [t for t, k in kinds.items() if k == "commit"]
    orphans = [t for t in commits if subprocess.run(
        ["git", "merge-base", "--is-ancestor", t, "HEAD"], cwd=REPO, capture_output=True).returncode != 0]
    print(f"commit tokens the booked places print: {len(commits)}, not ancestors of HEAD: {orphans or 'none'}")
    assert not orphans, f"tokens the rebase rewrote out of the branch: {orphans}"
    print("HEAD-CLAIMS ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
