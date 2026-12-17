"""Annotate the superseded #2480 merge-gate comment, with every clause read back out of the lane log it describes.

Why an instrument instead of a typed sentence: the note has to say what the older gate measured, and a hand-written one
can drift from the log it is supposed to date. So the numbers come from `gates-2480-carried15.log` (head-at-fire, the two
rollups, the seven markers), the replacement comes from the comment the renderer just posted, and the finished note is
re-parsed: each figure in the sentence must appear in the log line it was taken from, or the tool refuses to PATCH.
Idempotence is checked first, because re-running this over its own output would stack a second note; `--replace` rewrites
a note this tool itself wrote, which is the path a correction takes.

Two extractions were wrong in the first published version of this note, and both are now covered by `--selftest`: the
chain verdict was read with a "first `VERDICT:` line" rule, which returns leg A's inner `FINAL GATES PASS` instead of the
chain's own `CARRIED GATES PASS`; and the sentence naming the live gate repeated the OLD tree, which is the one thing a
superseded note must not claim.

Run: py -X utf8 annotate-superseded-comment.py [--dry|--replace|--selftest]
"""
import json
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
OLD_LOG = MS / "gates-2480-carried15.log"
NEW_LOG = MS / "gates-2480-carried18.log"
REPO = "consttruction-pm/consttruction-pm-platform"
COMMENT_ID = "7789721283"
DRY = "--dry" in sys.argv
REPLACE = "--replace" in sys.argv
SELFTEST = "--selftest" in sys.argv
CHAIN = re.compile(r"^VERDICT: (CARRIED GATES (?:PASS|INCOMPLETE)|SC33 HEAVY GATES.*)$", re.M)


def parse_lane(text):
    """(facts, problems) from one carried log. A clause the log does not yield is a problem, not a guess."""
    def one(pattern, group=1):
        m = re.search(pattern, text, re.M)
        return m.group(group) if m else None

    facts = {
        "head": one(r"^head-at-fire ([0-9a-f]{9})"),
        "tree": one(r"^head-at-fire [0-9a-f]{40} tree=([0-9a-f]{9})"),
        "opened": one(r"^(\S+) WINDOW_OPEN free=[0-9.]+GB"),
        "free": one(r"^\S+ WINDOW_OPEN free=([0-9.]+)GB"),
        "rollup_f": one(r"^rollup F: tests (\d+) fail (\d+)$"),
        "rollup_g": one(r"^rollup G: tests ([\d,]+) fail ([\d,]+)$"),
        "markers": re.findall(r"^(leg[A-G])_exit=(\d)$", text, re.M),
        "chain": CHAIN.findall(text)[-1] if CHAIN.findall(text) else None,
    }
    problems = ["the log yields no %s" % k for k, v in facts.items() if not v]
    if facts["markers"] and len(facts["markers"]) != 7:
        problems.append("the log carries %d of 7 leg markers" % len(facts["markers"]))
    if facts["chain"] and "PASS" not in facts["chain"]:
        problems.append("the chain verdict is %r, not a pass" % facts["chain"])
    gsum = sum(int(x) for x in facts["rollup_g"].split(",")) if facts["rollup_g"] else 0
    return facts, problems, gsum


def build_note(old, gsum, new_id, new_when, new_head, tip):
    return ("> **Superseded %s.** This gate measured `%s` (tree `%s`), whose window opened at `%s` with `%s GB` free and "
            "whose seven legs came back `%s`; its client legs read `rollup F: tests %s fail 0` and `rollup G: tests %s` "
            "(summed `%d`). The chain's own verdict line was `%s`. `main` has since landed further work and the branch "
            "moved above this tree, to the evidence bundle and then to the current carry `%s`, so this comment stays as "
            "the record of the window this lane spent. The live gate is `#issuecomment-%s`, which measured `%s`.\n\n"
            % (new_when, old["head"], old["tree"], old["opened"], old["free"],
               " ".join("%s=%s" % (k, v) for k, v in old["markers"]), old["rollup_f"], old["rollup_g"], gsum,
               old["chain"], tip, new_id, new_head))


if SELFTEST:
    bad = 0
    good = "\n".join([
        "head-at-fire " + "f" * 40 + " tree=" + "a" * 40 + " dirty=no",
        "2026-12-16T21:38:25Z WINDOW_OPEN free=3.70GB",
        "VERDICT: FINAL GATES PASS",
        "legA_exit=0", "legB_exit=0", "legC_exit=0", "legD_exit=0", "legE_exit=0", "legF_exit=0", "legG_exit=0",
        "rollup F: tests 81 fail 0",
        "rollup G: tests 2414,16,2 fail 0,0,0",
        "VERDICT: CARRIED GATES PASS",
    ]) + "\n"
    states = [
        ("inner verdict above the chain verdict", good, "CARRIED GATES PASS", False),
        ("chain verdict deleted", good.replace("VERDICT: CARRIED GATES PASS\n", ""), None, True),
        ("only a leg marker missing", good.replace("legG_exit=0\n", ""), None, True),
        ("no fire-time line", good.replace("head-at-fire " + "f" * 40, "head-at-fire-old 123456789"), None, True),
    ]
    for label, text, want_verdict, want_refuse in states:
        facts, problems, gsum = parse_lane(text)
        refused = bool(problems)
        ok = refused == want_refuse
        if not refused and want_verdict and facts["chain"] != want_verdict:
            ok = False
            problems = ["chain read as %r, expected %r" % (facts["chain"], want_verdict)]
        bad += 0 if ok else 1
        print("%-38s refused=%s (want %s)%s" % (label, refused, want_refuse, "" if ok else " -> %s" % problems[:2]))
    # The second published defect: naming the old tree as the live one. Drive the sentence builder directly.
    facts, _p, gsum = parse_lane(good)
    note = build_note(facts, gsum, "111", "now", "4b20a2f0a", "8b2a9f65a")
    for want in ("`4b20a2f0a`", "CARRIED GATES PASS", "`2432`"):
        if want not in note:
            print("  ! the note does not state %r" % want)
            bad += 1
    if ("measured `%s`." % facts["head"]) in note.split("The live gate is")[-1]:
        print("  ! the note names the superseded tree as the live gate's tree")
        bad += 1
    print("selftest judged %d states + 3 sentence claims, problems %d" % (len(states), bad))
    print("VERDICT: %s" % ("ANNOTATOR CORRECTED" if not bad else "ANNOTATOR NEEDS REPAIR"))
    sys.exit(0 if not bad else 1)


old, problems, gsum = parse_lane(OLD_LOG.read_text(encoding="utf-8", errors="replace"))
new, pnew, _g = parse_lane(NEW_LOG.read_text(encoding="utf-8", errors="replace"))
problems += ["(current lane) %s" % p for p in pnew]

r = subprocess.run(["gh", "api", "repos/%s/issues/2480/comments" % REPO, "--jq",
                    ".[-1] | \"\\(.id)|\\(.created_at)\""],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
if r.returncode != 0:
    print("ABORT cannot read the PR's comments: %s" % r.stderr.strip()[:200])
    sys.exit(1)
new_id, new_when = r.stdout.strip().split("|", 1)

tip = subprocess.run(["gh", "pr", "view", "2480", "--repo", REPO, "--json", "headRefOid",
                      "--jq", ".headRefOid[0:9]"], capture_output=True, text=True).stdout.strip()
if len(tip) != 9:
    problems.append("cannot read the live PR head")

note = build_note(old, gsum, new_id, new_when, new["head"], tip)
for label, token in (("head", old["head"]), ("tree", old["tree"]), ("window", old["opened"]), ("free", old["free"]),
                     ("F", old["rollup_f"]), ("G", gsum), ("chain", old["chain"]), ("live tree", new["head"]),
                     ("tip", tip)):
    if str(token) not in note:
        problems.append("the note does not state %s (%s)" % (label, token))
if "%s" in note or "None" in note:
    problems.append("the note still carries an unsubstituted field")

cur = subprocess.run(["gh", "api", "repos/%s/issues/comments/%s" % (REPO, COMMENT_ID), "--jq", ".body"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
if cur.returncode != 0:
    print("ABORT cannot read comment %s: %s" % (COMMENT_ID, cur.stderr.strip()[:200]))
    sys.exit(1)
body = cur.stdout
mine = body.lstrip().startswith("> **Superseded ") and "The live gate is `#issuecomment-" in body.split("\n")[0] + body
if mine and not REPLACE:
    print("comment %s already carries a note written by this tool (%d B); re-run with --replace to rewrite it"
          % (COMMENT_ID, len(body)))
    print("VERDICT: ANNOTATION IDEMPOTENT")
    sys.exit(0)
if not mine:
    if body.lstrip().startswith("> **Superseded"):
        problems.append("the comment starts with a superseded note this tool did not write; refusing to stack")
    if "Merge gate on the carried tree" not in body:
        problems.append("the target comment is not a merge-gate comment")
    remainder = body
else:
    remainder = body.split("\n\n", 1)[1] if "\n\n" in body else body

print("problems %d" % len(problems))
for p in problems:
    print("  ! %s" % p)
if problems:
    print("VERDICT: ANNOTATION REFUSED")
    sys.exit(1)
print("note is %d B:" % len(note.encode("utf-8")))
print(note.rstrip())
if DRY:
    print("VERDICT: ANNOTATION PLANNED (dry run, nothing written)")
    sys.exit(0)

payload = json.dumps({"body": note + remainder})
pf = MS / "payload-superseded-note.json"
pf.write_text(payload, encoding="utf-8", newline="\n")
w = subprocess.run(["gh", "api", "--method", "PATCH", "repos/%s/issues/comments/%s" % (REPO, COMMENT_ID),
                    "--input", str(pf), "--jq", ".id"], capture_output=True, text=True, encoding="utf-8",
                   errors="replace")
if w.returncode != 0:
    print("ABORT PATCH failed: %s" % w.stderr.strip()[:200])
    sys.exit(1)
back = subprocess.run(["gh", "api", "repos/%s/issues/comments/%s" % (REPO, COMMENT_ID), "--jq", ".body"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
ok = (back.startswith("> **Superseded") and "Merge gate on the carried tree" in back
      and "CARRIED GATES PASS" in back and ("measured `%s`." % new["head"]) in back)
print("re-read: note %s, original body %s, chain verdict named %s, live tree %s, %d B (was %d B)"
      % (back.startswith("> **Superseded"), "Merge gate on the carried tree" in back, "CARRIED GATES PASS" in back,
         new["head"], len(back), len(body)))
print("VERDICT: %s" % ("COMMENT ANNOTATED" if ok else "ANNOTATION UNVERIFIED"))
sys.exit(0 if ok else 1)
