"""Re-point D-730 and ADM-004p's acceptance row at the eighth walk, and measure the three merges under it.

Main keeps moving under this unit. Its head at the last booked walk (`6bc586e7e`, run 51889147029) is six merges
behind this one, and every step of that distance is in the table below with the reason it went stale. Some of the
moves are the kind a path count shows - main edited files inside the witness harness's own read set, so
`prove_walked_surface.py` prints REFUSE and a dispatch is owed. Two were the kind no path count shows: main gave a
decision id to its own entry while this entry carried it, first D-727 (PUB-001c's #2853) and then D-729 (#2858's
line-4 row-101c landing), so the register held two `### D-727` blocks and a shipped `D-727 §N` comment citation no
longer resolved to one author. `renumber_after_pub001c.py` moved this unit to D-729 blame-scoped and
`renumber_after_hs028.py` moved it again to D-730; a renumber rewrites the comment text of the very files the harness
reads, so each of them owed a dispatch too.

The seventh walk (run 51942788296 on `c1818b92d`) came back green 6/6 and was never booked: this instrument died on a
premise of its own - it asserted that the Actions run map's `head_sha` is the sha the browser booted, when that field
records only the ref the workflow file was read from - and the two ledger cells were reset to the last booked head
rather than left half-written. The repair is both halves: the assert now judges the verdict plus the parent
relationship (see the map check near the end), and the merge of main that followed made an eighth walk necessary
anyway, because #2857's PWRC-19 leg edited `apps/web/src/workspace-project-website.test.ts` inside the read set.

So the head this booking rests on, run 52031627243 on `0f2532f76`, sits under three merges, and each of the three is
measured here rather than retyped from memory: which commits main brought in, which of the paths they edited fall
inside the read set that `prove_walked_surface.py` prints, and which of the three carried main's colliding id.
The renumber's own diff is read out of the commit that actually moved the id (`git log -G`), not out of a rev range
between two merges - a range between merges also contains main's commits, and summing those into "the renumber
changed N lines" would book a number this unit never wrote.

Every number it writes is measured in this process, on the merged tree, at execution time:

  * the artifact's own head pair, timestamps, scenario triple, failure counts, noise attribution, byte size and
    screenshot count, and HEAD == the walked sha;
  * the three merges' own shapes from git - which parent is main's on each, how many commits each took, and how many
    of the paths it edited fall inside the read set, that set read out of `prove_walked_surface.py` rather than
    duplicated here - and which of the three carried main's colliding decision entry;
  * the renumber commit's own numstat, and how many shipped lines under `src/` and `apps/` cite the moved id together
    with a section anchor, which is the count the entry's spine sentence states and rewrites if it moved;
  * the command register's cells against `origin/main` (the hold must still be intact) and the icon table's byte
    identity to that blob;
  * the extractor under tsx and under bare node, the icon tool's dispositions, and the two pytest tallies the
    first-run paragraph quotes;
  * the closure census and its planted-falsification control, the run-claims census and control, the coverage
    ledger's `--check` topic count and how many of its rows differ from the merged base in each direction;
  * after the rewrite, `register-run-claims.mjs --fetch` over the rewritten tree, since the booking is itself a set
    of CI citations, and a second `--check` to show that filling the census did not move it;
  * the six `apps/web/e2e` node suites, individually, rerun as a set if any leg comes back red - one Windows leg
    asserts on file-lock behaviour, so the honest booking names the rerun instead of hiding it;
  * the seven-module guard set, twice: once to obtain the tally it writes, once to prove the written row did not
    change it;
  * the acceptance-matrix census at four heads, the booking path set from `git diff` against the branch head
    (measured again after every write, so the count describes the tree the commit carries), and the check runs
    GitHub reports for the walked head.

Both files are pure CRLF; the matrix row is one unbroken line whose cells may not contain a pipe, and the register
paragraphs are wrapped, so every replacement is count-asserted against the file's own text - newline-capturing
groups where a replacement crosses a wrap - and the field count and date-led census are re-measured after writing.

Usage: py -3 -u rebook_merged_witness.py
Exit: 0 = both cells rewritten and every cited number reproduced on the merged tree.
"""
import ast
import collections
import json
import pathlib
import re
import subprocess
import sys
import textwrap

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
TOOLS = "docs/qa/tools/v26-help-parity-audit"
REG = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MD = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
ART = pathlib.Path(
    r"D:/Temp/adm004p-witness-52031627243/apps/web/e2e/artifacts/adm004p-global-activity-codes-v26/witness.json"
)
RUN = "52031627243"                                            # the eighth dispatch, booted on the thrice-merged head
# Every green walk this contract has produced, oldest first, with the reason each one went stale. The paragraph the
# instrument writes enumerates this table, so a further walk costs a row here rather than a sentence hunt.
WALKS = [
    # run, head the browser booted, capturedAt ("" where this booking does not cite one), why the register entry
    # says it went stale, and the short form the acceptance row uses - "still cited" phrased for the past, because
    # the sentence outlives the write that replaces it.
    ("51879998311", "6e1a1ea2d", "",
     "the harness fix that made a CI witness of this contract possible at all", "the harness fix"),
    ("51889147029", "6bc586e7e", "2026-12-26T03:17:47.006Z",
     "followed the renumber that moved this entry from D-724 to D-727 and is the artifact both cells carried until "
     "this write", "the D-724 to D-727 renumber"),
    ("51903491645", "a6a42c6d4", "2026-12-26T05:34:31.362Z",
     "came out of the first merge of main, passed 6/6 and was never booked: the host lost power in the middle of that "
     "booking and the two ledger cells were reset to the last booked head rather than left half-written",
     "the first merge of main, never booked"),
    ("51933002275", "c238ea443", "2026-12-26T10:15:04.324Z",
     "was green on the D-727 to D-729 renumber of the merged tree and went stale before its booking ran, when main "
     "moved the harness read set again", "the D-727 to D-729 renumber"),
    ("51942788296", "c1818b92d", "2026-12-26T11:46:07.694Z",
     "was green 6/6 on the second merge of main and was never booked either: this instrument asserted that the "
     "Actions run map records the sha the browser booted, which it does not, and the cells were reset to the last "
     "booked head while that premise was being replaced",
     "the second merge of main, never booked"),
]
BOOKED_RUN, BOOKED_HEAD, BOOKED_STAMP = WALKS[1][:3]           # what the two cells carry until this write
LAST_RUN, LAST_HEAD = WALKS[-1][:2]                            # the most recent superseded green walk
BASE_REF = "origin/main"
OWNER_REPO = "consttruction-pm/consttruction-pm-platform"
OLD_ID = "D-729"        # the id main's HS-028 entry took while this branch still carried it
NEW_ID = "D-730"          # this unit's id after PUB-001b took D-727, PUB-001c took D-728 and HS-028 took D-729
REGISTER, ICONS = TOOLS + "/cubi-command-register.tsv", TOOLS + "/icon-first-run.tsv"
GUARDS = ["tests/test_matrix_row_shape.py", "tests/test_help_quote_pairing.py",
          "tests/test_e2e_harness_register_census.py", "tests/test_witness_ci_boot_contract.py",
          "tests/test_help_coverage_matrix_check.py", "tests/test_register_evidence_citations.py",
          "tests/test_register_run_claim_gate.py"]
SUITES = ["harness-selectors", "nav-flyout", "ram-instrument", "witness-boot", "witness-control",
          "witness-teardown"]
NUMBER = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
          10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen",
          16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty"}
ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth",
       9: "ninth", 10: "tenth", 11: "eleventh", 12: "twelfth"}


def sh(*args, **kw):
    env = dict(**kw.pop("env", {})) if kw.get("env") else None
    p = subprocess.run(list(args), cwd=str(REPO), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def show(ref_path):
    return sh("git", "show", ref_path)[1].replace("\r\n", "\n")


def word(n):
    return NUMBER.get(n, str(n))


# --- the artifact --------------------------------------------------------------------------------------------------
w = json.loads(ART.read_bytes().decode("utf-8"))
HEAD = w["testedCodeSha"]                      # the sha the browser booted; the git ref HEAD may be past it
assert w["gitHead"] == w["testedCodeSha"], "the artifact's two head fields disagree"
assert w["status"] == "passed" and w["failed"] == 0 and w["passed"] == len(w["scenarios"]) == 6, w["status"]
noise = w["noiseAttribution"]
assert (len(w["exceptions"]), len(w["consoleErrors"]), len(w["apiFailures"])) == (0, 0, 0)
assert noise == {"claimed": 4, "unclaimed": 0, "unusedClaims": 0}, noise
shots = len(list(ART.parent.glob("*.png")))
assert shots == len(w["screenshots"]) == 7, (shots, len(w["screenshots"]))
size, CAP = f"{ART.stat().st_size:,}", w["capturedAt"]
print("artifact: run %s head %s captured %s finished %s | 6+0-6, %s bytes, %d shots, noise %s"
      % (RUN, HEAD[:9], CAP, w["finishedAt"], size, shots, noise))

# --- the merge's own facts -----------------------------------------------------------------------------------------
BASE_SHA = sh("git", "rev-parse", BASE_REF)[1].strip()
BH = sh("git", "rev-parse", "HEAD")[1].strip()          # the branch head this booking is committed onto
rc_walk, _ = sh("git", "merge-base", "--is-ancestor", HEAD, BH)

# What main did to the walked surface, measured from the merge base rather than from memory, so the paragraph this
# script writes names files the diff names. The read set is read out of prove_walked_surface.py itself: one source.
PWS = REPO / "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/prove_walked_surface.py"
_pt = PWS.read_bytes().decode("utf-8")
READ_SET = ast.literal_eval(re.search(r"READ_SET = (\[[^\]]*\])", _pt)[1])
_pin = re.search(r'WITNESSED_HEAD = "([0-9a-f]{40})"', _pt)[1]
# The surface proof is still pinned to a walk this booking is about to supersede at this point in the run; this
# booking re-pins it to the walked head near the end, once the paths that made the old pin stale are measured.
# Anything else means a walk this script never saw is what the proof would certify. WALKS stores the short shas the
# ledgers cite, so the pin is matched against that table rather than against one entry in it: the seventh booking
# died mid-write and left the proof on the sixth walk's head, one row further back than the last superseded walk.
assert sh("git", "merge-base", "--is-ancestor", _pin, BH)[0] == 0 and _pin[:9] in (
    [HEAD[:9]] + [t[1] for t in WALKS]), ("the proof instrument pins a walk this booking does not know", _pin[:9],
                                                                                           HEAD[:9],
                                                                                           [t[1] for t in WALKS])
PIN_RUN = next((t[0] for t in WALKS if t[1] == _pin[:9]), RUN if _pin[:9] == HEAD[:9] else None)
assert PIN_RUN, ("the proof's pin is not a walk in the table", _pin[:9])
print("measured: prove_walked_surface.py pins %s (run %s, %s)"
      % (_pin[:9], PIN_RUN, "this walk already" if _pin[:9] == HEAD[:9] else "a superseded walk, re-pinned below"))

# Main is a moving target: it landed again after the branch merged it. Count what came after, and judge whether any
# of it is owed a re-dispatch (read set) or a re-derivation of the CB-62c hold (the two held tables).
after_tip = [l for l in sh("git", "log", "--format=%h %s", "HEAD..%s" % BASE_SHA)[1].replace("\r\n", "\n").split("\n") if l]
mb_now = sh("git", "merge-base", "HEAD", BASE_SHA)[1].strip()
after_paths = [p for p in sh("git", "diff", "--name-only", mb_now, BASE_SHA)[1].replace("\r\n", "\n").split("\n") if p]
after_read = [p for p in after_paths if any(p == r or p.startswith(r + "/") for r in READ_SET)]
after_held = [p for p in after_paths if p in (REGISTER, ICONS)]
print("measured: main landed %d commit(s) after the branch merged it (%s): %d paths, %d in the read set, %d in the "
      "held tables" % (len(after_tip), mb_now[:9], len(after_paths), len(after_read), len(after_held)))
for t in after_tip:
    print("   ", t[:110])
assert rc_walk == 0, "the branch head does not descend from the walked commit"
assert not after_read, "main moved the walked surface after the merge, so a further dispatch is owed"
assert not after_held, "main changed a table this unit holds, so the hold must be re-derived"


def inset(paths):
    """Which of main's further-changed paths are product surface: the read set, or one of the two held tables."""
    return [p for p in paths if any(p == r or p.startswith(r + "/") for r in READ_SET) or p in (REGISTER, ICONS)]


tip_paths = inset(after_paths)
assert not tip_paths, "inset() and the asserts above disagree about main's further landing"
tipmove = (
    "Main has landed nothing further past that merge: `git rev-list --count %s..origin/main` is 0, and %s stand on the "
    "same product bytes" % (BH[:9], "so the head the browser booted, `%s`, is also the head this booking is committed "
                           "onto" % HEAD[:9] if HEAD == BH else
                           "so the only commit between the head the browser booted (`%s`) and the head this booking "
                             "is committed onto (`%s`) is this unit's own, under docs/" % (HEAD[:9], BH[:9]))
    if not after_tip else
    "Main's tip has moved %s commit%s past it - %s - and of the %d path%s %s change, %s inside the harness's "
    "read set or the two tables this unit holds (`git rev-list --count %s..origin/main` is %d), so the artifact still "
    "describes the product tree this row ships and neither a dispatch nor a re-derivation is owed"
    % (word(len(after_tip)), "" if len(after_tip) == 1 else "s",
       "; ".join("`%s`" % t.strip()[:92] for t in after_tip), len(after_paths),
       "" if len(after_paths) == 1 else "s", "that commit" if len(after_tip) == 1 else "those commits",
       "none is" if len(after_paths) == 1 else "none are", BH[:9], len(after_tip)))


def merge_facts(merge_ref):
    """Our side, main's side, and what main did to the read set in that merge - every number from git.

    The walked head of a dispatch is not always the merge commit itself: the sixth walk boots the renumber commit
    that sits on top of the merge, so the merge is found in the walked head's ancestry (`rev-list --merges -n 1`)
    rather than assumed. Main's side is the parent that is an ancestor of main's tip; ours is the other one.
    """
    m = sh("git", "rev-parse", merge_ref)[1].strip()
    ps = sh("git", "rev-list", "--parents", "-n", "1", m)[1].split()[1:]
    assert len(ps) == 2, (m, ps)
    theirs = next(p for p in ps if sh("git", "merge-base", "--is-ancestor", p, BASE_SHA)[0] == 0)
    ours = next(p for p in ps if p != theirs)
    base = sh("git", "merge-base", ours, theirs)[1].strip()
    n = len([l for l in sh("git", "log", "--format=%h", "%s..%s" % (base, theirs))[1].split("\n") if l])
    edited = [p for p in sh("git", "diff", "--name-only", base, theirs)[1].replace("\r\n", "\n").split("\n")
              if p and any(p == r or p.startswith(r + "/") for r in READ_SET)]
    return dict(merge=m, parents=ps, ours=ours, theirs=theirs, base=base, ncommits=n, read_paths=edited)


# The walked head is three merges deep this time: this head took main's #2857 and #2858-row-101c booking, its parent
# took the connector-project landing, and the one before that took #2858 (HS-028), #2856 (KB-02) and #2854. All three
# are measured, because the paragraph has to say which landing moved the read set at each step and which merge carried
# main's colliding decision entry - and the merge that carried it is not the newest one, so a two-merge reading would
# have written a false sentence about it.
MERGES = [m for m in sh("git", "rev-list", "--merges", "-n", "3", HEAD)[1].split() if m]
assert len(MERGES) == 3, MERGES
MERGE, M_PREV, M_ANCESTOR = (merge_facts(m) for m in MERGES)
PRE_MERGE, MERGED_PARENT, MERGE_BASE = MERGE["ours"], MERGE["theirs"], MERGE["base"]
ncommits, main_edits = MERGE["ncommits"], MERGE["read_paths"]
ncommitsP, prev_edits = M_PREV["ncommits"], M_PREV["read_paths"]
ncommitsA, anc_edits = M_ANCESTOR["ncommits"], M_ANCESTOR["read_paths"]
M5 = merge_facts(sh("git", "rev-list", "--merges", "-n", "1", LAST_HEAD)[1].strip())
ncommits5, nread5 = M5["ncommits"], len(M5["read_paths"])
assert M5["merge"] == M_PREV["merge"], "the last superseded walk did not boot the merge this booking calls the second"
assert sh("git", "merge-base", "--is-ancestor", MERGED_PARENT, BASE_SHA)[0] == 0, "the walked merge has no main parent"

# Which main commit gave `### D-729 ` to its own entry, and which of the three merges brought it onto this branch.
# Measured from main's history rather than remembered, because the answer moves every time main lands: the entry that
# holds the id today is HS-028's, filed by the commit named below.
_adders = [c for c in sh("git", "log", "--format=%H", "-S", "### %s " % OLD_ID, BASE_SHA, "--", REGISTER)[1].split() if c]
assert len(_adders) == 1, ("main's colliding entry is not attributable to one commit", _adders)
ID_ADDER = _adders[0]
_carry = [i for i, mf in enumerate((MERGE, M_PREV, M_ANCESTOR))
          if sh("git", "merge-base", "--is-ancestor", ID_ADDER, mf["ours"])[0] != 0]
assert _carry == [2], ("the colliding entry arrived with a merge other than the oldest of the three", _carry)
HEADTXT = {OLD_ID: 0, NEW_ID: 0}
for _k in HEADTXT:
    HEADTXT[_k] = len([l for l in show("HEAD:" + REGISTER).split("\n") if l.startswith("### %s " % _k)])
BASETXT = {k: len([l for l in show(BASE_SHA + ":" + REGISTER).split("\n") if l.startswith("### %s " % k)])
           for k in HEADTXT}
assert HEADTXT[NEW_ID] == 1 and HEADTXT[OLD_ID] == 1 and BASETXT[NEW_ID] == 0, (HEADTXT, BASETXT)
print("measured: main's %s heading was added by `%s` (%s), which reaches this branch only through the oldest of the "
      "three merges (`%s`); on this head the register carries %s once and %s once, on main's tip %s appears %d time(s) "
      "and %s not at all"
      % (OLD_ID, ID_ADDER[:9], sh("git", "show", "-s", "--format=%s", ID_ADDER)[1].strip()[:58], MERGES[2][:9],
         NEW_ID, OLD_ID, OLD_ID, BASETXT[OLD_ID], NEW_ID, BASETXT[NEW_ID]))
renum = [l.split(":")[0] for l in sh("git", "grep", "-l", NEW_ID, "--", "src", "apps", "tests")[1].split("\n") if l]
print("measured: %d files under src/, apps/ and tests/ carry a live %s citation, %d of them under src/ or apps/"
      % (len(renum), NEW_ID, len([p for p in renum if not p.startswith("tests/")])))
print("merge commits inside the walked tree: %s (parents %s) then %s (parents %s) then %s (parents %s) | branch head "
      "%s | the walk %s it"
      % (MERGE["merge"][:9], [p[:9] for p in MERGE["parents"]], MERGES[1][:9],
         [p[:9] for p in M_PREV["parents"]], MERGES[2][:9], [p[:9] for p in M_ANCESTOR["parents"]], BH[:9],
         "descends from" if rc_walk == 0 else "is UNRELATED to"))
print("measured: the last superseded walk (run %s) booted %s, whose merge took %d main commits and %d read-set paths"
      % (LAST_RUN, LAST_HEAD, ncommits5, nread5))

# What the renumber commit itself did, read out of its own diff rather than retyped from the script that made it, and
# how many shipped comments now cite the moved id with a section anchor - the number the entry's spine sentence
# states, so it is re-measured here and rewritten there if main's landing changed it. The walked head is a merge, so
# `git show` on it would print no numstat at all. The commits are found by what they changed, not by the rev range
# between the two most recent merges: that range also contains main's own landings, and summing them into "the
# renumber changed N lines" would book a number this unit never wrote. Both figures are printed so the record shows
# what each method answers.
ren_commits = [c for c in sh("git", "log", "--format=%H", "-G", NEW_ID, HEAD, "--", "src", "apps", "tests")[1].split()
               if c]
assert ren_commits, "no commit on the walked head moves the %s text under the product paths" % NEW_ID
for c in ren_commits:
    assert sh("git", "merge-base", "--is-ancestor", c, BASE_SHA)[0] != 0, \
        "%s is main's commit, not this unit's renumber" % c[:9]
_product = lambda p: p.startswith(("src/", "apps/", "tests/"))


def prod_lines(commits):
    """Lines and files the given commits moved under src/, apps/ and tests/ - their own numstat, summed."""
    stats = []
    for c in commits:
        stats += [l.split("\t") for l in sh("git", "show", "--format=", "--numstat", c)[1]
                  .replace("\r\n", "\n").split("\n") if l.strip() and len(l.split("\t")) == 3]
    stats = [s for s in stats if _product(s[2])]
    n = sum(int(a) for a, d, p in stats if a.isdigit()) + sum(int(d) for a, d, p in stats if d.isdigit())
    return n, len({p for _a, _d, p in stats})


ren_stats = []
for c in ren_commits:
    ren_stats += [l.split("\t") for l in sh("git", "show", "--format=", "--numstat", c)[1]
                  .replace("\r\n", "\n").split("\n") if l.strip() and len(l.split("\t")) == 3]
_range_commits = [c for c in sh("git", "rev-list", "--no-merges", "%s..%s" % (MERGES[1], HEAD))[1].split() if c]
_rng_lines, _rng_files = prod_lines(_range_commits)
print("measured: %d commit(s) move %s under the product paths: %s | the rev range between the two most recent merges "
      "holds %d commit(s) and %d product lines across %d files, which is NOT the renumber's own figure"
      % (len(ren_commits), NEW_ID, [c[:9] for c in ren_commits], len(_range_commits), _rng_lines, _rng_files))
ren_files = sorted({p for a, d, p in ren_stats if _product(p)})
ren_add = sum(int(a) for a, d, p in ren_stats if a.isdigit() and _product(p))
ren_del = sum(int(d) for a, d, p in ren_stats if d.isdigit() and _product(p))
print("measured: the renumber changed %d lines (%d added, %d deleted) across %d files under src/, apps/ and tests/"
      % (ren_add + ren_del, ren_add, ren_del, len(ren_files)))
_, _sf = sh("git", "grep", "-l", NEW_ID, "--", "src", "apps", "tests")
sec_ship = sec_test = 0
for _p in sorted({l.split(":")[0] for l in _sf.split("\n") if l}):
    _t = show("HEAD:" + _p)
    _n = len([l for l in _t.split("\n") if NEW_ID in l and "\u00a7" in l])
    if _p.startswith("tests/"):
        sec_test += _n
    else:
        sec_ship += _n
sec_lines = sec_ship + sec_test
print("measured: %d lines cite %s with a section anchor - %d under src/ and apps/, %d under tests/"
      % (sec_lines, NEW_ID, sec_ship, sec_test))
after = [p for p in sh("git", "diff", "--name-only", HEAD, BH)[1].replace("\r\n", "\n").split("\n") if p]
after_ndocs = len([p for p in after if p.startswith("docs/")])
# Whether what follows the walk is this branch's own booking commits or a landing: the two need different sentences,
# and only one of them is a reason to doubt the artifact. The range is spelled from the walked sha, not from the word
# HEAD: this script's `HEAD` is the artifact's testedCodeSha while git's HEAD is the branch head three commits past it,
# so a literal "HEAD..%s" range is empty on its face and would have to be a landing of nothing at all.
_ahead = [c for c in sh("git", "rev-list", "%s..%s" % (HEAD, BH))[1].split() if c]
_own = [c for c in sh("git", "rev-list", "%s..%s" % (HEAD, BH), "^%s" % BASE_SHA)[1].split() if c]
own_only = bool(_ahead) and len(_own) == len(_ahead)
assert bool(_ahead) == bool(after), ("a commit range and a path range disagree about what follows the walk: %d "
                                     "commit(s), %d path(s)" % (len(_ahead), len(after)))
print("measured: merge base %s | main landed %d commits into the walked merge | %d of its edited paths sit inside the "
      "walked read set" % (MERGE_BASE[:9], ncommits, len(main_edits)))
print("measured: %d commit(s) and %d paths separate the walked head %s from the branch head %s, all of them this "
      "branch's own: %s | %d under docs/, %d outside it %s"
      % (len(_ahead), len(after), HEAD[:9], BH[:9], own_only, after_ndocs, len(after) - after_ndocs, after[:6]))
assert after_ndocs == len(after), "what followed the walk moved a product path, so the walk must be re-dispatched"
assert own_only or not after, "a landing, not this booking, sits between the walked head and the branch head"


def by_directory(paths):
    """`4 under `apps/web/src/` (a.ts, b.ts); 2 under ...` - read-set paths grouped the way the entry groups them."""
    g = collections.defaultdict(list)
    for p in paths:
        g[p.rsplit("/", 1)[0] + "/"].append(p.rsplit("/", 1)[1])
    return textwrap.fill("; ".join("%d under `%s` (%s)" % (len(v), k, ", ".join(sorted(v)))
                                   for k, v in sorted(g.items())), 118, break_long_words=False)


edlist = by_directory(main_edits)
edlist5 = by_directory(M5["read_paths"])
edlistP = by_directory(prev_edits)


def main_subjects(m):
    """The commits main brought in with one merge, by their own subject lines - named by git, not by memory."""
    ls = [l for l in sh("git", "log", "--format=%h %s", "%s..%s" % (m["base"], m["theirs"]))[1]
          .replace("\r\n", "\n").split("\n") if l]
    return ", ".join("`%s`" % l[:58].strip() for l in ls)


subj5, subj_now, subjP = main_subjects(M5), main_subjects(MERGE), main_subjects(M_PREV)
print("measured: the walked merge %s took %d main commits editing %d read-set paths: %s"
      % (MERGE["merge"][:9], ncommits, len(main_edits), edlist))
print("   subjects: %s" % subj_now)
print("measured: %s's merge took %d main commits editing %d read-set paths: %s" % (LAST_HEAD, ncommits5, nread5, edlist5))
print("   subjects: %s" % subj5)
assert len(main_edits) >= 1, "main edited nothing in the read set, so nothing needed re-dispatching"


def keyed(text):
    ls = [l.split("\t") for l in text.split("\n") if l.strip()]
    h = ls[0]
    return {r[0]: dict(zip(h, r + [""] * (len(h) - len(r)))) for r in ls[1:]}


reg_now, reg_base = keyed(show("HEAD:" + REGISTER)), keyed(show(BASE_REF + ":" + REGISTER))
drift = sorted(i for i in reg_now if i in reg_base and reg_now[i]["default_visible"] != reg_base[i]["default_visible"])
added = sorted(set(reg_now) - set(reg_base))
print("measured: register ids %d, default_visible cells differing from %s: %d %s, ids the base lacks: %s"
      % (len(reg_now), BASE_SHA[:9], len(drift), drift, added))
assert not drift, "the merge reintroduced drift in the held cells"
assert added == ["dict.global-codes", "tools.progress-spotlight"], added
assert show("HEAD:" + ICONS) == show(BASE_REF + ":" + ICONS), "the icon table is no longer the base blob"
print("measured: icon-first-run.tsv byte-identical to %s: True" % BASE_SHA[:9])

# --- the first-run instruments, on the merged tree --------------------------------------------------------------------
EXTRACT, ICONT = TOOLS + "/extract-cubi-commands.mjs", TOOLS + "/help-icon-first-run.mjs"
rc_tsx, out_tsx = sh("node", "apps/web/node_modules/tsx/dist/cli.mjs", EXTRACT, "--check")
printed = re.findall(r"^\s+line (\d+):", out_tsx, re.M)
tail = re.search(r"regenerate (\d+) commands / (\d+) families", out_tsx)
assert rc_tsx == 1 and printed and tail, (rc_tsx, out_tsx[:200])
rc_node, out_node = sh("node", EXTRACT, "--check")
err = re.search(r"(ERR_[A-Z_]+)", out_node)
assert rc_node == 1 and err, (rc_node, out_node[:200])
rc_icon, out_icon = sh("node", ICONT, "--check")
disp = re.search(r"dispositions (\{[^}]*\})", out_icon)
hide_n = re.search(r'"hide":\s*(\d+)', out_icon)
assert rc_icon == 0 and disp and hide_n, (rc_icon, out_icon[:200])
frn = int(re.search(r"(\d+) passed", sh(sys.executable, "-m", "pytest", "tests/test_toolbar_icon_first_run.py", "-q")[1]).group(1))
rns = int(re.search(r"(\d+) skipped", sh(sys.executable, "-m", "pytest", "tests/test_cubi_command_register_check.py", "-q")[1]).group(1))
print("measured: extractor tsx rc %d prints %d first %s over %s commands / %s families; bare node rc %d %s"
      % (rc_tsx, len(printed), printed[0], tail.group(1), tail.group(2), rc_node, err.group(1)))
print("measured: icon --check rc %d hide %s %s | first-run %d passed, register gate %d skipped"
      % (rc_icon, hide_n.group(1), disp.group(1).replace('"', ""), frn, rns))

# --- the ledgers -----------------------------------------------------------------------------------------------------
rc_cen, out_cen = sh("node", TOOLS + "/line5-closure-census.mjs")
cen = re.search(r"register=(\d+) rows, line-5 verified=(\d+) partial=(\d+)", out_cen)
assert rc_cen == 0 and cen, out_cen[-300:]
env = dict(**dict(__import__("os").environ, LINE5_CENSUS_CONTROL="1"))
rc_ctl, out_ctl = sh("node", TOOLS + "/line5-closure-census.mjs", env=env)
ctl = re.search(r"CONTROL PASS: all (\d+) planted falsifications were refused", out_ctl)
assert rc_ctl ==0 and ctl, (rc_ctl, (out_ctl or "")[-300:])
rc_rc, out_rc = sh("node", TOOLS + "/register-run-claims.mjs", "--check")
claims = re.search(r"(\d+) citations, (\d+) distinct runs, (\d+) rows cite no run.*?(\d+) claims, (\d+) rows refusing", out_rc, re.S)
rc_rc2, _ = sh("node", TOOLS + "/register-run-claims.mjs", "--control")
assert rc_rc == 0 and claims and rc_rc2 == 0, (rc_rc, rc_rc2, out_rc[-200:])
cits, runs_n, noruns, claims_n, refuse_n = claims.groups()
print("measured: run-claims --check on the pre-write tree: %s citations, %s runs, %s claims, %s refusing "
      "(re-measured after the write, below)" % (cits, runs_n, claims_n, refuse_n))
rc_cov, out_cov = sh("node", TOOLS + "/build-help-coverage-matrix.mjs", "--check")
topics = re.search(r"(\d+) Help topics", out_cov)
assert rc_cov == 0 and topics, out_cov[-200:]
cov_base = set(l for l in show(BASE_REF + ":" + TOOLS + "/help-coverage-matrix.tsv").split("\n") if l.strip())
cov_now = [l for l in show("HEAD:" + TOOLS + "/help-coverage-matrix.tsv").split("\n") if l.strip()]
cov_ours = len([l for l in cov_now if l not in cov_base])
cov_main = len([l for l in cov_base if l not in set(cov_now)])
cov_diff = cov_ours + cov_main
kinds_now = json.loads(show("HEAD:" + TOOLS + "/register-evidence-kinds.json"))
kinds_base = json.loads(show(BASE_REF + ":" + TOOLS + "/register-evidence-kinds.json"))


def verdicts(ref):
    ls = [l.split("\t") for l in show(ref + ":" + TOOLS + "/help-topic-verdicts.tsv").split("\n") if l.strip()]
    vi = ls[0].index("verdict")
    c = collections.Counter(r[vi] for r in ls[1:])
    c["scored"] = sum(c[k] for k in ("GAP", "PARTIAL", "MATCH", "DOCUMENTED_DIVERGENCE"))
    return c


# The row's verdict sentence is not being rewritten, so it is judged rather than re-derived: the merged tree has to
# still read GAP 41 -> 38 and PARTIAL 91 -> 94 of 192 scored, or the booked row is wrong and this must refuse.
vv_pre, vv_now = verdicts("6e1a1ea2d"), verdicts("HEAD")
print("measured: parity verdicts at the pre-booking head %s -> at the branch head %s" %
      ({k: vv_pre[k] for k in ("GAP", "PARTIAL", "MATCH", "DOCUMENTED_DIVERGENCE", "scored")},
       {k: vv_now[k] for k in ("GAP", "PARTIAL", "MATCH", "DOCUMENTED_DIVERGENCE", "scored")}))
assert (vv_pre["GAP"], vv_now["GAP"], vv_pre["PARTIAL"], vv_now["PARTIAL"], vv_now["scored"], vv_now["MATCH"],
        vv_now["DOCUMENTED_DIVERGENCE"]) == (41, 38, 91, 94, 192, 58, 2), "the booked verdict tally no longer holds"
print("measured: census %s rows / verified %s / partial %s, control refused %s | run-claims %s citations, %s runs, "
      "%s claims, %s refusing, --control 0" % (cen.group(1), cen.group(2), cen.group(3), ctl.group(1), cits, runs_n,
                                               claims_n, refuse_n))
print("measured: coverage %s topics, %d rows differ from %s (%d ours / %d main's) | evidence-kinds rows %d -> %d, "
      "ci kinds %d -> %d"
      % (topics.group(1), cov_diff, BASE_SHA[:9], cov_ours, cov_main, kinds_base["rows"], kinds_now["rows"],
         kinds_base["kinds"]["ci"], kinds_now["kinds"]["ci"]))

# --- the six node suites, with one honest rerun of the whole set -------------------------------------------------------
def suite_tallies():
    per = {}
    for s in SUITES:
        cp = subprocess.run(["node", "--test", "%s.test.mjs" % s], cwd=str(REPO / "apps/web/e2e"),
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        o = (cp.stdout or "") + (cp.stderr or "")
        p = re.search(r"^.{0,4}pass (\d+)\s*$", o, re.M)
        f = re.search(r"^.{0,4}fail (\d+)\s*$", o, re.M)
        assert p and f, (s, cp.returncode, o[-400:])
        per[s] = (int(p.group(1)), int(f.group(1)))
    return per


per, retried = suite_tallies(), ""
if any(f for _, f in per.values()):
    first = [s for s in SUITES if per[s][1]]
    print("node suites red on pass 1: %s - rerunning the set once" % ", ".join(first))
    per = suite_tallies()
    assert not any(f for _, f in per.values()), "still red on pass 2: %s" % [s for s in SUITES if per[s][1]]
    retried = "; %s (%s) needed a rerun on this Windows box and the rerun came back clean" % (
        "one leg was red on the first pass" if len(first) == 1 else "%d legs were red on the first pass" % len(first),
        ", ".join(first))
total_pass = sum(p for p, _ in per.values())
total_all = total_pass + sum(f for _, f in per.values())
order = ["harness-selectors", "witness-control", "witness-teardown", "nav-flyout", "witness-boot", "ram-instrument"]
suitedetail = ", ".join("%s %d" % (s, per[s][0]) for s in order)
print("measured: six node suites %d/%d (%s)%s" % (total_pass, total_all, suitedetail, " " + retried if retried else ""))

# --- the booking path set --------------------------------------------------------------------------------------------
def booking_set():
    """Every path this booking commits: worktree-vs-branch-head, plus the instruments git does not track yet."""
    _, untracked = sh("git", "status", "--porcelain", "--untracked-files=all",
                      "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26")
    adds = [l[3:].strip() for l in untracked.replace("\r\n", "\n").split("\n")
            if l.startswith("??") and "warning:" not in l and "__pycache__" not in l]
    _, diffd = sh("git", "diff", "--name-only", BH)
    booking = sorted(set(p for p in diffd.replace("\r\n", "\n").split("\n") if p and not p.startswith("warning:"))
                     | set(adds) | {REG.relative_to(REPO).as_posix(), MD.relative_to(REPO).as_posix()})
    q = [p for p in booking if p.startswith("docs/qa")]
    s = [p for p in booking if p.startswith("docs/workspace")]
    assert not [p for p in booking if p.startswith(("src/", "apps/"))], booking
    assert len(booking) == len(q) + len(s), booking
    return booking, q, s


booking, qa, ws = booking_set()
print("booking set against %s: %d paths, docs/qa %d, docs/workspace %d" % (BH[:9], len(booking), len(qa), len(ws)))
for p in booking:
    print("   ", p)

# --- the gate on the merged head ---------------------------------------------------------------------------------------
_, out_cr = sh("gh", "api", "repos/consttruction-pm/consttruction-pm-platform/commits/%s/check-runs?per_page=100" % HEAD)
checks = [(r["name"], r["status"], r["conclusion"]) for r in json.loads(out_cr)["check_runs"]]
green = [n for n, st, c in checks if st == "completed" and c == "success"]
settled = len(checks) == len(green) and len(checks) > 0
legs3 = [n for n in ("test (3.11)", "test (3.12)", "test (3.13)") if n in green]
_, out_gl = sh("gh", "run", "list", "--repo", "consttruction-pm/consttruction-pm-platform", "--commit", HEAD,
               "--json", "databaseId,name,conclusion")
wruns = json.loads(out_gl) if out_gl.strip() else []
print("measured: %d check runs on %s, all settled: %s | the three first-run legs green: %s | %d workflow runs %s"
      % (len(checks), HEAD[:9], settled, legs3, len(wruns), sorted(r["name"] for r in wruns)))
assert settled, "the gate has not settled on the walked head: %s" % checks
assert legs3 == ["test (3.11)", "test (3.12)", "test (3.13)"], "the three legs that failed on 1e14f35bd are not green"

# --- writing -----------------------------------------------------------------------------------------------------------
def sub(path, pairs):
    """Count-asserted replacement. A str key is literal text; a compiled pattern's replacement may use \\1 groups."""
    raw = path.read_bytes().decode("utf-8")
    assert "\n" not in raw.replace("\r\n", ""), "%s: expected a pure CRLF file" % path.name
    for old, new, want in pairs:
        if isinstance(old, str):
            pat, repl = re.compile(re.escape(old)), (lambda _m, r=new: r)
        else:
            pat, repl = old, new
        got = len(pat.findall(raw))
        assert got == want, (path.name, pat.pattern[:70], "found %d, wanted %d" % (got, want))
        raw = pat.sub(repl, raw)
    path.write_bytes(raw.encode("utf-8"))
    back = path.read_bytes().decode("utf-8")
    assert "\n" not in back.replace("\r\n", ""), "%s: mixed terminators written" % path.name
    return back


# --- the legs main moved -------------------------------------------------------------------------------------------------
# One leg in both cells points into the harness itself: `apps/web/e2e/preview-e2e.mjs:5358-5381`, the realClick block
# the rail-overflow measurement quotes. main's own edit of that file - it sits inside the read set, which is why this
# walk exists - pushed the block down, so `audit_cite_drift.py` reports the leg as moved. It is re-pinned here by the
# measured shift rather than by hand: the cited text has to be unique on the walked head, and the range's far end must
# move by the same number of lines or the leg would quote a block one line short at one end. This runs before the
# paragraph splice so the anchors read from the file already carry the new number.
LEGF = "apps/web/e2e/preview-e2e.mjs"
LEG_OLD, _ls, _le = "5358-5381", 5358, 5381
# What the audit finds before anything is touched, so the re-pin below answers a measured list rather than a guess.
rc_cd0, out_cd0 = sh(sys.executable, "-u", "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/audit_cite_drift.py",
                     "--base=" + BOOKED_HEAD)
_found = re.findall(r"([\w./\-]+\.\w+):(\d+) -> (\w+)", out_cd0 or "")
print("measured: the audit vs %s rc=%d reports %d legs: %s | %s"
      % (BOOKED_HEAD, rc_cd0, len(_found), _found,
         [l for l in (out_cd0 or "").split("\n") if "renumber-only" in l]))
assert rc_cd0 == 1 and {p for p, _n, _w in _found} == {LEGF}, "the pre-write drift set is not the harness file alone"
_b, _h = show(BOOKED_HEAD + ":" + LEGF).split("\n"), show(HEAD + ":" + LEGF).split("\n")
_key = _b[_ls - 1].strip()
_cand = [i + 1 for i, l in enumerate(_h) if l.strip() == _key and _key]
print("measured: the leg %s:%s quotes %r on %s; that text sits at %s on the walked head"
      % (LEGF, LEG_OLD, _key[:58], BOOKED_HEAD, _cand))
assert len(_cand) == 1, ("the leg's text is not unique on the walked head", _cand)
shift = _cand[0] - _ls
assert _h[_le + shift - 1].strip() == _b[_le - 1].strip(), "the range end does not move with the range start"
assert 0 < _le + shift <= len(_h), (_le, shift, len(_h))
LEG_NEW = "%d-%d" % (_ls + shift, _le + shift)
print("measured: the block moved by exactly %+d lines, so the leg becomes %s:%s | the file is %d lines on the walked "
      "head vs %d on %s" % (shift, LEGF, LEG_NEW, len(_h), len(_b), BOOKED_HEAD))
for _p in (REG, MD):
    sub(_p, [("%s:%s" % (LEGF, LEG_OLD), "%s:%s" % (LEGF, LEG_NEW), 1)])
    assert ("%s:%s" % (LEGF, LEG_OLD)) not in _p.read_bytes().decode("utf-8"), "the stale leg survived the re-pin"


# The witness paragraph is spliced by its own anchors rather than retyped, so a rewrap cannot misdirect the write.
rl = REG.read_bytes().decode("utf-8").split("\r\n")
i0 = next(n for n, l in enumerate(rl) if l.startswith("The served walk is `apps/web/e2e/"))
i1 = next(n for n, l in enumerate(rl) if l.endswith("asserted. It shows"))
assert i0 < i1, (i0, i1)
OLD_WALK = "\r\n".join(rl[i0:i1 + 1])
greens = [t[0] for t in WALKS] + [RUN]
suplist = "; ".join("run %s on `%s` %s" % (t[0], t[1], t[3]) for t in WALKS)
supshort = ", ".join("run %s on `%s` (%s)" % (t[0], t[1], t[4]) for t in WALKS)
# The dispatch the renumber head got before main moved again: read off Actions, because the ledger should not have to
# assert that a cancelled run was cancelled. The head itself is the first parent of the merge that followed it - the
# branch tip the renumber work left behind - so it is named by git rather than by memory.
CANCEL = "51942582323"
RENUMBER_HEAD = M_PREV["ours"]
_rc, _out = sh("gh", "api", "repos/%s/actions/runs/%s" % (OWNER_REPO, CANCEL))
_c = json.loads(_out or "{}")
assert _rc == 0 and _c.get("status") == "completed", (_rc, _out[-200:])
assert sh("git", "merge-base", "--is-ancestor", ren_commits[0], RENUMBER_HEAD)[0] == 0, \
    "the head named as the renumber's is not past the commit that moved the id"
cstat = "%s" % _c.get("conclusion")
print("measured: the dispatch on the renumber head %s (%s) was run %s: %s / %s, ref %s"
      % (RENUMBER_HEAD[:9], sh("git", "show", "-s", "--format=%s", RENUMBER_HEAD)[1].strip()[:52], CANCEL,
         _c.get("status"), cstat, (_c.get("head_sha") or "")[:9]))
walklead = ("It is the %s green walk of this contract rather than the first, and the %s it superseded went stale for "
            "different reasons: %s. A further dispatch, run %s, was booted on `%s` - the head the renumber left - and "
            "is %s on Actions rather than left to certify a tree this booking no longer ships."
            % (ORD[len(greens)], word(len(greens) - 1), suplist, CANCEL, RENUMBER_HEAD[:9], cstat))
walkstate = (
    "The head the browser booted, `%s`, is also the head this booking is committed onto, so it carries every landing "
    "the branch has merged." % HEAD[:9]
) if not after else (
    "What follows the walk is this booking's own %s commit%s: `git diff --name-only %s %s` names %s path%s, every one "
    "under docs/ and none inside the read set the harness boots or imports."
    % (word(len(_ahead)), "" if len(_ahead) == 1 else "s", HEAD[:9], BH[:9], word(len(after)),
       "" if len(after) == 1 else "s")
) if own_only else (
    "A landing followed the walk, and it is measured rather than argued: `git diff --name-only %s %s` names %s paths, "
    "every one under docs/ and none inside the read set the harness boots or imports."
    % (HEAD[:9], BH[:9], word(len(after)))
) + " " + tipmove + "."

NEW_WALK = " ".join([
    "The served walk is `apps/web/e2e/adm004p-global-activity-codes-v26.mjs`, and the ledger now rests on it: run "
    "%(run)s (capturedAt %(stamp)s, `gitHead == testedCodeSha == %(head)s`, 6 scenarios / 6 pass / 0 fail, 0 exceptions, "
    "0 consoleErrors, 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / unusedClaims 0, witness.json %(size)s "
    "bytes and %(shots)s screenshots).",
    "%(walklead)s",
    "Three merges sit under the head this walk boots, and all three are measured rather than remembered. `%(m3)s` took "
    "main's %(n3m)d commit%(p3m)s - %(subj3)s - editing %(e3)d paths inside the harness's own read set (%(ed3)s). "
    "`%(m2)s` took main's %(n2m)d commit%(p2m)s - %(subjP)s - and %(neditedP)d read-set paths with it (%(edlistP)s); the "
    "walk that booted that merge is the last one in the list above, green and never booked. This head `%(head)s` is the "
    "third: main had landed %(nmain)d more - %(subjnow)s - %(nedited)d of them read-set paths (%(edlist)s), so the head "
    "the browser booted is that third merge, %(head)s, %(headrel)s.",
    "The oldest of the three is also the road main's `### %(oldid)s` entry reached this branch by: `%(idadd9)s` "
    "(%(idsubj)s), which filed that heading while this entry still carried it. A duplicated id cannot be resolved by "
    "a reader following a shipped section citation, so `renumber_after_hs028.py` moved this unit to %(newid)s in "
    "`%(rencommit)s` - blame-scoped, %(renlines)d changed lines across %(renfiles)d files under `src/`, `apps/` and "
    "`tests/`, every line that also exists on main left byte-for-byte, and the entry's own sentences about the earlier "
    "D-724 to D-727 and D-727 to D-729 moves left true - and a renumber rewrites the comments of the very files the "
    "harness reads, so the rule that sent the dispatch on `%(mhead)s` sent this one too. "
    "%(walkstate)s The `gitHead == testedCodeSha` pair above is what makes the booked claim checkable rather than "
    "asserted. It shows"
])
vals = dict(run=RUN, head=HEAD[:9], stamp=CAP, size=size, shots=word(shots), suites="%d/%d" % (total_pass, total_all),
            suitedetail=suitedetail, regrows=cen.group(1), ver=cen.group(2), part=cen.group(3), ctrl=ctl.group(1),
            cits=cits, runs=runs_n, claims=claims_n, refuse=refuse_n, topics=topics.group(1),
            covdiff=word(cov_diff), covours=word(cov_ours), covmain=word(cov_main), kmain=kinds_base["rows"],
            know=kinds_now["rows"], kmc=kinds_base["kinds"]["ci"], koc=kinds_now["kinds"]["ci"],
            mb=BASE_SHA[:9], ngreen=len(green), nqa=word(len(qa)), nws=word(len(ws)),
            mrun=BOOKED_RUN, mhead=BOOKED_HEAD, ord=ORD[len(greens)], nsup=word(len(greens) - 1),
            walklead=walklead, suplist=suplist, orun=LAST_RUN, ohead=LAST_HEAD,
            newid=NEW_ID, renlines=ren_add + ren_del, renfiles=len(ren_files), walkstate=walkstate,
            gate=", ".join(green) or "none", nmain=ncommits, nedited=len(main_edits), edlist=edlist,
            mprev=MERGES[1][:9], nmainP=M_PREV["ncommits"], neditedP=len(prev_edits), edlistP=edlistP, subjP=subjP,
            m2=MERGES[1][:9], m3=MERGES[2][:9], n2m=M_PREV["ncommits"], n3m=M_ANCESTOR["ncommits"],
            p2m="" if M_PREV["ncommits"] == 1 else "s", p3m="" if M_ANCESTOR["ncommits"] == 1 else "s",
            e3=len(anc_edits), ed3=by_directory(M_ANCESTOR["read_paths"]), subj3=main_subjects(M_ANCESTOR),
            oldid=OLD_ID, idadd9=ID_ADDER[:9],
            idsubj=sh("git", "show", "-s", "--format=%s", ID_ADDER)[1].strip()[:66],
            rencommit=ren_commits[0][:9],
            nmain5=ncommits5, nedited5=nread5, edlist5=edlist5, subj5=subj5, subjnow=subj_now,
            ndrift=len(drift), qas="" if len(qa) == 1 else "s", wss="" if len(ws) == 1 else "s",
            bh=BH[:9], n2=len(after), nafter=len(after_tip), aftps="" if len(after_tip) == 1 else "s",
            headrel=("which is also the branch head this booking is committed onto" if HEAD == BH else
                     "while the branch head this booking is committed onto, `%s`, sits past it by this unit's own %s "
                     "commit%s, all of them under docs/"
                     % (BH[:9], word(len(_ahead)), "" if len(_ahead) == 1 else "s")),
            afters="`%s`" % (after_tip[0][10:].strip()[:96] if after_tip else "nothing"), nafterp=len(after_paths),
            postwalk=(("Nothing of this unit's own follows the walk: `%s` is both the head the browser booted and the "
                       "head this booking is committed onto" % HEAD[:9]
                      if not after else
                      "The %s commit%s after the walk are this booking's own and moved nothing there either: "
                      "`git diff --name-only %s %s` names %d paths, every one under docs/"
                      % (word(len(_ahead)), "" if len(_ahead) == 1 else "s", HEAD[:9], BH[:9], len(after))
                      if own_only else
                      "The landing that followed the walk moved nothing there either: `git diff --name-only %s %s` "
                      "names %d paths, every one under docs/" % (HEAD[:9], BH[:9], len(after)))
                     + "; " + tipmove))
# Wrapped after the numbers are in, so the column the register keeps is the column the written paragraph has. The tail
# is protected separately: the anchor the next re-booking reads is this paragraph's last line ending "It shows".
NEW_WALK = textwrap.fill(NEW_WALK % vals, 118, break_long_words=False, break_on_hyphens=False)
assert NEW_WALK.endswith("asserted. It shows"), NEW_WALK[-80:]
NEW_WALK = "\r\n".join(NEW_WALK.split("\n"))
assert "%(" not in NEW_WALK, "a placeholder survived into the register paragraph"
print("register paragraph: %d lines, %d chars, tail %r"
      % (len(NEW_WALK.split("\r\n")), len(NEW_WALK), NEW_WALK.split("\r\n")[-1][-58:]))
reg_text = sub(REG, [
    (OLD_WALK, NEW_WALK, 1),
    (re.compile(r"numbered because (\w+) shipped comments cite them as"),
     lambda m: "numbered because %d comments under `src/`, `apps/` and `tests/` cite them as" % sec_lines, 1),
    (re.compile(r"it prints \d+ of them, first(\r?\n)`line \d+`, over \d+ commands / \d+ families"),
     "it prints %d of them, first\\1`line %s`, over %s commands / %s families" % (len(printed), printed[0], tail.group(1), tail.group(2)), 1),
    (re.compile(r"The icon tool is green again with \d+ `hide`(\r?\n)rows and dispositions \{[^}]*\}, `tests/test_toolbar_icon_first_run\.py` passes \d+ legs"),
     "The icon tool is green again with %s `hide`\\1rows and dispositions %s, `tests/test_toolbar_icon_first_run.py` passes %d legs" % (hide_n.group(1), disp.group(1).replace('"', ""), frn), 1),
    (re.compile(r"and `tests/test_cubi_command_register_check\.py` reports \d+ skipped\."),
     "and `tests/test_cubi_command_register_check.py` reports %d skipped. The hold's own verification is the gate on the "
     "walked head: %d check runs on %s came back completed/success, and the three that failed on `1e14f35bd` - test "
     "(3.11), test (3.12), test (3.13) - are among them, which is the first-run suite reading the held table rather "
     "than an honest one." % (rns, len(green), HEAD[:9]), 1),
])
_probes = [(t[0], 1) for t in WALKS] + [(RUN, 1), (CANCEL, 1), (CAP, 1)]
_probes += [(t[2], 0) for t in WALKS if t[2]]
for _probe, _want in _probes:
    assert reg_text.count(_probe) == _want, ("a stale citation survived", _probe, reg_text.count(_probe))
print("register rewritten; %s at line" % NEW_ID,
      1 + next(n for n, l in enumerate(reg_text.split("\r\n")) if l.startswith("### " + NEW_ID + " ")))

# --- the suite register row, written by the tool that owns it ---------------------------------------------------------
# The TSV is the third cell of this booking and the only one with a writer: its `evidence_source` is what the
# run-claims map is crawled from, so rewriting the two prose cells and leaving the row citing a superseded run would
# make the acceptance matrix claim a booking the suite register does not carry. --apply takes the numbers from the
# downloaded artifact and refuses an artifact whose gitHead is not the witnessed head, so nothing here is typed.
TSV = "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
SPEC = "adm004p-global-activity-codes-v26"
ART_ROOT = str(ART.parents[5])          # the downloaded run directory; pickReports walks it recursively


def tsv_row(text):
    lines = [l for l in text.replace("\r\n", "\n").split("\n") if l.strip()]
    head_cols = lines[0].split("\t")
    idx = next(n for n, l in enumerate(lines) if l.startswith(SPEC + "\t"))
    return lines, head_cols, idx, dict(zip(head_cols, lines[idx].split("\t")))


tsv_before_lines, _, _, before = tsv_row(show("HEAD:" + TSV))
old_claim = before["note"].split(" Previously: ")[0]
rc_sy, out_sy = sh("node", TOOLS + "/scenario-register-row-sync.mjs", "--artifacts=" + ART_ROOT,
                   "--register=" + TSV, "--head=" + HEAD, "--run=" + RUN, "--only=" + SPEC, "--apply")
assert rc_sy == 0, (rc_sy, out_sy[-600:])
assert "APPLIED 1 rows" in out_sy and "GREEN: every rewritten row traces to an artifact" in out_sy, out_sy[-600:]
raw_tsv = (REPO / TSV).read_bytes().decode("utf-8")
assert raw_tsv.count("\n") == raw_tsv.count("\r\n"), "the row sync mixed terminators in the suite register"
tsv_lines, head_cols, tsv_idx, cols = tsv_row(raw_tsv)
row_cols = len(tsv_lines[tsv_idx].split("\t"))
print("measured: suite register row %d of %d data rows, %d columns | was %s / %s -> now %s / %s"
      % (tsv_idx, len(tsv_lines) - 1, row_cols,
         before["evidence_source"], before["note"][:9], cols["evidence_source"], cols["note"][:9]))
print("    row note: " + cols["note"])
assert row_cols == len(head_cols) == 11, "the rewritten row is not the header's column count"
assert len(tsv_lines) == len(tsv_before_lines), "the row sync added or dropped a register row"
assert cols["status"] == "VERIFIED" and cols["scenarios"] == "6+0-6" and cols["passed"] == "6", cols
assert cols["evidence_source"] == "github-actions run %s (line5-browser-witness)" % RUN, cols["evidence_source"]
assert "witnessed in CI on %s:" % HEAD[:9] in cols["note"], cols["note"]
assert cols["note"].split(" Previously: ")[0].startswith("Scenario conversion witnessed in CI on %s" % HEAD[:9])
assert old_claim in cols["note"], "the row no longer names the claim this witness replaced"
assert "\n" not in cols["note"] and not cols["first_failure"], "the row is not one flat physical line"
# Two other ledgers read this row, so both are re-measured after the write and have to answer the same.
cen2 = re.search(r"register=(\d+) rows, line-5 verified=(\d+) partial=(\d+)", sh("node", TOOLS + "/line5-closure-census.mjs")[1])
rc_cov2, out_cov2 = sh("node", TOOLS + "/build-help-coverage-matrix.mjs", "--check")
kind2 = json.loads((REPO / TOOLS / "register-evidence-kinds.json").read_bytes().decode("utf-8"))
print("re-measured after the row sync: census %s/%s/%s | coverage --check rc %d at %s topics | evidence-kinds rows "
      "%d, ci kinds %d" % (cen2.group(1), cen2.group(2), cen2.group(3), rc_cov2, topics.group(1), kind2["rows"],
                           kind2["kinds"]["ci"]))
assert (cen2.group(1), cen2.group(2), cen2.group(3)) == cen.groups(), "the row sync moved the closure census"
assert rc_cov2 == 0, "the row sync left the coverage ledger out of date: " + out_cov2[-400:]
assert (kind2["rows"], kind2["kinds"]["ci"]) == (kinds_now["rows"], kinds_now["kinds"]["ci"]), \
    "the row sync moved the pinned evidence-kind counts"

dl_path = MD.relative_to(REPO).as_posix()
dl_base = len([l for l in show(BASE_REF + ":" + dl_path).split("\n") if l.startswith("| 2026-")])
dl_rows = [l for l in show("HEAD:" + dl_path).split("\n") if l.startswith("| 2026-")]
dl_walked = len(dl_rows)
# The ledger runs newest-first, so the row's own index says whether it is still the newest one after the merge.
dl_pos = next(n for n, l in enumerate(dl_rows) if l.startswith("| 2026-12-26 | ADM-004p ("))
above = re.match(r"\| 2026-\d\d-\d\d \| ([A-Za-z0-9\-]+)", dl_rows[dl_pos - 1])[1] if dl_pos else None
dl_says = ("it is the newest of the %d" % dl_walked) if not dl_pos else (
    "it is %s in that descending list of %d, behind %s's row, which the merge of main brought in above it"
    % (ORD[dl_pos + 1], dl_walked, above))
print("measured: date-led rows %d on %s, %d on the branch head, this row at position %d | %s"
      % (dl_base, BASE_SHA[:9], dl_walked, dl_pos + 1, dl_says))
MERGE_SINCE = len([c for c in sh("git", "rev-list", "--merges", "%s..%s" % (BOOKED_HEAD, HEAD))[1].split() if c])
ID_MOVES = len([c for c in sh("git", "log", "--format=%H", "HEAD", "--grep", "ADM-004p's decision id")[1].split() if c])
print("measured: %d merges of main and %d decision-id moves sit between the booked walk %s and this head %s"
      % (MERGE_SINCE, ID_MOVES, BOOKED_HEAD, HEAD[:9]))
vals.update(dl3=dl_base, dl4=dl_walked, retrial=retried, dlnew=dl_says, supshort=supshort, cancel=CANCEL,
            cstat=cstat, nmoves="main merged %s times since that walk, %s of them moving this entry's decision id "
            "again", nmrg=word(MERGE_SINCE))


def dl_count(ref):
    """Date-led rows at a ref, and the 1-based index of this unit's row there - None where the row is not yet filed."""
    ls = [l for l in show(ref + ":" + dl_path).split("\n") if l.startswith("| 2026-")]
    return len(ls), next((n + 1 for n, l in enumerate(ls) if l.startswith("| 2026-12-26 | ADM-004p (")), None)


_dh = []
for _t in WALKS:
    _n, _p = dl_count(_t[1])
    _dh.append("%d on `%s`%s" % (_n, _t[1], "" if _p else " (no row of this unit's yet)"))
dl_base, dl_at_base = dl_count(BASE_SHA)
assert dl_base == vals["dl3"], "two counts of main's tip disagree"
print("measured: date-led rows at the walked heads: %s | %d at main's tip %s, row present there: %s"
      % ("; ".join(_dh), dl_base, BASE_SHA[:9], bool(dl_at_base)))
vals.update(dlhist=", ".join(_dh), dlmain="" if dl_at_base else " which carries no row of this unit's")

md_pairs = [
    (re.escape("booked VERIFIED 6+0-6 on github-actions run %s (gitHead == testedCodeSha == %s, capturedAt %s, "
               "0 exceptions / 0 consoleErrors / 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / "
               "unusedClaims 0)" % (BOOKED_RUN, BOOKED_HEAD, BOOKED_STAMP)),
     "booked VERIFIED 6+0-6 on github-actions run %(run)s (gitHead == testedCodeSha == %(head)s, capturedAt %(stamp)s, 0 exceptions / 0 consoleErrors / 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / unusedClaims 0)", 1),
    (r"with register-evidence-kinds\.json re-pinned 140 -> 141 rows and 98 -> 99 CI kinds, register-run-claims\.json refreshed by its own --fetch over the same run, and the coverage ledger regenerated so that exactly the nine topic rows differ \(974 topics, --check clean\)",
     "with register-evidence-kinds.json re-pinned %(kmain)d -> %(know)d rows and %(kmc)d -> %(koc)d CI kinds against main's tip %(mb)s, register-run-claims.json refreshed by its own --fetch over the same run, and the coverage ledger regenerated so that %(covdiff)s topic rows differ from that base - %(covours)s rows this unit re-scored and %(covmain)s the base's own - at %(topics)s topics with --check clean", 1),
    (r"No product file moved in the booking commits: git diff --name-only 6bc586e7e HEAD names eight docs/qa paths and six docs/workspace paths - the suite register row, the re-scored parity rows, the two pinned evidence files, the command register and the first-run table held to main's bytes, this unit's decision entry, this acceptance row and the scripts that wrote and measured them - nothing under src/ or apps/web/\.",
     "No product file moved in the booking commits: measured against the branch head %(bh)s, `git diff --name-only %(bh)s` together with the untracked files this booking adds under its own evidence directory is @@NQA@@ docs/qa path@@QAS@@ and @@NWS@@ docs/workspace path@@WSS@@ - @@QAPATHS@@, and nothing under src/ or apps/web/. %(postwalk)s. The hold survived every one of the %(nmrg)s merges under this head, measured on the walked tree: %(ndrift)d default_visible cells differ from %(mb)s, the only ids the base lacks are the two rows this unit adds, and icon-first-run.tsv is byte-identical to %(mb)s's blob", 1),
    (r"witness\.json 19,906 bytes and seven screenshots in the artifact",
     "witness.json %(size)s bytes and %(shots)s screenshots in the artifact", 1),
    (re.escape("including that the head moved after it was already green so the booked walk is run %s on %s while the "
               "superseded green is run %s on %s" % (BOOKED_RUN, BOOKED_HEAD, WALKS[0][0], WALKS[0][1])),
     "including that the head moved %(nsup)s times after a walk was already green, so the booked walk is the run cited "
     "above, on %(head)s (%(nmoves)s), while the superseded greens are %(supshort)s and the dispatch on the renumber "
     "head, run %(cancel)s, is %(cstat)s on Actions", 1),
    (r"the six apps/web/e2e node suites 124/124 \(harness-selectors 63, witness-control 18, witness-teardown 14, nav-flyout 14, witness-boot 12, ram-instrument 3\)",
     "the six apps/web/e2e node suites %(suites)s (%(suitedetail)s)%(retrial)s", 1),
    (r"and test_register_run_claim_gate = 71 passed", "and test_register_run_claim_gate = @@PYTEST@@ passed", 1),
    (r"line5-closure-census GREEN with register 141 rows and line-5 verified 33 / partial 1, and LINE5_CENSUS_CONTROL=1 refusing all 8 planted falsifications; register-run-claims --check clean \(134 citations, 130 distinct runs, 14 claims, 0 rows refusing\) and --control exit 0\.",
     "line5-closure-census GREEN with register %(regrows)s rows and line-5 verified %(ver)s / partial %(part)s, and LINE5_CENSUS_CONTROL=1 refusing all %(ctrl)s planted falsifications; register-run-claims --check clean (@@RCCENSUS@@) and --control exit 0; and the gate on the walked head is green on %(ngreen)d check runs, test (3.11) / test (3.12) / test (3.13) - the three first-run legs that failed on 1e14f35bd - included", 1),
    (r"Census: section 2\.1 date-led rows = 268 on the pre-booking head 6e1a1ea2d, 269 on the witnessed head 6bc586e7e, which already carried this row because the renumber that moved its decision id edited the same line, and 269 on the tree this row joins, where it is the newest of the 269\.",
     "Census: section 2.1 date-led rows = %(dlhist)s on the heads this contract walked before, %(dl3)d on main's tip %(mb)s%(dlmain)s, and %(dl4)d on the head this booking is committed onto %(bh)s, which is the tree this row joins and on which %(dlnew)s: the rows above it are other units' bookings that came in with main, not a second copy of this one.", 1),
]
sub(MD, [(re.compile(a), (b % vals), n) for a, b, n in md_pairs])

# The rewrite is itself a set of CI citations, so the run map is refreshed by the tool that owns it and the row's
# census is filled from that refresh - then re-measured, to show the fill did not move the number it wrote.
# The fetch crawls one `gh api .../actions/runs/<id>` per cited run and writes the pin once, at the end, so a single
# transient transport failure anywhere in that crawl loses the whole pass and exits 1 - measured on 2026-12-26, when
# `run 51508081882 unreadable: Error: Command failed: gh api ...` killed the first attempt at ~11:00 and the ledger
# cells were already rewritten. Retrying the crawl is the repair; silently keeping the stale pin would not be, since
# the map has to carry the run this booking cites. Attempts are printed so the record shows how many it needed.
FETCH_TRIES = 3
for attempt in range(1, FETCH_TRIES + 1):
    rc_f, out_f = sh("node", TOOLS + "/register-run-claims.mjs", "--fetch")
    if rc_f == 0:
        print("measured: register-run-claims --fetch green on attempt %d of %d" % (attempt, FETCH_TRIES))
        break
    print("fetch attempt %d/%d failed: %s" % (attempt, FETCH_TRIES, (out_f or "")[-300:]))
assert rc_f == 0, (rc_f, (out_f or "")[-400:])
RUNRE = re.compile(r"(\d+) citations, (\d+) distinct runs, (\d+) rows cite no run.*?(\d+) claims, (\d+) rows "
                   r"refusing", re.S)
rc_c1, out_c1 = sh("node", TOOLS + "/register-run-claims.mjs", "--check")
rc_c2, _ = sh("node", TOOLS + "/register-run-claims.mjs", "--control")
m1 = RUNRE.search(out_c1)
assert rc_c1 == 0 and rc_c2 == 0 and m1, (rc_c1, rc_c2, (out_c1 or "")[-400:])
print("measured: --fetch over the rewritten tree, --check clean and --control exit 0: %s" % ", ".join(m1.groups()))
sub(MD, [("@@RCCENSUS@@", "%s citations, %s distinct runs, %s claims, %s rows refusing"
          % (m1.group(1), m1.group(2), m1.group(4), m1.group(5)), 1)])
m2 = RUNRE.search(sh("node", TOOLS + "/register-run-claims.mjs", "--check")[1])
assert m2 and m2.groups() == m1.groups(), "filling the census moved the census"
_map = json.loads((REPO / TOOLS / "register-run-claims.json").read_bytes().decode("utf-8"))["runs"]
print("measured: the booked map carries run %s: %s | its entry %s" % (RUN, RUN in _map, _map.get(RUN)))
assert RUN in _map, "the fetched map does not carry the run both prose cells and the register row now cite"
# What the map can prove about this run, and what it cannot. `head_sha` is the ref the *workflow file* was read from:
# a workflow_dispatch on main records main's tip, and the commit the browser actually booted travels inside the
# artifact's own `gitHead == testedCodeSha` pair, compared against the walk above. Measured on run 51942788296: the
# map says 81935d64d while the artifact says c1818b92d, and the two are related only because the first is the second
# merge's other parent. So the assert judges the verdict plus that relation, not a field the workflow never carried.
assert _map[RUN]["status"] == "completed" and _map[RUN]["conclusion"] == "success", _map[RUN]
_parents = sh("git", "show", "-s", "--format=%P", HEAD)[1].split()
assert _map[RUN]["head_sha"] in _parents or _map[RUN]["head_sha"] == HEAD, \
    "the dispatch's ref is neither the tested head nor one of its parents: %s" % _map[RUN]
print("measured: the map's run %s says head_sha %s, the walked head's parents are %s, the artifact's tested sha is %s"
      % (RUN, _map[RUN]["head_sha"][:9], [p[:9] for p in _parents], HEAD[:9]))


def guard_tally():
    rc, out = sh(sys.executable, "-m", "pytest", *GUARDS, "-q")
    m = re.search(r"(\d+) passed", out)
    return rc, (int(m.group(1)) if m else None), out


rcp, tally, outp = guard_tally()
print("guard set pass 1 rc:", rcp, "| passed:", tally)
assert rcp == 0 and tally, outp[-1500:]
sub(MD, [("@@PYTEST@@ passed", "%d passed" % tally, 1)])
rcp2, tally2, _ = guard_tally()
print("guard set pass 2 rc:", rcp2, "| passed:", tally2)
assert rcp2 == 0 and tally2 == tally, "writing the tally changed the tally - re-read the failures"

# The surface proof carries its own pin, and it is this booking that moves it: the old sha, the run it belonged to and
# the read-set paths that made it stale are all already measured above, so the comment the file keeps is generated
# from the same numbers the ledger cites. Written as an LF file, which is what it is on disk.
PWS = pathlib.Path(REPO / "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/prove_walked_surface.py")
_raw = PWS.read_bytes().decode("utf-8")
_crlf = "\r\n" in _raw
_pw = _raw.replace("\r\n", "\n")
_old_pin = re.search(r'WITNESSED_HEAD = "([0-9a-f]{40})"', _pw).group(1)
assert _old_pin[:9] in [t[1] for t in WALKS], ("the surface proof is pinned somewhere other than a recorded walk",
                                              _old_pin[:9], [t[1] for t in WALKS])
# What made the old pin stale is the read-set diff between the head it names and the head being booked now: across
# several superseded walks that set is wider than any single merge's, and naming only the last merge's paths would
# understate the distance the pin is closing.
_pin_stale = [p for p in sh("git", "diff", "--name-only", _pin, HEAD)[1].replace("\r\n", "\n").split("\n")
              if p and any(p == r or p.startswith(r + "/") for r in READ_SET)]
assert _pin_stale, "the pin is not stale in the read set, so this booking has nothing to re-pin"
print("measured: %d read-set paths separate the proof's pin `%s` (run %s) from the head being booked: %s"
      % (len(_pin_stale), _old_pin[:9], PIN_RUN, ", ".join(p.split("/")[-1] for p in _pin_stale[:8])))
_new = ('WITNESSED_HEAD = "%s"   # run %s\'s own gitHead/testedCodeSha\n'
        '# Re-pinned from %s (run %s) by rebook_merged_witness.py: main landed commits that edited %s inside this read\n'
        '# set while those gates were running, so the older certificate went stale against the landed tree and this\n'
        '# dispatch booted the merge instead. The note below is the previous re-pin, kept as history.'
        % (HEAD, RUN, _old_pin, PIN_RUN,
           ", ".join("`%s`" % p.split("/")[-1] for p in _pin_stale[:6])
           + ("" if len(_pin_stale) <= 6 else " and %d more" % (len(_pin_stale) - 6))))
# Replace the whole physical pin line, inline comment included. Matching only the assignment would leave the old
# comment ("# run 51933002275's own gitHead/testedCodeSha") sitting on the last line of the new block, naming a run
# that no longer has anything to do with the sha above it.
_pinline = re.search(r'^WITNESSED_HEAD = "%s".*$' % _old_pin, _pw, re.M)
assert _pinline, "the pin line this booking is about to move is not where the head of the file says it is"
_pw = _pw[:_pinline.start()] + _new + _pw[_pinline.end():]
assert _pw.count('WITNESSED_HEAD = "%s"' % _old_pin) == 0
_pw = _pw.replace("the exact surface run 51889147029 booted", "the exact surface run %s booted" % RUN, 1)
# The proof's own preamble counted the superseded walks back when there were three of them. A stale count in a file
# whose whole job is refusing stale claims is worse than no count, so the clause becomes one this booking measures.
_stale_claim = "the reason two of this unit's three greens are superseded rather than booked"
assert _pw.count(_stale_claim) == 1, "the proof's preamble no longer says what this booking expects"
_pw = _pw.replace(_stale_claim, "the reason this pin trails %d recorded green walks and moves again for run %s"
                  % (len(WALKS), RUN), 1)
assert _pw.count("WITNESSED_HEAD = ") == 1 and _pw.count("run %s booted" % RUN) == 1
PWS.write_bytes(_pw.replace("\n", "\r\n").encode("utf-8") if _crlf else _pw.encode("utf-8"))
assert PWS.read_bytes().decode("utf-8").count('WITNESSED_HEAD = "%s"' % HEAD) == 1
print("re-pinned prove_walked_surface.py: %s -> %s (crlf %s), docstring run cite now %s"
      % (_old_pin[:9], HEAD[:9], _crlf, RUN))

rc_ps, out_ps = sh(sys.executable, "-u", "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/prove_walked_surface.py", "HEAD")
print("prove_walked_surface vs HEAD rc=%d | %s" % (rc_ps, " ".join(out_ps.strip().splitlines())[-150:]))
assert rc_ps == 0, "the walked surface is not the landed surface"
# Finally the drift audit itself is re-armed. Its whole use is asking whether main moved the lines this unit's cells
# quote, and that question is only as good as the base it asks from: leaving BASE on the head the *previous* booking
# pinned, while this booking has moved the cells two walks forward, would have the next reader measure drift from a
# tree nothing cites any more. The prose the file carries about its own base goes the same way, and every number in it
# comes from measurements this run already took - the pre-write audit above, the three merges the paragraph books.
ACD = REPO / "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/audit_cite_drift.py"
_araw = ACD.read_bytes().decode("utf-8")
_acrlf = "\r\n" in _araw
_ac = _araw.replace("\r\n", "\n")
_ob = re.search(r'^BASE = "([0-9a-f]{40})"', _ac, re.M)
assert _ob, "the audit no longer carries a 40-hex BASE this booking can move"
_old_base = _ob.group(1)
# The base has to be a head this booking knows. It is usually the head the cells cited before this write, but the
# seventh booking got as far as re-arming this file and then died on its own false premise, so the two can differ - and
# when they do, the comment has to say which one the drift figures were measured from rather than pretend they match.
assert _old_base[:9] in [t[1] for t in WALKS] + [HEAD[:9]], ("the audit's base is not a walk this booking knows",
                                                            _old_base[:9], [t[1] for t in WALKS])
assert _ac.count('BASE = "%s"' % _old_base) == 1 and _ac.count('startswith("### %s ")' % NEW_ID) == 1, \
    "the audit's base line or the entry it reads is not where this booking expects"
_rows = len(_found)
_ends = sorted({int(n) for _p, n, _w in _found})
_rn = re.search(r"renumber-only legs \(this unit moved the id, the line did not\): (\d+)", out_cd0 or "")
assert _rn and _rows and len(_ends) == 2, (out_cd0 or "")[-400:]
# "4 rows" is not "4 legs": the audit prints one row per (cell, endpoint) pair, so the numbers the comment records are
# read off the labels it printed rather than from a shape remembered from the last booking.
assert len({p for p, _n, _w in _found}) == 1, _found
_lab = sorted({m.strip() for m in re.findall(r"^   (.{14}) \S+:\d+ -> ", out_cd0 or "", re.M)})
assert _rows == len(_ends) * len(_lab) and 1 <= len(_lab) <= 3, (_rows, _ends, _lab)
_rpaths = sorted({p for mf in (MERGE, M_PREV, M_ANCESTOR) for p in mf["read_paths"]})
_rdirs = sorted({p.rsplit("/", 1)[0] + "/" for p in _rpaths})
# If git's HEAD is past the walked sha, the two blobs the audit compares differ by whatever moved; only a move under
# docs/ lets BASE be spelled as the walked sha while the tool reads product files from HEAD.
assert all(p.startswith("docs/") for p in after), "the audit's HEAD-side blobs are not the walked tree's product bytes"
_new_cmt = textwrap.fill(
    "The head this unit's two ledger cells were *written against*, which is the comparison that has meaning: it asks "
    "whether anything since has moved the lines they quote. Re-arming this pin is part of a booking: run %s booted "
    "`%s` and both cells now cite that walk, so it is the head later merges get measured from. `--base=<ref>` audits "
    "against an older head without touching this file, which is how the re-booking instrument proves the legs it "
    "carried across %s merges: run against `%s`, the head those cells cited before this write%s, the audit came back "
    "rc=1 with %d rows - the %d endpoints of the one harness leg, quoted by %d of the three cells the audit reads - "
    "and %d line whose only difference was this unit's own decision-id renumber."
    % (RUN, HEAD[:9], word(len((MERGE, M_PREV, M_ANCESTOR))), BOOKED_HEAD[:9],
       "" if _old_base == BOOKED_HEAD else " while this file still stood based on `%s`, which that abandoned booking "
                                           "re-armed it to" % _old_base[:9],
       _rows, len(_ends), len(_lab), int(_rn.group(1))), 116, break_long_words=False, break_on_hyphens=False)
_new_cmt = "\n".join("# " + l for l in _new_cmt.split("\n"))
_cm = re.search(r"^# The head this unit's two ledger cells were.*?decision-id renumber\.$", _ac, re.S | re.M)
assert _cm, "the audit's base comment is not the paragraph this booking expects to rewrite"
_ac = _ac[:_cm.start()] + _new_cmt + _ac[_cm.end():]
# The docstring's account of what main did inside the walked tree names two merges, three landings and four directories
# - all of them the previous walk's. Rewritten from the same three merge_facts the ledger paragraph cites, with the
# trailing judgement kept byte-for-byte from the file rather than retyped here.
_dm = re.search(r"The \w+ merges of main inside the walked tree.*?it reads\s+like\s+evidence\.", _ac, re.S)
assert _dm, "the audit's docstring no longer carries the merges paragraph this booking re-arms"
_body = _dm.group(0)
_p0 = _ac.rindex("\n\n", 0, _dm.start()) + 2      # the docstring paragraph holding the sentence begins here
_tail = re.sub(r"\s+", " ", _body[_body.index("Every leg into"):])
_full = ("The %s merges of main inside the walked tree (`%s`, `%s`, `%s`) took %d, %d and %d of main's commits and "
         "edited %d paths inside the harness read set, under %s. "
         % (word(len((MERGE, M_PREV, M_ANCESTOR))), M_ANCESTOR["merge"][:9], M_PREV["merge"][:9], MERGE["merge"][:9],
            M_ANCESTOR["ncommits"], M_PREV["ncommits"], MERGE["ncommits"], len(_rpaths),
            ", ".join("`%s`" % d for d in _rdirs[:-1]) + " and `%s`" % _rdirs[-1])) + _tail
# The fill has to be given the whole paragraph, not just the new sentence: the sentence starts mid-line in this file,
# so splicing a filled block in at the match's start would leave the line it landed on over-long. Whitespace is
# collapsed on both sides of the swap, so the prose that stays is the same prose, and only its wrapping moves.
_old_sent = re.sub(r"\s+", " ", _body)
_para = re.sub(r"\s+", " ", _ac[_p0:_dm.end()]).strip()
assert _para.count(_old_sent) == 1, "the merges sentence is not a clean substring of its own paragraph"
_new_para = textwrap.fill(_para.replace(_old_sent, _full), 118, break_long_words=False, break_on_hyphens=False)
assert max(len(l) for l in _new_para.split("\n")) <= 118, "the re-filled paragraph broke past the file's column"
_ac = _ac[:_p0] + _new_para + _ac[_dm.end():]
_ac = _ac.replace('BASE = "%s"' % _old_base, 'BASE = "%s"' % HEAD, 1)
assert _ac.count('BASE = "%s"' % HEAD) == 1 and _old_base not in _ac and "The two merges of main" not in _ac
compile(_ac, str(ACD), "exec")
ACD.write_bytes(_ac.replace("\n", "\r\n").encode("utf-8") if _acrlf else _ac.encode("utf-8"))
print("re-armed audit_cite_drift.py: base %s -> %s, %d read-set paths under %d dirs named in its docstring, %d drift "
      "rows / %d renumber-only recorded in its comment (crlf %s)"
      % (_old_base[:9], HEAD[:9], len(_rpaths), len(_rdirs), _rows, int(_rn.group(1)), _acrlf))
rc_cd, out_cd = sh(sys.executable, "-u", "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/audit_cite_drift.py")
_cd = (out_cd or "").strip().splitlines()
print("cite drift re-armed at %s rc=%d | %s | %s" % (HEAD[:9], rc_cd, _cd[0] if _cd else "",
                                                     next((l for l in _cd if "renumber-only" in l), "")))
assert rc_cd == 0, "the re-armed audit is not green: %s" % " | ".join(_cd[:8])

# The path census is filled last, from the tree exactly as the commit will carry it: the --fetch above added a path
# of its own, and so did re-pinning the surface proof and re-arming the drift audit. Counting earlier would book a
# shorter booking set than the one being committed, which is the kind of number a ledger should not carry.
booking3, qa3, ws3 = booking_set()
print("booking set at the commit: %d paths, docs/qa %d %s, docs/workspace %d %s"
      % (len(booking3), len(qa3), qa3, len(ws3), ws3))
sub(MD, [("@@NQA@@", word(len(qa3)), 1), ("@@QAS@", "" if len(qa3) == 1 else "s", 1),
         ("@@NWS@", word(len(ws3)), 1), ("@@WSS@", "" if len(ws3) == 1 else "s", 1),
         ("@@QAPATHS@@", "; ".join("`" + p + "`" for p in qa3 + ws3), 1)])
assert booking_set()[0] == booking3, "counting the booking set changed it"

back = MD.read_bytes().decode("utf-8")
bl = back.split("\r\n")
row = next(l for l in bl if l.startswith("| 2026-12-26 | ADM-004p ("))
dl_now = sum(1 for l in bl if l.startswith("| 2026-"))
print("matrix row at file line:", bl.index(row) + 1, "| fields:", len(row.split("|")) - 2,
      "| cell lengths:", [len(c.strip()) for c in row.split("|")])
print("date-led rows now: %d | leftovers: booked stamp %d | new run %d | sentinels %d | 124/124 %d | cited run "
      "counts %s | %s in row %d" % (dl_now, back.count(BOOKED_STAMP), back.count(RUN),
                                    sum(back.count(s) for s in ("@@PYTEST@@", "@@RCCENSUS@@", "@@NQA@@", "@@NWS@@",
                                                                "@@QAS@@", "@@WSS@@", "@@QAPATHS@@")),
                                    back.count("124/124"),
                                    {**{t[0]: back.count(t[0]) for t in WALKS}, CANCEL: back.count(CANCEL)},
                                    OLD_ID, row.count(OLD_ID)))
assert len(row.split("|")) - 2 == 4 and row.split("|")[0] == "" and row.split("|")[-1] == ""
assert back.count(BOOKED_STAMP) == 0 and row.count(OLD_ID) == 0, "the row still cites the superseded artifact or id"
assert back.count(RUN) == 1 and all(back.count(t[0]) == 1 for t in WALKS) and back.count(CANCEL) == 1
assert not any(s in back for s in ("@@PYTEST@@", "@@RCCENSUS@@", "@@NQA@@", "@@NWS@@", "@@QAS@@", "@@WSS@@",
                                   "@@QAPATHS@@")), "sentinel left"
assert dl_now == dl_walked, "the row count moved under the write"
assert "%(" not in row, "a format placeholder survived into the row"
assert LEG_NEW in REG.read_bytes().decode("utf-8") and LEG_NEW in MD.read_bytes().decode("utf-8")
sys.exit(0)
