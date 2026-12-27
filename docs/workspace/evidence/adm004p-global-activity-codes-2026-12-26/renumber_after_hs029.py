"""Move this unit's decision id off D-730, which main filled twice over while this branch was under review.

Measured before anything is written: after the merge of origin/main (`a32c03d42` #2863, `e3f4076b0` #2864) the register
carries `### D-730 ` three times - PUB-001e's entry, HS-029's entry, and this unit's. The first two are main's own
collision: #2864 took the id on 2026-12-27 and #2863 arrived after it still claiming the same one, so origin/main's
tip holds two entries under one id and no unit resolved it. That is neither this unit's contract to settle nor its
entry to rewrite, so both of main's blocks leave this run byte-for-byte identical to main's blobs, and only the third
moves. This is the fourth such collision in a row for ADM-004p: main took D-727 for PUB-001b, D-728 for PUB-001c and
D-729 for HS-028, and this unit moved 724 -> 727 -> 729 -> 730 to stay behind them; D-731 is the measured next free id.

Two entries cannot share an id while one of them is cited from shipped comments as `D-730 §N`: the citation resolves to
whichever entry a reader meets first, and here the three are hundreds of lines apart.

The rewrite is blame-scoped, not blind. For each file that carries a live citation, every line is compared with the
same file's blob on origin/main: a line that exists there is another unit's sentence - PUB-001e's gate touches
`src/construction_pm/` too - and stays byte-for-byte, while only lines this branch introduced are rewritten.
Historical sentences are protected as well: the entry records that its id went from D-724 to D-727 and later moves
name the pair that caused them, and rewriting a record of a past move is how a ledger starts lying.
`docs/workspace/evidence/**` and `docs/qa/tools/**` are out of scope entirely: those scripts are the record of the
bookings that already happened, not live citations.

After writing, the instrument proves: no register id is duplicated by this unit's doing and `### D-731 ` appears once;
BOTH of main's `### D-730 ` blocks are still byte-identical to main's blobs; every surviving D-730 mention under src/,
apps/ and tests/ is a line main owns; the acceptance row kept its four fields and followed the id; and the count of
shipped lines now citing the new id, which the entry quotes in prose, is re-measured.

Usage: py -3 -u renumber_after_hs029.py
Exit: 0 = the id moved everywhere it was live and nowhere else.
"""
import collections
import pathlib
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OLD_ID, NEW_ID = "D-730", "D-731"
REG = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MD = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
# The records of the earlier moves, which must keep reading true: the entry says its id went 724 -> 727, and a
# sentence naming any pair of the ids this unit has held is history, not a live citation of the id it holds now.
HISTORY = re.compile(r"D-7\d\d to D-7\d\d")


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


def entry_blocks(text, head):
    """Every block filed under one heading, so a duplicated id is seen as two blocks rather than one confusing match."""
    out, at = [], 0
    while True:
        i = text.find(head, at)
        if i < 0:
            return out
        nxt = re.search(r"^### D-\d+ ", text[i + len(head):], re.M)
        out.append(text[i:i + len(head) + (nxt.start() if nxt else len(text) - i - len(head))])
        at = i + len(head)


def main():
    free, ids = next_free_id()
    dup = sorted(("D-%d" % n) for n, c in collections.Counter(ids).items() if c > 1)
    print("measured: %d register ids, highest D-%d, next free D-%d, duplicated on the merged tree: %s"
          % (len(ids), max(ids), free, dup))
    assert NEW_ID == "D-%d" % free, "the chosen id is not the measured next free one"
    assert dup == ["D-730"], ("the collision this renumber answers is not the one it was written for", dup)
    mreg = blob("origin/main:" + REG)
    assert mreg is not None, "main's register is unreadable, so no line can be blamed to it"
    theirs = {h: entry_blocks(mreg, h) for h in ("### D-730 — PUB-001e", "### D-730 — HS-029")}
    assert all(len(v) == 1 for v in theirs.values()), {k: len(v) for k, v in theirs.items()}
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
    mine = [h for h, c in collections.Counter(heads).items() if c > 1]
    assert mine == ["### D-730 "], ("a duplicated id is left that is not main's own collision", mine)
    assert heads.count("### D-731 ") == 1, heads[-4:]
    for h, blocks in theirs.items():
        here = entry_blocks(reg, h)
        print("main's %s entry: %d chars here vs %d on main, identical: %s"
              % (h, len(here[0]) if here else -1, len(blocks[0]), here == blocks))
        assert here == blocks, "this renumber altered another line's %s entry" % h
    assert "### D-729 " in reg and "### D-728 " in reg and "### D-727 " in reg, \
        "main's earlier entries vanished in the rewrite"
    assert "ADM-004p" in entry_blocks(reg, "### D-731 ")[0], "the entry this unit moved is not the ADM-004p one"

    row = next(l for l in (REPO / MD).read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
               if l.startswith("| 2026-12-26 | ADM-004p ("))
    assert NEW_ID in row and OLD_ID not in row, "the acceptance row did not follow the id"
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
    print("RENUMBERED: this unit is %s, no register id is duplicated by this branch, main's two %s entries survived "
          "byte-for-byte, and the entry's own historical sentences about its earlier moves still read true."
          % (NEW_ID, OLD_ID))
    return 0


if __name__ == "__main__":
    sys.exit(main())
