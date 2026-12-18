"""Append a measured superseded-note to the SC-33 prebuild lane log.

`sc33-prebuild.py` opens its log in append mode, so a relaunched lane writes under the dead one rather than over it. That
is good for history and dangerous for citation: a reader that takes "the last ARM line" or "the WAIT count" silently mixes
two lanes. So when a queueing lane is replaced, the replacement is recorded *in the file itself*, with every quantity read
back out of the text rather than remembered: minutes queued, WAIT lines, the floor readings that met 2.66 GB, windows
taken, legs started, and the head that lane declared.

The general carried-lane annotator (`merge-seq/annotate-superseded.py`) cannot be used here: it requires exactly one
`head <40-hex> dirty=` line, which is the heavy runner's shape, and the build lane declares `ARM head <9-hex> | floor ...`
instead. Rather than widen a proven instrument for a different log shape, this file reads the shape it is given.

Idempotent: a log whose tail already carries a note naming this lane's head is left alone.

Run: py -X utf8 annotate-prebuild-note.py <head> "<reason>"
     py -X utf8 annotate-prebuild-note.py --selftest
"""
import datetime
import pathlib
import re
import sys

LOG = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build\sc33-prebuild.log")
FLOOR = 2.66


def facts(txt):
    """Every quantity this note is allowed to state, read from the log text."""
    arms = re.findall(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) ARM head ([0-9a-f]{7,40}) \| floor ([\d.]+) \| ceiling (\d+) min",
                      txt, re.M)
    waits = re.findall(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) WAIT free ([\d.]+) GB", txt, re.M)
    readings = [float(v) for _s, v in waits]
    f = datetime.datetime.strptime
    minutes = 0
    if len(waits) >= 2:
        minutes = int((f(waits[-1][0], "%Y-%m-%dT%H:%M:%SZ") - f(waits[0][0], "%Y-%m-%dT%H:%M:%SZ")).total_seconds() // 60)
    return dict(arms=arms, waits=len(waits), minutes=minutes, readings=readings,
                met=sum(1 for v in readings if v >= FLOOR),
                lo=min(readings) if readings else 0.0, hi=max(readings) if readings else 0.0,
                opens=txt.count("WINDOW_OPEN"), legs=len(re.findall(r"^leg[A-G]_exit=", txt, re.M)),
                builds=len(re.findall(r"BUILD_DONE|VERDICT: BUILD", txt)),
                last=(waits[-1][0] if waits else (arms[-1][0] if arms else "")))


def build_note(txt, head, reason, now):
    d = facts(txt)
    mine = [a for a in d["arms"] if a[1].startswith(head)]
    if len(mine) != 1:
        raise SystemExit("ABORT the log declares %d ARM lines for head %s, expected exactly 1 — refusing to guess which "
                         "lane this note belongs to" % (len(mine), head))
    stamp, arm_head, floor, ceiling = mine[0]
    tail = re.findall(r"^NOTE \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z superseded %s\b" % arm_head, txt, re.M)
    if tail:
        return None
    note = ["NOTE %s superseded %s: %s." % (now, arm_head, reason.rstrip("."))]
    note.append("This lane armed at %s on head %s with the floor at %s GB and a ceiling of %s min."
                % (stamp, arm_head, floor, ceiling))
    note.append("It queued %d min across %d WAIT lines; %d reading(s) reached the floor, the lowest was %.2f GB and the "
                "highest %.2f GB." % (d["minutes"], d["waits"], d["met"], d["lo"], d["hi"]))
    if d["opens"] == 0:
        note.append("It took no RAM window, started no leg and printed no BUILD verdict, so nothing was spent and no "
                    "marker is owed on this head.")
    else:
        note.append("It took %d WINDOW_OPEN line(s), started %d leg(s) and printed %d BUILD verdict(s) before it was "
                    "replaced — those readings belong to this lane, not to the one that follows."
                    % (d["opens"], d["legs"], d["builds"]))
    note.append("Last line from this lane: %s." % d["last"])
    return " ".join(note)


def selftest():
    good = ("2026-12-17T16:53:13Z ARM head abc123456 | floor 2.66 | ceiling 600 min | build then spawn\n"
            "2026-12-17T16:53:17Z WAIT free 1.59 GB short 1.07 | waited 0 s\n"
            "2026-12-17T17:45:17Z WAIT free 2.43 GB short 0.23 | waited 3121 s\n")
    cases = [
        ("plain queueing lane", good, "abc123456", True),
        ("idempotence: note already present", good + "NOTE 2026-12-17T18:00:00Z superseded abc123456: replaced.\n",
         "abc123456", False),
        ("two lanes, asked about the older one", good + "2026-12-17T18:00:00Z ARM head def456789 | floor 2.66 | ceiling 600 min | build then spawn\n",
         "abc123456", True),
        ("unknown head must be refused", good, "999999999", "abort"),
        ("a lane that took a window says so", good + "2026-12-17T17:46:00Z WINDOW_OPEN free 2.70GB streak=2\n"
         "2026-12-17T17:50:00Z legB_exit=0\n", "abc123456", True),
    ]
    bad = 0
    for label, txt, head, expect in cases:
        try:
            note = build_note(txt, head, "test reason", "2026-12-17T18:30:00Z")
        except SystemExit as e:
            ok = expect == "abort"
            print("  %-40s abort as expected=%s (%s)" % (label, ok, str(e)[:60]))
            bad += 0 if ok else 1
            continue
        if expect == "abort":
            print("  %-40s RELEASED when it should have refused  <-- WRONG" % label)
            bad += 1
        elif (note is not None) != bool(expect):
            print("  %-40s note=%s, expected %s  <-- WRONG" % (label, note is not None, expect))
            bad += 1
        else:
            print("  %-40s %s" % (label, "ok" if note else "ok (left alone)"))
    if cases[1][0] and build_note(cases[1][1], cases[1][2], "x", "2026-12-17T18:30:00Z") is not None:
        print("  idempotence guard removed still writes  <-- WRONG")
        bad += 1
    n5 = build_note(cases[4][1], "abc123456", "x", "2026-12-17T18:30:00Z")
    if "no RAM window" in n5:
        print("  a windowed lane described as windowless  <-- WRONG")
        bad += 1
    print("selftest: %d states, %d wrong" % (len(cases) + 2, bad))
    print("VERDICT: %s" % ("PREBUILD NOTE SELFTEST FAIL" if bad else "PREBUILD NOTE SELFTEST PASS"))
    return 1 if bad else 0


if "--selftest" in sys.argv:
    sys.exit(selftest())
if len(sys.argv) < 3:
    raise SystemExit('usage: annotate-prebuild-note.py <head> "<reason>"')
head, reason = sys.argv[1], " ".join(sys.argv[2:])
txt = LOG.read_text(encoding="utf-8", errors="replace")
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
note = build_note(txt, head, reason, now)
if note is None:
    print("already annotated for %s, left alone" % head)
    sys.exit(0)
before = LOG.stat().st_size
with open(LOG, "ab") as fh:
    fh.write((note + "\n").encode("utf-8"))
after = LOG.stat().st_size
print(note)
print("APPENDED %d B (%d -> %d), CR in the new line: %d" % (after - before, before, after, note.count("\r")))
print("VERDICT: PREBUILD LANE ANNOTATED")
