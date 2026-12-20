"""Prove the evidence index's selftest actually discriminates.

The selftest ships with planted states, which is only worth reading if changing the instrument changes the verdict.
Each mutant below weakens one rule - the line-anchored marker test, the head column, the ancestry rule that settles
two records for one prefix, and the four halves of the move-attribution rule that separates this unit's edits from
another line's merge - and each has to come back red, with the untouched copy green and byte-identical in the same
run. How many states the selftest actually judged is in the transcript, not in this sentence.
"""
import pathlib
import subprocess
import sys

SRC = pathlib.Path(sys.argv[1])
DST = pathlib.Path(sys.argv[2])
base = SRC.read_text(encoding="utf-8")
MUTANTS = [
    ("the marker test falls back to a plain substring", '    if marker.startswith("VERDICT"):', "    if False:"),
    ("the head column is rendered empty",
     'lines += ["| `%s` | %s | `%s` |" % (a, b, c) for a, b, c in rows]',
     'lines += ["| `%s` | %s | `` |" % (a, b) for a, b, c in rows]'),
    ("two records for one prefix resolve to the alphabetically last",
     "        best = [c for c in picks if not any(o is not c and c[1] and o[1] and is_ancestor(gitroot, c[1], o[1])\n"
     "                                            for o in picks)]",
     "        best = sorted(picks, key=lambda c: c[0].name)[-1:]"),
    # The three below are the attribution rule, which only exists because main moved a shared harness file above
    # this unit's squash. Each one makes a different half of that rule stop working, and the selftest's two
    # attribution states have to see it.
    ("every move counts as this unit's own, so main's churn empties the table",
     "                    if owned:", "                    if True:"),
    ("no move counts as this unit's own, so a rewrite under a transcript releases",
     "                    if owned:", "                    if False:"),
    ("the attribution paragraph is dropped while the rows still release",
     "    for name, path, c9, subj in attributed:", "    for name, path, c9, subj in []:"),
    ("a landing squash is not recognised as this unit's work",
     "        mine = [(c, s) for c, s in coms if c in squashes or any(",
     "        mine = [(c, s) for c, s in coms if any("),
    # The rejection sentence used to print four reasons and a count. That count mutes records, which is the bug the
    # selftest's twin state now plants five of: restoring it has to be caught, or the fix is a preference.
    ("the rejected-record names go back behind a printed count",
     '                why += " (also rejected: %s)" % ", ".join(r.split(" ", 1)[0] for r in rejects[4:])',
     '                why += " (+%d more rejected)" % (len(rejects) - 4)'),
]
fails = 0
for name, old, new in MUTANTS:
    if base.count(old) != 1:
        print("BROKEN CONTROL %s: the anchor appears %d times, so nothing was planted" % (name, base.count(old)))
        fails += 1
        continue
    text = base.replace(old, new, 1)
    if text == base:
        print("BROKEN CONTROL %s: the replacement did not change the text" % name)
        fails += 1
        continue
    DST.write_text(text, encoding="utf-8", newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(DST), "--root", ".", "--selftest"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    verdict = [l for l in out.splitlines() if "VERDICT" in l or "Traceback" in l]
    if p.returncode == 0:
        print("BAD %s -> the mutant still released (rc=0) %s" % (name, verdict[-1:] or [""]))
        fails += 1
    else:
        print("OK  %s -> convicted (rc=%d) %s" % (name, p.returncode,
              (verdict[-1][:88] if verdict else out.strip()[:70])))
DST.write_text(base, encoding="utf-8", newline="")
p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(DST), "--root", ".", "--selftest"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
if p.returncode != 0:
    print("BAD the restored copy is red too, so the controls prove nothing about the mutants")
    print("    %s" % [l for l in (p.stdout or "").splitlines() if "BAD" in l][:2])
    fails += 1
else:
    # This host checks CRLF out of LF blobs, so a raw byte compare says "different" about a file that is the same
    # text. Normalise the line endings, and treat a real difference as a failure rather than printing a boolean
    # next to a sentence that contradicts it.
    same = DST.read_bytes().replace(b"\r\n", b"\n") == SRC.read_bytes().replace(b"\r\n", b"\n")
    print("%s the restored copy is green again and holds the source's text once line endings are normalised (%s)"
          % ("OK " if same else "BAD", same))
    if not same:
        fails += 1
print("controls: %d mutants planted, %d unconvicted" % (len(MUTANTS), fails))
print("VERDICT: %s" % ("SC37 INDEX CONTROLS PASS" if not fails else "SC37 INDEX CONTROLS RED (%d)" % fails))
sys.exit(1 if fails else 0)
