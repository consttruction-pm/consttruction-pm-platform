#!/usr/bin/env python3
"""Re-derive path:line cites in a verdict/ledger table after a code move, and prove the re-derivation.

CB-62a moved lines in three of the files its Chapter-2 toolbar rows cite, which invalidates every
``path:line`` leg that points below the move (the owner's standing rule: a change that moves code re-pins
its own citations). Retyping ~90 legs by hand is how a register drifts, so the sweep is done from the
difflib alignment of the scored code base against the tree, and this tool is the check on that sweep.

    python3 docs/qa/tools/v26-help-parity-audit/cite-alignment-check.py \
        --code-base=58bc5f3a6 --rows-base=<ref with the pre-sweep table> \
        --rows=docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv \
        --filter='toolbar-rails-v26.mjs records' \
        --files=workspace-toolbar-config.ts:apps/web/src/workspace-toolbar-config.ts,...

A leg is legal when it is unchanged or when the alignment lands the old line on the new one, for the start
and the end of a range alike. A row whose leg count differs between the two tables is not silently dropped:
it is reported as a shape change for a human to read, because that is the row where cites were added or
removed rather than moved, and a counter that only checks unchanged rows proves nothing about them.

Negative control (the tool issues a proof, so it must be shown able to fail):

    ... cite-alignment-check.py <same args> --plant

plants a leg shifted by three lines and a range whose end was dropped, and exits non-zero unless the same
checker flags both.
"""
import argparse
import difflib
import io
import re
import subprocess
import sys

HEAD_CITE = re.compile(r"([A-Za-z0-9_.-]+\.(?:ts|mjs)):(\d+)(?:-(\d+))?")
LEG = re.compile(r"((?:/|,\s+|and\s+)\s*:\s*)(\d+)(?:-(\d+))?")


def show(rev, path):
    p = subprocess.run(["git", "show", "%s:%s" % (rev, path)], capture_output=True)
    if p.returncode:
        return None
    return p.stdout.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")


def align(old, new):
    m = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                m[i1 + k] = j1 + k
    return m


def legs(line, known):
    out = []
    for m in HEAD_CITE.finditer(line):
        name = m.group(1)
        if name not in known:
            continue
        out.append((name, int(m.group(2)), int(m.group(3)) if m.group(3) else None))
        seg = line[m.end():]
        p = 0
        while True:
            lm = LEG.match(seg, p)
            if not lm:
                break
            out.append((name, int(lm.group(2)), int(lm.group(3)) if lm.group(3) else None))
            p = lm.end()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-base", required=True)
    ap.add_argument("--rows-base", required=True)
    ap.add_argument("--rows", required=True)
    ap.add_argument("--filter", required=True, help="only rows containing this substring are audited")
    ap.add_argument("--files", required=True, help="basename:repo/path[,basename:repo/path...]")
    ap.add_argument("--plant", action="store_true")
    a = ap.parse_args()

    paths = dict(x.split(":", 1) for x in a.files.split(","))
    files = {}
    for name, path in paths.items():
        old, new = show(a.code_base, path), show("HEAD", path)
        if old is None or new is None:
            raise SystemExit("cannot load %s at %s or HEAD" % (path, a.code_base))
        files[name] = (old, new, align(old, new))
    # The loader must be able to fail loudly: a map built from two empty files aligns nothing and reports
    # every cite as unchanged, which is the shape of a proof tool that proves nothing.
    if all(len(v[0]) < 10 for v in files.values()):
        raise SystemExit("every code file read under 10 lines; the path map is wrong")

    before = show(a.rows_base, a.rows)
    if before is None:
        raise SystemExit("cannot read %s at %s" % (a.rows, a.rows_base))
    after = io.open(a.rows, "rb").read().decode("utf-8").replace("\r\n", "\n").split("\n")

    def run(rows_after, label):
        if len(before) != len(rows_after):
            print("%s: row count changed %d -> %d" % (label, len(before), len(rows_after)))
        checked = moved = bad = shape = 0
        for n, (b, x) in enumerate(zip(before, rows_after), 1):
            if a.filter not in b and a.filter not in x:
                continue
            lb, lx = legs(b, files), legs(x, files)
            if len(lb) != len(lx):
                print("%s: row %d changed shape (%d legs -> %d); read its cites by hand" % (label, n, len(lb), len(lx)))
                shape += 1
                continue
            for (nb, ib, jb), (na, ia, ja) in zip(lb, lx):
                checked += 1
                if nb != na:
                    print("%s: row %d changed cite target %s -> %s" % (label, n, nb, na))
                    bad += 1
                    continue
                mp = files[nb][2]

                def aligned(x_, y_):
                    return x_ == y_ or ((x_ - 1) in mp and mp[x_ - 1] == y_ - 1)

                end_ok = (jb is None and ja is None) or (jb is not None and ja is not None and aligned(jb, ja))
                if not aligned(ib, ia) or not end_ok:
                    print("%s: row %d: %s:%d%s -> :%d%s is not where %s aligns it" % (
                        label, n, nb, ib, "-%d" % jb if jb else "", ia, "-%d" % ja if ja else "", a.code_base))
                    bad += 1
                    continue
                if ib != ia:
                    moved += 1
        print("%s: rows_scanned=%d legs_checked=%d legs_moved=%d shape_changed_rows=%d bad=%d" % (
            label, sum(1 for b, x in zip(before, rows_after) if a.filter in b or a.filter in x),
            checked, moved, shape, bad))
        return bad

    if a.plant:
        # Two corruptions of the committed table, both the mistakes a careless sweep actually makes. They are
        # taken from the audited legs themselves so a plant can never land on a file this check ignores.
        def pick(want_end):
            for i, l in enumerate(after):
                if a.filter not in l:
                    continue
                for (nm, st, en) in legs(l, files):
                    if (en is not None) == want_end:
                        return i, nm, st, en
            return None

        one = pick(False) or pick(True)
        if not one:
            raise SystemExit("nothing to plant: the filter matched no leg in the mapped files")
        hit, nm, st, en = one
        shifted = list(after)
        needle = "%s:%d" % (nm, st) + ("-%d" % en if en else "")
        if shifted[hit].count(needle) < 1:
            raise SystemExit("plant anchor %r vanished" % needle)
        shifted[hit] = shifted[hit].replace(needle, "%s:%d" % (nm, st + 3) + ("-%d" % en if en else ""), 1)
        print("PLANT-1 row %d: %s -> +%d" % (hit + 1, needle, 3))
        b1 = run(shifted, "CONTROL-1 leg shifted by three lines")
        two = pick(True)
        if not two:
            raise SystemExit("nothing to plant: the table has no ranged cite in the mapped files")
        hit2, nm2, st2, en2 = two
        dropped = list(after)
        needle2 = "%s:%d-%d" % (nm2, st2, en2)
        dropped[hit2] = dropped[hit2].replace(needle2, "%s:%d" % (nm2, st2), 1)
        print("PLANT-2 row %d: %s -> :%d (end dropped)" % (hit2 + 1, needle2, st2))
        b2 = run(dropped, "CONTROL-2 range end dropped")
        ok = b1 > 0 and b2 > 0
        print("CONTROL %s (shift=%d drop=%d)" % ("PASS" if ok else "FAIL", b1, b2))
        return 0 if ok else 1

    return 0 if run(after, "RESULT") == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
