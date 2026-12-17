"""Annotate an abandoned queueing lane with numbers and clauses read back from its own log.

The carried7 annotator hard-coded one lane name, one head and one reason, which is fine for a single post-mortem and wrong
for the recurring case: a lane that is still queueing costs nothing to replace, and replacing it must leave a record that
says *why* it was replaced without inventing quantities. So every number here comes from the log being annotated (WAIT
lines, minutes queued, `WINDOW_OPEN` count, leg markers, the head it declared, whether main was inside it) and the reason
is a required argument rather than a remembered one.

The first version proved the numbers and still lied, because three *clauses* were fixed prose: it always said the lane was
"stopped by its owner while it was still queueing", always blamed "a stale tree", and always concluded "no marker was
owed" — so annotating `carried12`, whose own header says main was inside its head and whose readings reached 2.70 GB,
produced a note that contradicted the log one line above it. Now a clause is printed only when the log supports it, and
the floor sentence counts the readings that met it instead of asserting that none did.

Idempotent: a log that already carries a `NOTE … superseded` line is left alone.

Run: py -X utf8 annotate-superseded.py carried11 "main moved to eb71f9b38 with 9 product paths, so this head is stale"
     py -X utf8 annotate-superseded.py --selftest
"""
import datetime
import pathlib
import re
import sys

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
FLOOR = 2.66


def build_note(txt, reason, now):
    """The annotation line, assembled only from what this log states. Returns (note, facts)."""
    lines = [l for l in txt.split("\n") if l.strip()]
    stamps = re.findall(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) ", txt, re.M)
    waits = len(re.findall(r"^\S+Z WAIT ", txt, re.M))
    opens = txt.count("WINDOW_OPEN")
    legs = len(re.findall(r"^leg[A-G]_exit=", txt, re.M))
    nobin = len(re.findall(r"^leg[A-G]_NOBIN", txt, re.M))
    heads = re.findall(r"^head ([0-9a-f]{40}) dirty=(\w+)", txt, re.M)
    main_in = re.findall(r"^origin/main (\S+) inside this head: (\w+).*", txt, re.M)
    if len(heads) != 1:
        raise SystemExit("ABORT this lane declares %d head lines, expected exactly 1" % len(heads))
    minutes = 0
    if len(stamps) >= 2:
        f = datetime.datetime.strptime
        minutes = int((f(stamps[-1], "%Y-%m-%dT%H:%M:%SZ") - f(stamps[0], "%Y-%m-%dT%H:%M:%SZ")).total_seconds() // 60)
    low = [float(x) for x in re.findall(r"WAIT free=([\d.]+)GB", txt)]
    met = sum(1 for v in low if v >= FLOOR)
    facts = dict(head=heads[0][0], main_in=(main_in[0][1] if main_in else "?"), main_sha=(main_in[0][0][:9] if main_in else "?"),
                 minutes=minutes, waits=waits, opens=opens, legs=legs, nobin=nobin, met=met, readings=len(low),
                 lo=(min(low) if low else 0.0), hi=(max(low) if low else 0.0),
                 last=(lines[-1] if lines else ""))

    # Each clause below has a log condition. A clause without one is an assertion about a lane this file has not read.
    # Sentences, not fragments run together: joining clauses with a bare space made "…inside it: yes it queued 31 min…",
    # one unbroken clause in which a reader cannot tell where one measured fact ends and the next begins.
    why = ["NOTE %s superseded: %s." % (now, reason.rstrip("."))]
    why.append("This lane declared head %s; the log's own line says origin/main %s was inside it: %s."
               % (heads[0][0][:9], facts["main_sha"], facts["main_in"]))
    why.append("It queued %d min across %d WAIT lines, took %d RAM window%s, started %d leg%s and wrote %d NOBIN line%s; %s"
               % (minutes, waits, opens, "" if opens == 1 else "s", legs, "" if legs == 1 else "s",
                  nobin, "" if nobin == 1 else "s",
                  "so no `legX_exit=` marker was owed and none is claimed." if legs == 0 and opens == 0
                  else "so the markers this log does carry are the record of the work it actually did."))
    if low:
        why.append("Readings ranged %.2f-%.2f GB against the %.2f GB floor, %d of %d readings at or above it; the chain "
                   "releases on a streak, so readings that met the floor are not windows it declined."
                   % (facts["lo"], facts["hi"], FLOOR, met, len(low)))
    why.append("The floor was never lowered by this tool and no sibling process was touched by it.")
    if facts["main_in"] == "no":
        why.append("A queue whose head no longer carries main costs nothing to replace; a window spent on one does.")
    why.append("Last line: %r." % facts["last"][:70])
    return " ".join(why), facts


def check_claims(note, facts):
    """Re-read the numbers out of the finished sentence and compare them to what the log yields.

    Two claims are audited, because those are the two the first version got wrong: the window/leg/marker triple, and the
    floor sentence's range and its count of readings that met it. Returns (ok, detail); a missing clause is a failure, not
    a pass, so a template that stops printing its numbers cannot silently satisfy the guard.
    """
    problems = []
    triple = re.search(r"took (\d+) RAM windows?, started (\d+) legs? and wrote (\d+) NOBIN", note)
    if not triple:
        problems.append("the window/leg/NOBIN clause is not parseable")
    elif [int(x) for x in triple.groups()] != [facts["opens"], facts["legs"], facts["nobin"]]:
        problems.append("window/leg/NOBIN reads %s, log yields %s/%s/%s"
                        % (triple.groups(), facts["opens"], facts["legs"], facts["nobin"]))
    floor = re.search(r"Readings ranged ([\d.]+)-([\d.]+) GB against the ([\d.]+) GB floor, (\d+) of (\d+) readings at or above it", note)
    if floor:
        lo, hi, fl, met, tot = floor.group(1), floor.group(2), float(floor.group(3)), int(floor.group(4)), int(floor.group(5))
        if (lo, hi) != ("%.2f" % facts["lo"], "%.2f" % facts["hi"]):
            problems.append("range reads %s-%s GB, log yields %.2f-%.2f" % (lo, hi, facts["lo"], facts["hi"]))
        if met != facts["met"] or tot != facts["readings"]:
            problems.append("floor count reads %d of %d, log yields %d of %d" % (met, tot, facts["met"], facts["readings"]))
        if fl != FLOOR:
            problems.append("the note quotes a %.2f GB floor, this host calibrates %.2f" % (fl, FLOOR))
    elif facts["readings"]:
        problems.append("the log has %d readings but the note states no range" % facts["readings"])
    return (not problems), ("claims agree with the log: " + triple.group(0) if not problems else "; ".join(problems))


if "--selftest" in sys.argv:
    now = "2026-12-16T00:00:00Z"
    queue_only = ("start 2026-12-16T10:00:00Z tree=%s\nhead %s dirty=no\norigin/main abc123456 inside this head: yes\n"
                  % ("a" * 40, "4" * 40) + "".join("2026-12-16T10:%02d:00Z WAIT free=%.2fGB load=70%% floor=2.66 streak=0\n"
                                                  % (i, 2.70 if i == 3 else 1.20) for i in range(6)))
    stale = queue_only.replace("inside this head: yes", "inside this head: no")
    ran_legs = (queue_only + "WINDOW_OPEN free=2.90GB\n--- leg A pytest start 2026-12-16T10:06:00Z\nlegA_exit=0\n"
                "legB_NOBIN npm is not resolvable\n")
    empty = "start 2026-12-16T10:00:00Z tree=%s\nhead %s dirty=no\norigin/main abc1 inside this head: yes\n" % ("b" * 40, "5" * 40)
    cases = [
        ("main inside, 0 windows, a reading above the floor", queue_only,
         lambda n, f: ("was inside it: yes" in n and "no `legX_exit=` marker was owed" in n
                       and "1 of 6 readings at or above it" in n and "costs nothing to replace" not in n
                       and "still queueing because a queue on a stale tree" not in n),
         False),
        ("main outside the head", stale, lambda n, f: "costs nothing to replace" in n and "inside it: no" in n, False),
        ("a lane that ran legs", ran_legs,
         lambda n, f: ("the markers this log does carry" in n and "no `legX_exit=` marker was owed" not in n
                       and "started 1 leg and wrote 1 NOBIN line" in n), False),
        ("no WAIT readings at all", empty, lambda n, f: "Readings ranged" not in n, False),
        ("two head lines", queue_only + "head %s dirty=no\n" % ("9" * 40), None, True),
        ("no head line", "start x\n", None, True),
    ]
    bad = 0
    for label, text, judge, must_refuse in cases:
        try:
            n, f = build_note(text, "reason under test", now)
        except SystemExit as e:
            print("  %-9s %-46s refused: %s" % ("ok" if must_refuse else "PROBLEM", label, e))
            bad += 0 if must_refuse else 1
            continue
        if must_refuse:
            print("  %-9s %-46s accepted a log it should have refused" % ("PROBLEM", label))
            bad += 1
            continue
        ok = judge(n, f)
        bad += 0 if ok else 1
        print("  %-9s %-46s clauses agree with the log" % ("ok" if ok else "PROBLEM", label))
        if not ok:
            print("      | %s" % n[:400])
    # The audit itself must be able to fail, otherwise it is decoration. Each control edits one number in a note that was
    # built honestly and must now be convicted; the last control is a run-on clause, which is how the v2 text read.
    good, gf = build_note(queue_only, "reason under test", now)
    # "by" names the auditor that must convict, so a control cannot pass because an unrelated check tripped.
    drifts = [
        ("honest note as built", good, None),
        ("window count hand-raised to 1", good.replace("took 0 RAM windows", "took 1 RAM window"), "claims"),
        ("leg count hand-raised to 3", good.replace("started 0 legs", "started 3 legs"), "claims"),
        ("floor count hand-raised to 6 of 6", good.replace("1 of 6 readings", "6 of 6 readings"), "claims"),
        ("range hand-widened to 2.99 GB", good.replace("-2.70 GB", "-2.99 GB"), "claims"),
        ("floor quoted as 2.00 GB", good.replace("the 2.66 GB floor", "the 2.00 GB floor"), "claims"),
        ("the triple clause deleted", good.replace("took 0 RAM windows, started 0 legs and wrote 0 NOBIN lines", "no legs"), "claims"),
        ("run-on clause (v2 shape)", good.replace("inside it: yes. It queued", "inside it: yes it queued"), "sentence"),
        ("periods stripped (v2 join)", good.replace(". ", " "), "sentence"),
    ]
    for label, note, by in drifts:
        ok, detail = check_claims(note, gf)
        # Two shapes of the v2 defect: the run-on it actually produced, and a note that simply has no sentence boundaries.
        sentence_ok = "yes it queued" not in note and note.count(". ") >= 4
        if by is None:
            verdict_ok = ok and sentence_ok
        elif by == "claims":
            verdict_ok = (not ok) and note != good
        else:
            verdict_ok = (not sentence_ok) and ok
        bad += 0 if verdict_ok else 1
        print("  %-9s %-46s claims-audit=%-5s boundaries=%-5s %s"
              % ("ok" if verdict_ok else "PROBLEM", label, ok, sentence_ok, "" if verdict_ok else detail[:90]))
    # One tally for both loops: the first draft printed "states: 6" while fifteen judgement lines were on screen, which is
    # exactly the self-contradiction this tool is supposed to make impossible.
    print("selftest states: %d (%d clause + %d controls), problems: %d" % (len(cases) + len(drifts), len(cases), len(drifts), bad))
    print("VERDICT: %s" % ("ANNOTATOR STATES ONLY WHAT THE LOG SUPPORTS" if not bad else "ANNOTATOR CAN STILL LIE"))
    sys.exit(1 if bad else 0)

if len(sys.argv) < 3:
    raise SystemExit('usage: annotate-superseded.py <lane-name> "<reason>"')
name, reason = sys.argv[1], " ".join(sys.argv[2:])
# The runner writes `gates-2480-carriedN.log`; accepting the short lane name keeps the call identical to the watcher's.
LOG = LANE / ("%s.log" % name)
if not LOG.exists():
    LOG = LANE / ("gates-2480-%s.log" % name)
if not LOG.exists():
    raise SystemExit("ABORT no such lane log: %s" % LOG)
txt = LOG.read_text(encoding="utf-8", errors="replace")
if re.search(r"^NOTE \d{4}-.*superseded", txt, re.M):
    print("already annotated, nothing written: %s" % LOG.name)
    sys.exit(0)

note, facts = build_note(txt, reason, datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
LOG.write_text(txt.rstrip("\n") + "\n" + note + "\n", encoding="utf-8", newline="\n")
back = LOG.read_text(encoding="utf-8")
print("annotated %s (%d B -> %d B)" % (LOG.name, len(txt.encode("utf-8")), len(back.encode("utf-8"))))
print(note)
ok = bool(re.search(r"^NOTE \d{4}-.*superseded", back, re.M)) and back.count("superseded") == txt.count("superseded") + 1
# The note must not contradict the log it is appended to, so its numbers are parsed back out of the prose and compared to
# the counts the log yields. A tautology ("the clause came from these facts, so it agrees") proves nothing; this catches a
# template whose argument order drifts, which is how the first version's floor sentence started quoting the wrong range.
agree, detail = check_claims(note, facts)
cr = back.count("\r")
print("cross-check: %s | CR in file: %d" % (detail, cr))
ok = ok and agree and cr == 0
print("VERDICT:", "LANE ANNOTATED" if ok else "ANNOTATION NOT PROVEN")
sys.exit(0 if ok else 1)
