"""Prove the SC-33 lane scripts report their own death, against mutants — not against the shipped files.

The #2480 queue taught the lesson twice: a lane that stops between two WAIT lines and leaves no stdout behind cannot be
cited, and the fix has to be demonstrated on a planted crash rather than asserted in a docstring. The same repair just
went into three SC-33 instruments — `run-gates-sc33.py` (DIED + traceback + `EXIT rc=` around `main()`), `sc33-prebuild.py`
and `sc33-watch.py` (an `sys.excepthook` that writes into the lane's own log, since both are started detached and their
console is nowhere) — and each is tested by copying the file with one inserted line, running the copy, and reading what the
copy left behind.

Three things are asserted per file, not one: the crash reaches the log, the log still closes with an EXIT line, and the
*real* lane paths were not touched (the mutants are re-pointed at a scratch folder, and the untouched sizes are what prove
that). Sibling lanes are never signalled; this script only spawns python on files under its own scratch dir.

Run: py -X utf8 prove-died-path-sc33.py
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
SCRIPTS = REPO / "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts"
GATES = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates")
SCR = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe\died-path-scratch")
SCR.mkdir(parents=True, exist_ok=True)
RAISE = "raise RuntimeError('planted: this lane died without a verdict')"

watched = {
    "real prebuild log": GATES / "sc33-witness-build/sc33-prebuild.log",
    "real watch log": GATES / "sc33-witness-build/sc33-watch.log",
    "gates lock": GATES / "sc33-gates.lock",
    "watch lock": GATES / "sc33-witness-build/sc33-watch.lock",
    "2480 lane log": GATES / "merge-seq/gates-2480-carried8.log",
}
before = {k: (p.stat().st_size if p.exists() else -1) for k, p in watched.items()}

CASES = [
    # (file, how to re-point it at the scratch folder, where the planted crash goes, indentation that spot needs,
    #  expected EXIT line, expected interpreter exit code)
    # The indent is load-bearing, and not in the way it first looks: an unindented `raise` after `def main():` is an
    # IndentationError, so the copy dies at import, writes nothing, and the proof would then be measuring its own
    # splice rather than the lane's death path.
    ("sc33-prebuild.py",
     lambda t: t.replace('GATES = Path(r"C:\\Users\\SAAM FF\\AppData\\Local\\cubi-gates\\sc33-witness-build")',
                         'GATES = Path(r"%s")' % (SCR / "prebuild-lane")),
     "sys.excepthook = _fatal\n", "", "EXIT rc=1", 1),
    ("sc33-watch.py",
     lambda t: t.replace('GATES = Path(r"C:\\Users\\SAAM FF\\AppData\\Local\\cubi-gates\\sc33-witness-build")',
                         'GATES = Path(r"%s")' % (SCR / "watch-lane")),
     "sys.excepthook = _fatal\n", "", "EXIT rc=1", 1),
    # The LOCK constant is module-level and the wrapper's `finally` unlinks it, so an unre-pointed mutant would remove a
    # live SC-33 queue lock from a host that has armed lanes running right now. Scratch-ward, always.
    ("run-gates-sc33.py",
     lambda t: t.replace('LOCK = Path(r"C:\\Users\\SAAM FF\\AppData\\Local\\cubi-gates\\sc33-gates.lock")',
                         'LOCK = Path(r"%s")' % (SCR / "mutant-gates.lock")),
     "def main():\n", "    ", "EXIT rc=9", 9),
]

results = []
for name, repoint, anchor, indent, want_exit, want_rc in CASES:
    src = (SCRIPTS / name).read_text(encoding="utf-8")
    if src.count(anchor) != 1:
        results.append((name, "SKIP", "anchor %r found %d times" % (anchor[:24], src.count(anchor))))
        continue
    mut = src if repoint is None else repoint(src)
    if repoint is not None and mut == src:
        results.append((name, "SKIP", "the re-point anchor (GATES/LOCK line) is no longer where this proof expects it"))
        continue
    mut = mut.replace(anchor, anchor + indent + RAISE + "\n", 1)
    if mut.count(RAISE) != 1:
        results.append((name, "SKIP", "the planted raise did not land exactly once"))
        continue
    mp = SCR / ("mutant-" + name)
    mp.write_text(mut, encoding="utf-8", newline="\n")
    lane_log = SCR / ("prebuild-lane/sc33-prebuild.log" if "prebuild" in name else
                      "watch-lane/sc33-watch.log" if "watch" in name else "heavy-gates.log")
    lane_log.parent.mkdir(parents=True, exist_ok=True)
    if lane_log.exists():
        lane_log.unlink()
    argv = [sys.executable, "-X", "utf-8", "-B", str(mp), str(lane_log)] if "run-gates" in name else \
        [sys.executable, "-X", "utf-8", "-B", str(mp)]
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                       cwd=str(SCR))
    txt = lane_log.read_text(encoding="utf-8", errors="replace") if lane_log.is_file() else ""
    last = [l for l in txt.rstrip("\n").split("\n") if l.strip()]
    # DIED, as the first word of a line — but "first word" differs by writer, and both are correct: the excepthook lanes
    # run their crash through `log()`, which prepends the ISO stamp, so the line reads `2026-…Z DIED unhandled …`, while
    # the runner's `emit()` takes the timestamp as an argument and writes `DIED 2026-… after N log lines`. What must hold
    # in both is that a grep of the lane finds a DIED marker instead of an absent line.
    checks = [("log exists", lane_log.is_file(), ""),
              ("DIED recorded", bool(re.search(r"^(?:\S+\s+)?DIED\b", txt, re.M)), ""),
              ("traceback recorded", "Traceback (most recent call last)" in txt, ""),
              ("planted frame named", "planted: this lane died without a verdict" in txt, ""),
              ("closes with %s" % want_exit, bool(last) and want_exit in last[-1], (last[-1][:40] if last else "(empty)")),
              ("python exit code %d" % want_rc, r.returncode == want_rc, "rc=%d" % r.returncode)]
    bad = [c[0] + (" (%s)" % c[2] if c[2] else "") for c in checks if not c[1]]
    results.append((name, "OK" if not bad else "FAIL", "; ".join(c[0] + "=" + ("y" if c[1] else "n") for c in checks)))
    for b in bad:
        print("  ! %s: %s" % (name, b))
    if r.returncode != want_rc:
        print("  ! %s rc %d, stderr tail: %s" % (name, r.returncode, (r.stderr or "")[-160:]))

untouched = [(k, before[k], p.stat().st_size if p.exists() else -1) for k, p in watched.items()]
for k, b0, b1 in untouched:
    if b0 != b1:
        print("  ! %s moved during the proof: %s -> %s B" % (k, b0, b1))
print("\n%-20s %-5s %s" % ("mutant", "verdict", "checks"))
for n, v, d in results:
    print("%-20s %-5s %s" % (n, v, d))
ok = all(v == "OK" for _n, v, _d in results) and all(b0 == b1 for _k, b0, b1 in untouched)
print("\nreal lane paths unchanged: %s" % all(b0 == b1 for _k, b0, b1 in untouched))
print("VERDICT: %s" % ("SC33 DEATH PATH PROVEN" if ok else "SC33 DEATH PATH NOT PROVEN"))
sys.exit(0 if ok else 1)
