"""Move this unit's decision id off D-727, which main gave to PUB-001b while the branch was under review.

Measured before anything is written: `### D-727 ` appears twice in the merged register - once as PUB-001b's entry,
which arrived with origin/main (e04129086, #2853), and once as this unit's. Line 3 restamped its own entry upward
from D-726 to D-727 in that same commit, which is why the duplicate D-726 measured on cc90f0341 is gone and a fresh
collision stands in its place. Two entries cannot share an id while one of them is cited from shipped comments as
`D-727 §N`: the citation resolves to whichever entry a reader meets first.

The rewrite is blame-scoped, not blind ([[feedback-blame-scoped-corrections]]). For each file that carries a live
citation, every line is compared with the same file's blob on origin/main: a line that exists there is another
unit's sentence and stays byte-for-byte (PUB-001b's heading, its shipped comments in `project_website*`, line 3's
two witness files), while only lines this branch introduced are rewritten. Historical sentences are protected too -
the entry records that its id moved from D-724 to D-727, and rewriting that record would make the sentence false.
`docs/workspace/evidence/**` and `docs/qa/tools/**` are out of scope entirely: those scripts are the record of the
bookings that already happened, not live citations.

After writing, the instrument proves: no duplicated `### D-` id remains; PUB-001b's entry is still byte-identical to
main's blob; every surviving D-727 mention under src/, apps/ and tests/ is a line main owns; the acceptance row kept
its four fields; and the count of shipped lines now citing the new id, which the entry quotes in prose, is re-measured.

Usage: py -3 -u renumber_after_pub001c.py
Exit: 0 = the id moved everywhere it was live and nowhere else.
"""
import collections
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OLD_ID, NEW_ID = "D-727", "D-729"
REG = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MD = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
HISTORY = re.compile(r"from D-724 to D-727")   # the record of the earlier move, which must stay true


def git(*a):
    p = subprocess.run(["git", *a], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout


def blob(ref_path):
    rc, out = git("show", ref_path)
    return None if rc else out.replace("\r\n", "\n")


def live_paths():
    """Tracked files with a live citation: the two ledgers plus shipped code and its tests."""
    rc, out = git("grep", "-l", OLD_ID, "--", "src", "apps", "tests")
    return [REG, MD] + sorted({p for p in out.split("\n") if p})


def next_free_id():
    ids = [int(m.group(1)) for m in re.finditer(r"^### D-(\d+) ",
            (REPO / REG).read_bytes().decode("utf-8").replace("\r\n", "\n"), re.M)]
    return max(ids) + 1, ids


def rewrite(path):
    raw = (REPO / path).read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    lines = raw.replace("\r\n", "\n").split("\n")
    main = blob("origin/main:" + path)
    main = set(main.split("\n")) if main is not None else set()
    hits = [n for n, l in enumerate(lines) if OLD_ID in l]
    keep_main = [n for n in hits if lines[n] in main]
    keep_hist = [n for n in hits if n not in keep_main and HISTORY.search(lines[n])]
    change = [n for n in hits if n not in keep_main and n not in keep_hist]
    out = list(lines)
    for n in change:
        out[n] = out[n].replace(OLD_ID, NEW_ID)
    body = "\n".join(out)
    (REPO / path).write_bytes((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))
    return len(hits), len(change), len(keep_main), len(keep_hist), [lines[n].strip()[:64] for n in keep_main]


def entry_block(text, head):
    a = text.index(head)
    nxt = re.search(r"^### D-\d+ ", text[a + 10:], re.M)
    return text[a:a + 10 + nxt.start()] if nxt else text[a:]


def main():
    free, ids = next_free_id()
    dup = sorted(("D-%d" % n) for n, c in collections.Counter(ids).items() if c > 1)
    print("measured: %d register ids, highest D-%d, next free D-%d, duplicated on the merged tree: %s"
          % (len(ids), max(ids), free, dup))
    assert NEW_ID == "D-%d" % free, "the chosen id is not the measured next free one"
    tot = ch = km = kh = 0
    for p in live_paths():
        h, c, k, hi, kept = rewrite(p)
        tot += h
        ch += c
        km += k
        kh += hi
        print("   %-56s %d lines, %d rewritten (ours), %d kept as main's sentence, %d kept as history"
              % (p, h, c, k, hi))
        for l in kept[:2]:
            print("        kept: %s" % l)
    print("total: %d occurrences seen, %d rewritten, %d main-owned untouched, %d historical untouched"
          % (tot, ch, km, kh))

    reg = (REPO / REG).read_bytes().decode("utf-8").replace("\r\n", "\n")
    heads = [m.group(0) for m in re.finditer(r"^### D-\d+ ", reg, re.M)]
    dup2 = sorted(i for i, c in collections.Counter(heads).items() if c > 1)
    assert not dup2, "the register still duplicates an entry id: %s" % dup2
    assert heads.count("### D-729 ") == 1 and heads.count("### D-727 ") == 1, heads[-4:]
    pub = entry_block(reg, "### D-727 ")
    mreg = blob("origin/main:" + REG)
    pub_main = entry_block(mreg, "### D-727 ")
    print("PUB-001b's D-727 entry: %d chars here vs %d on main, identical: %s"
          % (len(pub), len(pub_main), pub == pub_main))
    assert pub == pub_main, "this resolver altered another line's entry"
    assert "### D-728 " in reg, "main's PUB-001c entry vanished in the rewrite"

    row = next(l for l in (REPO / MD).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
               if l.startswith("| 2026-12-26 | ADM-004p ("))
    assert NEW_ID in row, "the acceptance row kept the old id"
    assert len(row.split("|")) - 2 == 4, "the row changed shape"

    rc, left = git("grep", "-n", OLD_ID, "--", "src", "apps", "tests")
    left = [l for l in left.split("\n") if l.strip()]
    not_main = []
    for l in left:
        p, n, txt = l.split(":", 2)
        b = blob("origin/main:" + p)
        if b is None or txt.strip() not in set(x.strip() for x in b.split("\n")):
            not_main.append(l)
    print("surviving %s mentions under src/apps/tests: %d, of which main owns every one: %s"
          % (OLD_ID, len(left), not not_main))
    for l in left[:4]:
        print("   ", l[:110])
    assert not not_main, "a live citation of the old id is still ours: %s" % not_main[:3]

    rc, hits = git("grep", "-c", NEW_ID, "--", "src", "apps")
    ship_files = [l.split(":")[0] for l in hits.split("\n") if l.strip()]
    rc, hits2 = git("grep", "-n", NEW_ID, "--", "src", "apps")
    ship_lines = [l for l in hits2.split("\n") if l.strip()]
    rc, hits3 = git("grep", "-n", NEW_ID, "--", "tests")
    test_lines = [l for l in hits3.split("\n") if l.strip()]
    print("re-measured: %d shipped lines across %d files under src/ and apps/ cite %s; %d test lines cite it"
          % (len(ship_lines), len(ship_files), NEW_ID, len(test_lines)))
    print("RENUMBERED: this unit is %s, no register id is duplicated, main's %s entry survived byte-for-byte, and "
          "the entry's own historical sentence about D-724 to D-727 still reads true." % (NEW_ID, OLD_ID))
    return 0


if __name__ == "__main__":
    sys.exit(main())
