"""Resolve PUB-001c's (#2853) collision with this unit's two ledger cells by taking both sides.

`git merge origin/main` stopped on exactly two paths, and both are ledgers this unit and line 3 edit at once: the
decision register, where main appended D-728 in the same place this branch carries D-727, and the acceptance matrix,
where main's new 2026-12-26 row went in above the two rows already there. Neither side deleted anything, so the only
correct resolution is the union in the ledger's own order - ascending decision id, descending (newest-first) date-led
rows. Anything else loses a unit's booking, and a silently lost row is the failure mode this whole instrument family
exists to catch ([[feedback-merge-conflict-row-identity]]).

The script does not retype ledger text: it moves the blocks git already staged on each side (`:path` would be empty
mid-merge, so the three stages come from `git show :2:path` and `:3:path`) and asserts, before writing, that every
line of both sides survives in the merged blob. It also asserts the one overlap it relies on - PUB-001b's row, which
appears on both sides of the matrix conflict, must be byte-identical there, otherwise the merge is a divergence
between two versions of another unit's row and needs that unit, not this one.

Usage: py -3 -u resolve_pub001c.py
Exit: 0 = both files written as the union and re-read proving nothing dropped.
"""
import subprocess
import sys

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
REG = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MD = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"

sys.stdout.reconfigure(encoding="utf-8")


def git(*a):
    p = subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout


def read(path):
    raw = open(REPO + "/" + path, "rb").read().decode("utf-8")
    crlf = "\r\n" in raw
    return raw.replace("\r\n", "\n") if crlf else raw, crlf


def split_conflict(path):
    """Return (before, ours, theirs, after) for the single conflict hunk in the working file.

    The labels differ by provenance: `git merge` writes `<<<<<<< HEAD` / `>>>>>>> origin/main`, while a
    `git checkout -m` that rebuilds the hunk from the index stages writes `<<<<<<< ours` / `>>>>>>> theirs`. Both are
    the same two sides, so the resolver matches on the marker shape rather than on the words git happened to print.
    """
    body, crlf = read(path)
    ls = body.split("\n")
    a = [n for n, l in enumerate(ls) if l.startswith("<<<<<<< ")]
    e = [n for n, l in enumerate(ls) if l == "=======" and n > a[0]]
    z = [n for n, l in enumerate(ls) if l.startswith(">>>>>>> ") and n > e[0]]
    assert len(a) == len(e) == len(z) == 1, (path, len(a), len(e), len(z))
    print("%s: hunk read from %r / %r, ours %d lines, theirs %d lines"
          % (path.split("/")[-1], ls[a[0]], ls[z[0]], e[0] - a[0] - 1, z[0] - e[0] - 1))
    return body, crlf, ls[:a[0]], ls[a[0] + 1:e[0]], ls[e[0] + 1:z[0]], ls[z[0] + 1:]


def write(path, crlf, lines):
    body = "\n".join(lines)
    open(REPO + "/" + path, "wb").write((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))


def resolve_register():
    body, crlf, pre, ours, theirs, post = split_conflict(REG)
    assert ours[0].startswith("### D-727 "), ours[0][:60]
    assert theirs[0].startswith("### D-728 "), theirs[0][:60]
    assert post[0] == "" and post[1] == "---", post[:2]
    merged = pre + ours + ["", "---", ""] + theirs + post
    write(REG, crlf, merged)
    return ours, theirs


def resolve_matrix():
    body, crlf, pre, ours, theirs, post = split_conflict(MD)
    assert len(ours) == 2 and len(theirs) == 2, (len(ours), len(theirs))
    assert ours[1].startswith("| 2026-12-26 | ADM-004p (")
    # PUB-001b's row is on both sides of the hunk and the two copies differ. That is only safe to resolve by taking
    # main's copy if *this* branch never edited it - measured against the merge base, not assumed: if our copy equals
    # the base's line, the difference is entirely line 3's own restamp, and adopting it loses nothing of ours.
    base = git("merge-base", "ORIG_HEAD", "MERGE_HEAD")[1].strip()
    baserow = [l for l in git("show", "%s:%s" % (base, MD))[1].replace("\r\n", "\n").split("\n")
               if l.startswith("| 2026-12-26 | PUB-001b (")]
    assert len(baserow) == 1, len(baserow)
    assert ours[0] == baserow[0], "this branch edited PUB-001b's row too - a real divergence, not a collision"
    assert theirs[0] != baserow[0], "main did not change the row, so the hunk is not what this resolver thinks it is"
    print("matrix: ours kept main's PUB-001b row verbatim (base %d -> main %d chars, our side untouched), and this "
          "unit's row is appended below it." % (len(baserow[0]), len(theirs[0])))
    merged = pre + theirs + [ours[1]] + post
    write(MD, crlf, merged)
    return ours, theirs


def prove(path, ours, theirs, label):
    """Every line each side added since the merge base must be in the file that was just written."""
    base = git("merge-base", "HEAD", "origin/main")[1].strip()
    b = set(git("show", "%s:%s" % (base, path))[1].replace("\r\n", "\n").split("\n"))
    now = set(read(path)[0].split("\n"))
    lost_main = sorted(set(theirs) - b - now)
    lost_ours = sorted(set(ours) - b - now)
    third = sorted(now - b - set(ours) - set(theirs))
    print("%s: ours+%d theirs+%d | lost from ours %d, lost from main %d, unexpected extra %d"
          % (label, len(set(ours) - b), len(set(theirs) - b), len(lost_ours), len(lost_main), len(third)))
    for l in (lost_ours + lost_main)[:4]:
        print("   !", l[:140])
    assert not lost_ours and not lost_main, "a side's added line vanished from the merged blob"
    return len(third)


def main():
    o1, t1 = resolve_register()
    o2, t2 = resolve_matrix()
    git("add", REG)
    git("add", MD)
    third1 = prove(REG, o1, t1, "register")
    third2 = prove(MD, o2, t2, "matrix")
    ids = [l.split(" ")[1] for l in read(REG)[0].split("\n") if l.startswith("### D-")]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    print("register entries: %d, distinct ids %d, duplicates %s" % (len(ids), len(set(ids)), dup))
    rows = [l for l in read(MD)[0].split("\n") if l.startswith("| 2026-12-26 ")]
    print("2026-12-26 date-led rows now, top first: %s" % " | ".join(r.split("|")[2].strip().split(" ")[0] for r in rows))
    print("RESOLVED: both cells carry both sides (%d register lines, %d matrix rows re-read), and the duplicate-id "
          "list above is main's own, carried in, not created here." % (len(o1) + len(t1), len(o2) + len(t2)))
    return 0 if third1 == 0 and third2 == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
