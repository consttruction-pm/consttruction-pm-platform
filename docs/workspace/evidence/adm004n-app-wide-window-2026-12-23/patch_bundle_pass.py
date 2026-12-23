"""ADM-004n: name the pass log that actually exists, instead of the one the scratch directory no longer holds.

`bundle.py`'s KEEP carried `pass11.log` and the build-transcript reason cited it too, but the serial chain that
produced the generation this row books left `pass10.log`: its own first line prints `head=ae7d81b07` and the six exit
lines land between 12:33 and 12:46, which is exactly when `build_final.log`, `witness_final.log`,
`typecheck_final.log` and `plants_final.log` were written. A bundle that cites a missing file fails its own digest
pass, and a reason that points at a file a reviewer cannot open is the kind of silence this directory was built to
account for, so both names move to the transcript that ships.

Applied by: `py -3 patch_bundle_pass.py`, before `bundle.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/bundle.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    r'''    "ledgercensus.py", "bundle.py", "final_pass.sh", "resolve_top.py", "resolve_union.py", "pr_body.py",
    "pass11.log",
''',
    r'''    "ledgercensus.py", "bundle.py", "final_pass.sh", "resolve_top.py", "resolve_union.py", "pr_body.py",
    # the two edits to this instrument itself, so the file that ships is the file the bundle says it is
    "patch_bundle_ci.py", "patch_bundle_pass.py",
    # the serial chain that produced the local generation the row still cites, with the head it started at printed
    # on its own first line
    "pass10.log",
''',
    "keep-pass-log",
)

sub(
    r'''    (r"build\d*\.log", "superseded build transcripts of the same tree; the booked generation is build_final.log "
     "and pass11.log records the chain that produced it"),
    (r"pass\d+\.log", "the serial chain's driver transcript for an earlier pass, at a head the rebase rewrote"),
''',
    r'''    (r"build\d*\.log", "superseded build transcripts of the same tree; the local generation the row cites is "
     "build_final.log, and pass10.log records the chain that produced it"),
    (r"pass\d+\.log", "the serial chain's driver transcript for a pass this bundle does not book; each one prints "
     "the head it started at on its first line, and the booked chain ships beside them"),
''',
    "pass-log-reasons",
)

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("bundle.py names the pass log that ships")
