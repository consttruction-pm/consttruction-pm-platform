"""Judge the carry record's push/leg sentence against planted lane folders.

`carry-2480-main.py` used to close its record with "not yet pushed at the time of writing; no gate leg has run", a
sentence written from nothing. It now reads origin and reads the lane logs — which means it can be wrong in new ways: it
could count a lane that died at four markers as a measured head, honour a superseded lane that happens to carry seven
markers, or credit a lane that declares a different head. Each of those is planted here and must be judged.

The two functions are exec'd from the shipped file's own text rather than restated, with `git` and `LANE` pointed at
stubs, so a change to the shipped source is what gets judged (and a mutant of it is shown to fail).

Run: py -X utf8 selftest-carry-record.py
"""
import pathlib
import re
import sys
import tempfile

# Parked as committed evidence next to the record it justifies; a redirected print() on Windows writes CRLF and the
# staging tool refuses a CR-carrying source, so the instrument pins its own stdout to LF.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")

SRC = pathlib.Path(__file__).with_name("carry-2480-main.py").read_text(encoding="utf-8")
a = SRC.index("def remote_of(sha):")
b = SRC.index('git("fetch", "origin", "--quiet")')
if a < 0 or b <= a:
    raise SystemExit("ABORT cannot splice the two helpers out of %s" % SRC)
body = SRC[a:b]

SHA = "1" * 40
OTHER = "2" * 40
HEADERS = {"head %s dirty=no" % SHA, "head-at-fire %s tree=abc123 dirty=no" % SHA}
FULL7 = "".join("leg%s_exit=0\n" % c for c in "ABCDEFG")


class FakeLane:
    """Not used: the planted logs are written to a real temporary folder instead.

    The first version returned `pathlib.Path("z")/name` handles, and the shipped helper's `p.read_text()` raised OSError
    on every one of them, so the sentence reported "no lanes naming it" for a folder full of them. A stub has to be
    readable, not merely nameable, so the plants are now real files read by real code.
    """


def plant(files):
    d = pathlib.Path(tempfile.mkdtemp(prefix="carrylanes-"))
    for n, text in files.items():
        (d / n).write_text(text, encoding="utf-8", newline="\n")
    return d


def build(files, pushed):
    ns = {"re": re, "pathlib": pathlib, "LANE": plant(files),
          "BRANCH": "line2/x", "git": (lambda *x, **k: SHA if pushed else "0" * 40)}
    exec(compile(body, "spliced-carry-helpers", "exec"), ns)
    return ns["push_and_leg_state"](SHA)


CASES = [
    ("no lanes at all", {}, False, lambda s: "lanes naming it" not in s and "no gate leg has run" in s
                                             and "not yet pushed" in s),
    ("lane with seven markers", {"gates-2480-carried1.log": "\n".join(sorted(HEADERS)) + "\n" + FULL7},
     True, lambda s: "a seven-marker gate lane has measured it" in s and "origin carries" in s),
    ("lane that died at four markers",
     {"gates-2480-carried9.log": "head %s dirty=no\n" % SHA + "legA_exit=0\nlegB_exit=0\nlegC_exit=0\nlegD_exit=0\n"},
     True, lambda s: "no gate leg has run" in s and "4 markers" in s),
    ("superseded lane with seven markers",
     {"gates-2480-carriedX.log": "head %s dirty=no\n%s\nNOTE 2026-12-16T14:12Z superseded: annotation\n" % (SHA, FULL7)},
     True, lambda s: "no gate leg has run" in s and "superseded" in s),
    ("lane naming a different head",
     {"gates-2480-carriedZ.log": "head %s dirty=no\n%s" % (OTHER, FULL7)}, True,
     lambda s: "lanes naming it" not in s and "no gate leg has run" in s),
    ("two lanes, one dead one complete",
     {"gates-2480-carried9.log": "head %s dirty=no\nlegA_exit=0\n" % SHA,
      "gates-2480-carried10.log": "head %s dirty=no\n%s" % (SHA, FULL7)}, False,
     lambda s: "a seven-marker gate lane has measured it" in s and "not yet pushed" in s),
    ("only a head-at-fire line declares it",
     {"gates-2480-carriedK.log": "head-at-fire %s tree=deadbeef dirty=no\n%s" % (SHA, FULL7)}, True,
     lambda s: "a seven-marker gate lane has measured it" in s),
    ("six markers is not seven",
     {"gates-2480-carriedL.log": "head %s dirty=no\n%s" % (SHA, FULL7.replace("legG_exit=0\n", ""))}, True,
     lambda s: "no gate leg has run" in s and "6 markers" in s),
]

fails = []
for name, files, pushed, judge in CASES:
    try:
        got = build(files, pushed)
    except Exception as exc:
        fails.append("%s raised %s: %s" % (name, type(exc).__name__, exc))
        print("%-34s FAIL raised %s" % (name, exc))
        continue
    ok = judge(got)
    print("%-34s %s  %s" % (name, "OK" if ok else "FAIL", got[:150]))
    if not ok:
        fails.append(name)

# Mutant control: the planted states have to be able to fail. Strip the superseded carve-out from the spliced text and
# require the dead-but-complete lane to be *credited* by the broken version — that is what proves this test and the
# shipped rule are about the same thing.
if body.count("if m == 7 and not s") != 1:
    raise SystemExit("ABORT the shipped helper no longer has the superseded carve-out to mutate")
mut = body.replace('if m == 7 and not s', 'if m == 7')
ns = {"re": re, "pathlib": pathlib, "LANE": plant(CASES[3][1]), "BRANCH": "line2/x",
      "git": (lambda *x, **k: SHA)}
exec(compile(mut, "mutant", "exec"), ns)
mut_said = ns["push_and_leg_state"](SHA)
teeth = "a seven-marker gate lane has measured it" in mut_said
print("mutant control: with the carve-out removed the dead lane is credited: %s -> %s"
      % ("yes, so the shipped carve-out is the only thing refusing it" if teeth else "NO, this state has no teeth",
         mut_said[:120]))
if not teeth:
    fails.append("mutant control: the superseded state does not distinguish the shipped rule from the broken one")

print("VERDICT: %s" % ("CARRY RECORD SENTENCE JUDGES" if not fails else "CARRY RECORD SENTENCE WRONG: %s" % fails))
sys.exit(0 if not fails else 1)
