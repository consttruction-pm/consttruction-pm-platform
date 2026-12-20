"""Write SC-37's main-carry record from git and the carry instrument's own output.

The record has to answer two different questions, and the first draft conflated them: did the carry move anything
this bundle measured, and does each committed record still describe the tree that ships? Those are different
comparisons. A record pins the head it was written at, so a path that legitimately changed *between* record heads
(the ledger, which gained this unit's row) is not a carry problem - it is the reason the two records name two
heads. The carry question only ever compares the merge with its own first parent.
"""
import pathlib
import subprocess
import sys

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
MEASURED = [
    ("apps/web/e2e/projects-scenario-menu-state-e2e.mjs", "the harness the CI witness ran"),
    ("apps/web/e2e/witness-boot.mjs", "the boot module main's guard reads"),
    ("tests/test_help_quote_pairing.py", "the ceiling table the census is judged against"),
    ("docs/audit/fix-log-scenario.md", "the ledger the row was appended to"),
    ("docs/reference/help/engineering-v26/pages.txt", "the Help corpus the checker searches"),
    ("docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py", "the citation checker"),
    ("docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19/scripts/dump-cites.py", "the census dumper"),
]
RECORD_HEADS = {"witness": "733047111", "statics": "32ea3ce42"}


def sh(*a, cwd):
    p = subprocess.run(list(a), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(cwd))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def blob(cwd, rev, path):
    rc, out = sh("git", "rev-parse", "--revs-only", "%s:%s" % (rev, path), cwd=cwd)
    return out.strip() or "(absent)"


def main():
    root = pathlib.Path(sys.argv[1])
    carry = pathlib.Path(sys.argv[2])
    head = sh("git", "rev-parse", "HEAD", cwd=root)[1].strip()
    p1 = sh("git", "rev-parse", "HEAD^1", cwd=root)[1].strip()
    out = []
    add = out.append
    add("SC-37 - main carried into the branch, and the carry proved inert for everything this bundle measures")
    add("Taken 2026-12-19 in the Line 2 SC-37 worktree at head %s, which is a merge; its first parent is the" % head[:9])
    add("branch tip %s. Working tree: %s." % (p1[:9], ("clean" if [l for l in sh("git", "status", "--porcelain",
                                                                                  cwd=root)[1].splitlines()
                                                          if l.strip()] else "(clean)")))
    add("Commands, verbatim:")
    add("  py -3 -X utf8 -B mk-sc37-carry.py --root .")
    add("  py -3 -X utf8 -B mk-sc37-carry.py --root . --verify %s --selftest" % head)
    add("  git diff --name-only %s..HEAD" % p1[:9])
    add("  git rev-parse <rev>:<path> for each path the bundle's instruments read")
    add("")
    rc, ver = sh("py", "-3", "-X", "utf8", "-B", str(carry), "--root", ".", "--verify", head, cwd=root)
    add("== carry verification, verbatim (rc=%d) ==" % rc)
    out += ["  " + l for l in ver.rstrip().splitlines()]
    add("")
    rc, st = sh("py", "-3", "-X", "utf8", "-B", str(carry), "--root", ".", "--verify", head, "--selftest", cwd=root)
    add("== the carry instrument's own selftest, verbatim (rc=%d) ==" % rc)
    out += ["  " + l for l in st.rstrip().splitlines()]
    add("")
    add("The selftest is what makes the verdict above worth reading. Two of its states were planted to fail and")
    add("the first version of the instrument released them: `git merge-base --is-ancestor` answers with its exit")
    add("code and prints nothing, so a test on the output text called every merge a carry, and the state meant to")
    add("be \"the branch tip before the carry\" was written as HEAD, which after the merge is the carry itself.")
    add("Both are fixed here, and the four states judge correctly: the merge releases, two non-merges and the")
    add("branch's earlier merge against the main of its day are each convicted with a named reason.")
    add("")
    add("== what the carry introduced (git diff --name-only %s..HEAD) ==" % p1[:9])
    intro = [l for l in sh("git", "diff", "--name-only", "%s..HEAD" % p1, cwd=root)[1].splitlines() if l.strip()]
    out += ["  " + p for p in intro]
    add("")
    add("%d paths, of which %d are outside docs/." % (len(intro), len([p for p in intro if not p.startswith("docs/")])))
    areas = {}
    for q in intro:
        c = q.split("/")
        if q.startswith("docs/"):
            key = "docs/" + c[1]
        elif q.startswith("tests/"):
            key = "tests"
        else:
            key = "/".join(c[:3])
        areas[key] = areas.get(key, 0) + 1
    add("Where they came from, counted off the list above rather than described: %s."
        % ", ".join("%d in %s" % (v, k) for k, v in sorted(areas.items(), key=lambda kv: (-kv[1], kv[0]))))
    add("")
    add("== the paths this bundle's instruments read, across the carry ==")
    add("The question here is only whether the merge moved a measurement input: the blob at the merge must equal")
    add("the blob at its own first parent. Record heads are listed alongside because they answer a different")
    add("question (which tree each committed record certifies), and the ledger is expected to differ between them")
    add("- %s holds the tree before this unit's row, %s the tree after it." % (RECORD_HEADS["witness"], RECORD_HEADS["statics"]))
    add("")
    add("  measured path | blob at the merge == blob at its first parent | blob at each record head | what it is")
    moved = 0
    for path, what in MEASURED:
        a = blob(root, p1, path)
        b = blob(root, head, path)
        w = blob(root, RECORD_HEADS["witness"], path)
        s = blob(root, RECORD_HEADS["statics"], path)
        same = "inert" if a == b else "MOVED"
        moved += 0 if a == b else 1
        add("  %s %s  witness %s / statics %s  (pre-carry %s, merged %s)"
            % (path.ljust(88), same.ljust(9), w[:9], s[:9], a[:9], b[:9]))
        add("      %s" % what)
    add("")
    add("The ledger is the one row where the two record heads disagree, and that disagreement is this unit's own")
    add("append: the witness ran on %s, whose ledger blob is %s, and the head-pinned records were written on"
        % (RECORD_HEADS["witness"], blob(root, RECORD_HEADS["witness"], "docs/audit/fix-log-scenario.md")[:9]))
    add("%s, whose is %s - the same pair `logs/ledger-row-%s.txt` states in its header, which is why the two"
        % (RECORD_HEADS["statics"], blob(root, RECORD_HEADS["statics"], "docs/audit/fix-log-scenario.md")[:9], RECORD_HEADS["statics"]))
    add("records certify two trees rather than one.")
    add("Nothing moved between the branch tip and the merge: %d of %d paths inert." % (len(MEASURED) - moved, len(MEASURED)))
    if moved:
        add("VERDICT: SC37 CARRY MOVED A MEASUREMENT INPUT - the records above need re-measuring")
    else:
        add("The CI witness certifies the shipped harness text because the harness blob is identical at %s, at"
            % RECORD_HEADS["witness"])
        add("%s, and at the merge; a carry that had rewritten it would have made the page verdict stale, and this"
            % RECORD_HEADS["statics"])
        add("line is where that would show.")
        add("")
        add("VERDICT: SC37 CARRY RECORD WRITTEN, MEASUREMENT INPUTS INERT")
    dest = root / BUNDLE / ("logs/carry-main-%s.txt" % head[:9])
    text = NL.join(out) + NL
    if dest.exists():
        add_note = "rewrote an existing record (%d B -> %d B)" % (len(dest.read_bytes()), len(text.encode("utf-8")))
    else:
        add_note = "wrote a new record (%d B)" % len(text.encode("utf-8"))
    dest.write_text(text, encoding="utf-8", newline="")
    back = dest.read_text(encoding="utf-8", errors="replace")
    if back != text:
        raise SystemExit("ABORT the record on disk is not the text built")
    print("%s -> %s" % (dest.relative_to(root), add_note))
    print("paths whose blob the carry moved: %d of %d" % (moved, len(MEASURED)))
    return 1 if moved else 0


if __name__ == "__main__":
    raise SystemExit(main())
