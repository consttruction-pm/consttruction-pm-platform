"""Re-point D-731 and ADM-004p's acceptance row at the walk on the src citation repair, and measure main under it.

Main keeps moving under this unit. Its head at the last booked walk (`6bc586e7e`, run 51889147029) is a measured number
of merges behind this one, and every step of that distance is in the table below with the reason it went stale. Some
of the moves are the kind a path count shows - main edited files inside the witness harness's own read set, so
`prove_walked_surface.py` prints REFUSE and a dispatch is owed. Three were the kind no path count shows: main gave a
decision id to its own entry while this entry carried it - D-727 (PUB-001c's #2853), D-729 (#2858's line-4 row-101c
landing) and D-730, which main filled twice over without anyone noticing, because #2864's HS-029 entry and #2863's
PUB-001e entry both claim it and #2863 landed last. The register therefore held two `### D-727` blocks and then three
`### D-730 ` ones on the merged tree, and a shipped `D-730 §N` comment citation resolved to whichever entry a reader
met first. `renumber_after_pub001c.py` moved this unit to D-729 blame-scoped, `renumber_after_hs028.py` to D-730 and
`renumber_after_hs029.py` to D-731; a renumber rewrites the comment text of the very files the harness reads, so each
of them owed a dispatch too.

The walk before this one went stale a fourth way, and it is worth naming because no path count of main's shows it
either: #2863 landed `src-citation-coverage.mjs`, which continues a bare `:N` from the nearest `pages.txt` anchor in
the same comment block. Under that grammar this unit's own comment `:425-427` in `privilege_gates.py` became a
citation of engineering-v26 page 425 - the table of contents - so the pinned unanchored set read 57 against a tree
holding 58 and `test (3.11)` went red on a head whose browser walk had passed. `5baab11fb` names the module instead,
which is the repair PUB-001e landed for the same shape elsewhere, and the gate reads 144 cites / 57 unanchored / grown
0 with `tests/test_src_citation_coverage.py` at 17 passed. Naming the file is an edit inside `src/construction_pm/`,
so the read set moved and the walk had to boot the repaired head: run 52040488286 on `5a4ebf86c` is superseded here,
not because it was ever booked anywhere but because a further walk exists.

Run 51942788296 on `c1818b92d` came back green 6/6 and was never booked: this instrument died on a
premise of its own - it asserted that the Actions run map's `head_sha` is the sha the browser booted, when that field
records only the ref the workflow file was read from - and the two ledger cells were reset to the last booked head
rather than left half-written. The repair is both halves: the assert now judges the verdict plus the parent
relationship (see the map check near the end), and the merge of main that followed made a further dispatch necessary
anyway, because #2857's PWRC-19 leg edited `apps/web/src/workspace-project-website.test.ts` inside the read set.

So the head this booking rests on - the run named in `RUN`/`ART` above, on the sha that artifact reports - sits under a
measured window of merges rather than a counted-by-hand number of them: the instrument walks `rev-list --merges` back
from the tested sha until it reaches the
oldest merge that carried any of main's colliding `### D-730 ` entries onto this branch, and writes one sentence per
merge in that window - which commits main brought in, which of the paths they edited fall inside the read set that
`prove_walked_surface.py` prints, and which superseded green walk booted each one. The renumber's own diff is read out
of the commit that actually moved the id (`git log -G`), not out of a rev range between two merges - a range between
merges also contains main's commits, and summing those into "the renumber changed N lines" would book a number this
unit never wrote. The list of ids this entry has been filed under is read the same way, out of the register blob at
each commit that touched it, so the sentence about the unit's own earlier moves does not have to be retyped by hand.

Every number it writes is measured in this process, on the merged tree, at execution time:

  * the artifact's own head pair, timestamps, scenario triple, failure counts, noise attribution, byte size and
    screenshot count, and HEAD == the walked sha;
  * every merge in the measured window's own shape from git - which parent is main's on each, how many commits each
    took, how many of the paths it edited fall inside the read set, that set read out of `prove_walked_surface.py`
    rather than duplicated here, and which superseded walk booted it - plus every merge that carried one of main's
    colliding decision entries in, which is what the window stops on;
  * the ids this entry has been filed under, read out of the register blob at each commit that touched it, which is
    what the entry's sentence about its own earlier moves and the acceptance row's move count are built from;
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
import shutil
import subprocess
import sys
import tarfile
import textwrap

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
TOOLS = "docs/qa/tools/v26-help-parity-audit"
DECP = "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"   # the decision ledger, spelled the way git names it
REG = REPO / DECP                                     # the same file, as the path this script writes through
# This unit's own evidence folder, which is where the instruments this booking cites live.
EVID = REPO / "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26"
MD = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
RUN = "52060071694"                                            # the walk booted on main's #2871 landing
# The artifact path is derived from the run it came out of: the run id names both the download directory and every
# ledger cell, so re-pointing a booking has to be one edit rather than a hunt through the file for the last one.
ART = pathlib.Path(
    "D:/Temp/adm004p-witness-%s/apps/web/e2e/artifacts/adm004p-global-activity-codes-v26/witness.json" % RUN
)
# Every green walk this contract has produced, oldest first, with the reason each one went stale. The paragraph the
# instrument writes enumerates this table, so a further walk costs a row here rather than a sentence hunt. A merge of
# main is named by its own sha, never by an ordinal: seven of them sit between the booked head and this one and the
# count depends on where the reader starts, which is exactly the kind of number a ledger should not have to defend.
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
     "came out of a merge of main, passed 6/6 and was never booked: the host lost power in the middle of that "
     "booking and the two ledger cells were reset to the last booked head rather than left half-written",
     "never booked, the host died mid-write"),
    ("51933002275", "c238ea443", "2026-12-26T10:15:04.324Z",
     "was green on the D-727 to D-729 renumber of the merged tree and went stale before its booking ran, when main "
     "moved the harness read set again", "the D-727 to D-729 renumber"),
    ("51942788296", "c1818b92d", "2026-12-26T11:46:07.694Z",
     "was green 6/6 on the merge of main at `c1818b92d` and was never booked either: this instrument asserted that "
     "the Actions run map records the sha the browser booted, which it does not, and the cells were reset to the "
     "last booked head while that premise was being replaced",
     "never booked, this instrument's run-map premise"),
    ("52031627243", "0f2532f76", "2026-12-27T00:32:40.021Z",
     "was green 6/6 on the merge of main at `0f2532f76`, which took #2857's PWRC-19 witness fix and line-4 row "
     "101c's landing, and went stale for this write because main's #2861 then edited `apps/web/e2e/preview-e2e.mjs` - "
     "a path inside the read set", "superseded by main's #2861 landing"),
    ("52036645291", "0ba5e3ad3", "2026-12-27T01:16:03.306Z",
     "was green 6/6 on the merge of main at `0ba5e3ad3`, which took #2860's group switch and #2861's keyboard-matrix "
     "fix, and went stale twice over: main's #2863 and #2864 then landed commits under `src/construction_pm/` - inside "
     "the read set - and this unit's own decision id moved off the D-730 those two shared",
     "superseded by main's #2863/#2864 landings and the D-730 to D-731 renumber"),
    ("52040488286", "5a4ebf86c", "2026-12-27T01:52:29.858Z",
     "was green 6/6 on the renumbered head `5a4ebf86c` and went stale on a reading of this unit's own comment rather "
     "than on one of main's: PUB-001e's new gate continues a bare `:N` from the nearest `pages.txt` anchor in the same "
     "block, so the `:425-427` under the `codes` namespace counted as a citation of engineering-v26 pages.txt - "
     "%(before)s unanchored against a pinned %(pinned)s, and `test (3.11)` red on that head for the first time in this "
     "contract. Naming the module in `%(fix)s` is the repair main landed for the same shape in "
     "`ai_action_decision_tools.py`, and "
     "the gate now reads %(cites)s cites with %(after)s unanchored, grown none - an edit inside "
     "`src/construction_pm/`, which is the read set",
     "superseded by the src citation repair that turned test (3.11) green"),
    ("52043757548", "f93bcf893", "2026-12-27T02:23:17.293Z",
     "was green 6/6 on the citation-repair head `f93bcf893`, carried two further landings of main without moving "
     "(both measured to leave the read set and the two held tables alone) and went stale on the third: `dfa60977d` "
     "(PWRC-21, #2871) fixed the labels the witness was rewriting by editing one line of "
     "`apps/web/e2e/preview-e2e.mjs`, which is inside this harness's read set, so the certificate describes a tree "
     "this branch no longer ships",
     "superseded by main's #2871 landing inside preview-e2e.mjs"),
]
BOOKED_RUN, BOOKED_HEAD, BOOKED_STAMP = WALKS[1][:3]           # what the two cells carry until this write
LAST_RUN, LAST_HEAD = WALKS[-1][:2]                            # the most recent superseded green walk
BASE_REF = "origin/main"
OWNER_REPO = "consttruction-pm/consttruction-pm-platform"
OLD_ID = "D-730"        # the id main filled twice over - PUB-001e's #2863 landed on HS-029's #2864 claim
NEW_ID = "D-731"          # this unit's id after PUB-001b took D-727, PUB-001c took D-728, HS-028 took D-729 and two
                          # line-3/line-4 landings took D-730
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


def elist(items, quote="`%s`"):
    """"a" / "a and b" / "a, b and c" - so a sentence written from a measured list stays grammatical at any length."""
    s = [quote % i for i in items]
    return s[0] if len(s) == 1 else ", ".join(s[:-1]) + " and " + s[-1]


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

# --- what sits between the walked head and the branch head ---------------------------------------------------------
# Measured from the shas rather than from the word HEAD: this script's `HEAD` is the artifact's testedCodeSha while
# git's HEAD is the branch head past it, so a literal "HEAD..%s" range is empty on its face and would have to be a
# landing of nothing at all. Both a booking's own commit and a merge of main can live in that span, and they need
# different sentences - only one of them is a reason to doubt the artifact.
_ahead = [c for c in sh("git", "rev-list", "%s..%s" % (HEAD, BH))[1].split() if c]
_own = [c for c in sh("git", "rev-list", "%s..%s" % (HEAD, BH), "^%s" % BASE_SHA)[1].split() if c]
_land = [c for c in _ahead if c not in _own]
own_only = bool(_ahead) and len(_own) == len(_ahead)
after = [p for p in sh("git", "diff", "--name-only", HEAD, BH)[1].replace("\r\n", "\n").split("\n") if p]
after_docs = [p for p in after if p.startswith("docs/")]
after_out = [p for p in after if not p.startswith("docs/")]
after_ndocs = len(after_docs)
# Split the span the same two ways git does: commits, by whether they are reachable from main's tip, and paths, by
# whether they sit under docs/. The partition is asserted, because every sentence below counts on it - and because a
# path outside docs/ that main did not land would be this unit's own product edit, which no walk of `HEAD` proves.
_own_work = [c for c in sh("git", "rev-list", "--no-merges", "%s..%s" % (HEAD, BH), "^%s" % BASE_SHA)[1].split() if c]
_merges_in = [c for c in sh("git", "rev-list", "--merges", "%s..%s" % (HEAD, BH), "^%s" % BASE_SHA)[1].split() if c]
own_paths = [p for c in _own_work for p in sh("git", "diff", "--name-only", c + "^", c)[1]
             .replace("\r\n", "\n").split("\n") if p]
main_paths = {p for p in sh("git", "diff", "--name-only", HEAD, BASE_SHA)[1].replace("\r\n", "\n").split("\n") if p}
assert bool(_ahead) == bool(after), ("a commit range and a path range disagree about what follows the walk: %d "
                                     "commit(s), %d path(s)" % (len(_ahead), len(after)))
assert len(_own) == len(_own_work) + len(_merges_in) and len(_ahead) == len(_own) + len(_land), \
    ("the span does not partition into own work, own merges, and main's landings", _own, _own_work, _merges_in, _land)


def inset(paths):
    """Which of main's further-changed paths are product surface: the read set, or one of the two held tables."""
    return [p for p in paths if any(p == r or p.startswith(r + "/") for r in READ_SET) or p in (REGISTER, ICONS)]


# A landing between the walk and this booking is allowed on a measured condition, not on a claim: that nothing in the
# span reaches the read set or a held table, which is what the two asserts below prove, and walkstate then names it a
# landing rather than calling it this unit's commit. What used to stand here - first `assert own_only or not after`,
# then `assert after_ndocs == len(after)` - refused every landing, which the fifth merge of main made false while the
# artifact it books stayed sound: main's legs land harnesses and tests outside this unit's read set all the time.
assert not inset(after), "what followed the walk reached the read set or a held table, so the walk is stale"
assert all(p.startswith("docs/") for p in own_paths), ("this unit's own commit(s) after the walk moved a product "
                                                      "path, which the walked head does not carry",
                                                      [p for p in own_paths if not p.startswith("docs/")])
assert set(after_out) <= main_paths, ("a path outside docs/ follows the walk that main's tip does not differ on, so it "
                                      "is this unit's own product edit and cannot be booked as a landing",
                                      sorted(set(after_out) - main_paths))
assert not after_out or _land, ("a path outside docs/ follows the walk with no landing of main to attribute it to",
                                after_out)


def after_split():
    """The measured span between the walked head and the branch head, phrased from the two path lists."""
    return ("all %s of them under `docs/`" % word(len(after)) if not after_out else
            "%s under `docs/` and %s outside it - %s, which %s brought in"
            % (word(len(after_docs)), word(len(after_out)), elist("`%s`" % p for p in after_out),
               elist("`%s`" % c[:9] for c in _land)))


def landing_clause():
    """Whose commits and which shas sit between the walked head and the branch head, from the measured lists."""
    if own_only:
        return "none of main's, this unit's own work under `docs/` alone"
    who = ("nothing of main's" if not _land else
           "%s %s of main's in %s" % (word(len(_land)), "commit" if len(_land) == 1 else "commits",
                                      elist("`%s`" % c[:9] for c in _land)))
    return "%s, taken into %s %s" % (who, "the merge" if len(_merges_in) == 1 else "the merges",
                                     elist("`%s`" % c[:9] for c in _merges_in))


print("measured: %d commit(s) and %d paths separate the walked head %s from the branch head %s - %d of them this "
      "branch's own (%d non-merge, %d merge%s), %d of main's | %d path(s) under docs/, %d outside it %s"
      % (len(_ahead), len(after), HEAD[:9], BH[:9], len(_own), len(_own_work), len(_merges_in),
         "" if len(_merges_in) == 1 else "es", len(_land), after_ndocs, len(after_out), after[:6]))

# --- the gate that read this unit's comment as a Help line ---------------------------------------------------------
# Why the walk in the last table row went stale is a number inside another unit's tool, so both sides of it are measured
# here instead of being carried over from the repair commit's message: the tree that walk booted, and this one. The old
# tree comes out of `git archive` into a temp directory because the tool is given a path rather than a ref, and the
# baseline is only ever read - this unit does not re-pin another gate's anchors.
CITE_TOOL, CITE_BASE = REPO / TOOLS / "src-citation-coverage.mjs", REPO / TOOLS / "src-citation-anchors.json"
# Which superseded walk this is about is read out of the table rather than guessed from its position: the row holding the
# placeholders names the head whose comment tripped the gate, and the temp directory is keyed on that head. Keyed on the
# newest row instead, appending a row to the table would silently move this measurement onto a tree that no longer
# carries the trap - measured on 2026-12-27, where the newest green walk sat *after* the repair and read grown 0.
_cite_rows = [t for t in WALKS if any("%(" in x for x in t)]
assert len(_cite_rows) == 1, ("the citation-drift prose is not owned by exactly one table row",
                              [t[0] for t in _cite_rows])
CITE_TRAP = _cite_rows[0]
CITE_OLD = pathlib.Path("D:/Temp/adm004p-cite-old-%s" % CITE_TRAP[1])


def _cite_tree_files():
    return sorted(l for l in sh("git", "ls-tree", "-r", "--name-only", CITE_TRAP[1], "src")[1]
                  .replace("\r\n", "\n").split("\n") if l)


def _cite_dir_files():
    if not (CITE_OLD / "src").is_dir():
        return []
    return sorted(str(p.relative_to(CITE_OLD)).replace("\\", "/") for p in CITE_OLD.rglob("*")
                  if p.is_file() and p.suffix != ".tar")


# A directory left by an earlier run is reused only after it is counted against the tree it claims to hold: an
# extraction interrupted by the launcher trap would otherwise feed the gate a half tree and read as a citation verdict.
if _cite_tree_files() != _cite_dir_files():
    shutil.rmtree(CITE_OLD, ignore_errors=True)
    CITE_OLD.mkdir(parents=True, exist_ok=True)
    # Written as a file rather than piped through a shell: on Windows `git archive src | tar -x -C D:\Temp\...` reaches
    # tar with the destination mangled into `D\\:\\\\Temp\\...`, and tar then tries to open it as an archive.
    _tar = CITE_OLD / "src.tar"
    _rc, _out = sh("git", "archive", "--format=tar", "-o", str(_tar), CITE_TRAP[1], "src")
    assert _rc == 0 and _tar.is_file(), (_rc, _out[-300:])
    with tarfile.open(str(_tar)) as _tf:
        _tf.extractall(str(CITE_OLD), filter="data")
    _tar.unlink()
assert _cite_tree_files() == _cite_dir_files(), "the temp tree the gate is pointed at is not the walk's `src/`"


def cite_judge(src_dir):
    rc, out = sh("node", str(CITE_TOOL), "--src=%s" % str(src_dir), "--help-root=docs/reference/help",
                 "--baseline=%s" % CITE_BASE)
    m = re.search(r"files (\d+) carriers (\d+) cites (\d+) anchored (\d+) unanchored (\d+)", out)
    b = re.search(r"baseline pinned (\d+) today (\d+) grown (\d+) shrunk (\d+)", out)
    assert m and b, out[-500:]
    return dict(files=m.group(1), carriers=m.group(2), cites=m.group(3), anchored=m.group(4), unanchored=m.group(5),
                pinned=b.group(1), today=b.group(2), grown=b.group(3), shrunk=b.group(4), rc=rc,
                green="GREEN" in out, news=[l.split()[-1] for l in out.split("\n") if "unanchored-new" in l])


CITE_BEFORE, CITE_AFTER = cite_judge(CITE_OLD / "src"), cite_judge(REPO / "src")
print("measured: the gate on the tree the citation row's walk booted (`%s`, run %s): %s cites, %s unanchored against a "
      "pinned %s, grown %s, new %s" % (CITE_TRAP[1], CITE_TRAP[0], CITE_BEFORE["cites"], CITE_BEFORE["unanchored"],
                                       CITE_BEFORE["pinned"], CITE_BEFORE["grown"], CITE_BEFORE["news"]))
print("measured: the same gate on this tree: %s files, %s carriers, %s cites, %s anchored, %s unanchored, grown %s, "
      "shrunk %s, verdict %s" % (CITE_AFTER["files"], CITE_AFTER["carriers"], CITE_AFTER["cites"],
                                 CITE_AFTER["anchored"], CITE_AFTER["unanchored"], CITE_AFTER["grown"],
                                 CITE_AFTER["shrunk"], "GREEN" if CITE_AFTER["green"] else "RED"))
assert CITE_BEFORE["grown"] == "1" and len(CITE_BEFORE["news"]) == 1 and "privilege_gates.py" in CITE_BEFORE["news"][0], \
    ("the supersession this row states is not the one the gate measures", CITE_BEFORE)
assert CITE_AFTER["green"] and CITE_AFTER["rc"] == 0 and CITE_AFTER["grown"] == "0" and CITE_AFTER["shrunk"] == "0" \
    and CITE_AFTER["unanchored"] == CITE_AFTER["pinned"], ("the citation gate is not clean on the head this walk "
                                                           "boots", CITE_AFTER)
CITE_VARS = dict(before=CITE_BEFORE["unanchored"], pinned=CITE_BEFORE["pinned"], after=CITE_AFTER["unanchored"],
                 cites=CITE_AFTER["cites"], carriers=CITE_AFTER["carriers"], files=CITE_AFTER["files"],
                 anchored=CITE_AFTER["anchored"])
_fix = [c for c in sh("git", "log", "--format=%H", "-S", "privilege_gates.py:425-427", HEAD, "--",
                      "src/construction_pm/privilege_gates.py")[1].split() if c]
assert len(_fix) == 1, ("the commit that named the module is not a single measured answer", _fix)
CITE_VARS["fix"] = _fix[0][:9]
print("measured: %s named the module the reason is written in" % _fix[0][:9])
for _i, _t in enumerate(WALKS):
    if any("%(" in x for x in _t):
        WALKS[_i] = tuple(x % CITE_VARS for x in _t)

# Main is a moving target: it can land again after the branch merged it. Count what came after, and judge whether any
# of it is owed a re-dispatch (read set) or a re-derivation of the CB-62c hold (the two held tables). Anchored on the
# branch head, not the walked one: the merge the branch took is what defines "past it", and the walked sha sits under
# that merge, so measuring from it would credit older landings to the newest one.
after_tip = [l for l in sh("git", "log", "--format=%h %s", "%s..%s" % (BH, BASE_SHA))[1]
             .replace("\r\n", "\n").split("\n") if l]
mb_now = sh("git", "merge-base", BH, BASE_SHA)[1].strip()
after_paths = [p for p in sh("git", "diff", "--name-only", mb_now, BASE_SHA)[1].replace("\r\n", "\n").split("\n") if p]
after_read = [p for p in after_paths if any(p == r or p.startswith(r + "/") for r in READ_SET)]
after_held = [p for p in after_paths if p in (REGISTER, ICONS)]
print("measured: main landed %d commit(s) after the branch merged it (merge base %s): %d paths, %d in the read set, "
      "%d in the held tables" % (len(after_tip), mb_now[:9], len(after_paths), len(after_read), len(after_held)))
for t in after_tip:
    print("   ", t[:110])
assert rc_walk == 0, "the branch head does not descend from the walked commit"
assert not after_read, "main moved the walked surface after the merge, so a further dispatch is owed"
assert not after_held, "main changed a table this unit holds, so the hold must be re-derived"

tip_paths = inset(after_paths)
assert not tip_paths, "inset() and the asserts above disagree about main's further landing"
_between = (
    "the head the browser booted, `%s`, is also the head this booking is committed onto" % HEAD[:9]
    if HEAD == BH else
    "the %s commit%s between the head the browser booted (`%s`) and the head this booking is committed onto (`%s`) %s "
    "this unit's own, under docs/" % (word(len(_ahead)), "" if len(_ahead) == 1 else "s", HEAD[:9], BH[:9],
                                      "is" if len(_ahead) == 1 else "are")
    if own_only else
    "%s separate the head the browser booted (`%s`) from the head this booking is committed onto (`%s`): this unit's "
    "own work under `docs/` and %s; the paths in that span are %s"
    % (word(len(_ahead)) + " commits", HEAD[:9], BH[:9], landing_clause(), after_split()))
tipmove = (
    "Main has landed nothing further past that merge: `git rev-list --count %s..origin/main` is 0, and %s, so the "
    "artifact and this row ship the same bytes on the surface this walk certifies" % (BH[:9], _between)
    if not after_tip else
    "Main's tip has moved %s commit%s past it - %s - and of the %d path%s %s change, %s inside the harness's "
    "read set or the two tables this unit holds (`git rev-list --count %s..origin/main` is %d), so the artifact still "
    "describes the product tree this row ships and neither a dispatch nor a re-derivation is owed"
    % (word(len(after_tip)), "" if len(after_tip) == 1 else "s",
       "; ".join("`%s`" % t.strip()[:92] for t in after_tip), len(after_paths),
       "" if len(after_paths) == 1 else "s", "that commit" if len(after_tip) == 1 else "those commits",
       "none is" if len(after_paths) == 1 else "none are", BH[:9], len(after_tip)))



def newest_merge(ref):
    """The merge commit a walked head descends from, which is not always the head itself: a renumber boots on top."""
    c = [x for x in sh("git", "rev-list", "--merges", "-n", "1", ref)[1].split() if x]
    return c[0] if c else None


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
    edited = [p for p in sh("git", "diff", "--name-only", base, theirs)[1].replace("\r\n", "\n").split("\n") if p]
    return dict(merge=m, parents=ps, ours=ours, theirs=theirs, base=base, ncommits=n, paths=edited,
                read_paths=[p for p in edited if any(p == r or p.startswith(r + "/") for r in READ_SET)])


# How many merges the entry has to count is a measurement, not a constant. The walk owes the paragraph one sentence per
# landing that moved the harness read set, and one more thing it has to name: the merge that carried main's colliding
# decision entry onto this branch, which is never the newest one. So the window runs from the walked head back to that
# merge and stops there - each merge in it is measured the same way, and a further landing of main lengthens the output
# without the template needing to know about it.
_deep = [merge_facts(m) for m in (c for c in sh("git", "rev-list", "--merges", "-n", "8", HEAD)[1].split() if c)]
assert _deep, "no merge commits under the walked head"
# Which commits on main moved the count of `### D-730 ` headings. Measured as a list, because the answer was not one:
# #2864 took the id for HS-029 and #2863 arrived after it still claiming the same one, so main's tip carried the id
# twice and neither entry belongs to this unit. `-S` answers both directions of a count change, and main has since
# resolved part of its own duplicate by *moving* a row, so filers and vacators are separated by what each commit did to
# the heading list rather than assumed to be one set. Each heading is read off main's blob so the paragraph can name
# the owner rather than guess it.
_touch = [c for c in sh("git", "log", "--format=%H", "-S", "### %s " % OLD_ID, BASE_SHA, "--", DECP)[1].split() if c]
assert _touch, "no commit on main touched the %s heading this unit moved off" % OLD_ID


def _headings(ref):
    return set(l for l in show("%s:%s" % (ref, DECP)).split("\n") if l.startswith("### %s " % OLD_ID))


def _owner_of(line):
    _, _, rest = line[len("### %s " % OLD_ID):].partition("\u2014")
    return (rest or line).split(":", 1)[0].strip()


def owners_added(ref):
    """Who filed a `### D-730 ` entry in that commit that its own parent did not already carry.

    Reading the blob is not enough: #2863 landed on top of #2864, so at a32c03d42 the register shows both PUB-001e's
    and HS-029's entry under one id, and a sentence that called that commit the author of two entries would be wrong.
    """
    head = sh("git", "rev-parse", "%s^" % ref)[1].strip()
    before = _headings(head) if head else set()
    return [_owner_of(l) for l in sorted(_headings(ref) - before)]


def owners_removed(ref):
    """Whose `### D-730 ` entry that commit took away - the direction #2868's renumber of HS-029's row moved in."""
    head = sh("git", "rev-parse", "%s^" % ref)[1].strip()
    if not head:
        return []
    return [_owner_of(l) for l in sorted(_headings(head) - _headings(ref))]


ID_OWNERS = {c: owners_added(c) for c in _touch}
_adders = [c for c in _touch if ID_OWNERS[c]]
_vacators = [c for c in _touch if not ID_OWNERS[c]]
assert _adders and all(len(ID_OWNERS[c]) == 1 for c in _adders), \
    ("a main commit neither filed one %s entry nor filed two" % OLD_ID, ID_OWNERS)
assert all(owners_removed(c) for c in _vacators), \
    ("a commit that added no %s heading removed none either, so -S is answering a question nobody asked" % OLD_ID,
     {c[:9]: owners_removed(c) for c in _vacators})
ID_ADDER = _adders[0]
print("measured: %d commit(s) on main filed %s entries, each exactly one: %s"
      % (len(_adders), OLD_ID, {c[:9]: v[0] for c, v in ID_OWNERS.items() if v}))
if _vacators:
    print("measured: %d commit(s) on main vacated a %s heading again: %s"
          % (len(_vacators), OLD_ID,
             "; ".join("`%s` moved %s off it" % (c[:9], "/".join(owners_removed(c))) for c in _vacators)))


def _entrance(adder):
    """The newest merge under the walked head that brought `adder` in: its own side lacks it, its result carries it."""
    for i, mf in enumerate(_deep):
        if sh("git", "merge-base", "--is-ancestor", adder, mf["ours"])[0] != 0 and \
                sh("git", "merge-base", "--is-ancestor", adder, mf["merge"])[0] == 0:
            return i
    return None


_intro = [_entrance(c) for c in _adders]
assert all(i is not None for i in _intro), ("a colliding entry is older than the window probed", _intro, len(_deep))
_anchor = max(i for i in _intro if i is not None)
MERGE_LIST = _deep[:_anchor + 1]
assert sh("git", "merge-base", "--is-ancestor", ID_ADDER, MERGE_LIST[0]["merge"])[0] == 0, \
    "the walked head does not carry the colliding entry the paragraph counts back to"
MERGES = [mf["merge"] for mf in MERGE_LIST]
MERGE, M_ANCESTOR = MERGE_LIST[0], MERGE_LIST[-1]
# The window's first row is the sentence this booking labels "the newest merge under the head this walk booted", so
# that label is an identity to prove against git rather than a position to trust.
assert MERGE["merge"] == newest_merge(HEAD) and len(set(MERGES)) == len(MERGES), \
    ("the window does not start at the walked head's newest merge, or lists one twice",
     MERGE["merge"][:9], (newest_merge(HEAD) or "")[:9], [m[:9] for m in MERGES])
M_PREV = MERGE_LIST[1] if len(MERGE_LIST) > 1 else MERGE_LIST[0]
NMERGE, WORDM = len(MERGE_LIST), word(len(MERGE_LIST))
print("measured: %d merge(s) sit under the walked head, counted back to `%s`, which is where main's `%s ` %s came in: %s"
      % (NMERGE, MERGES[-1][:9], OLD_ID, "entry" if len(_adders) == 1 else "entries", [m[:9] for m in MERGES]))
print("measured: main filed `### %s ` in %d commit(s): %s"
      % (OLD_ID, len(_adders), "; ".join("`%s` (%s)" % (c[:9], "/".join(ID_OWNERS[c])) for c in _adders)))
PRE_MERGE, MERGED_PARENT, MERGE_BASE = MERGE["ours"], MERGE["theirs"], MERGE["base"]
ncommits, main_edits = MERGE["ncommits"], MERGE["read_paths"]
ncommitsP, prev_edits = M_PREV["ncommits"], M_PREV["read_paths"]
ncommitsA, anc_edits = M_ANCESTOR["ncommits"], M_ANCESTOR["read_paths"]
M5 = merge_facts(sh("git", "rev-list", "--merges", "-n", "1", LAST_HEAD)[1].strip())
ncommits5, nread5 = M5["ncommits"], len(M5["read_paths"])
# Each superseded walk is paired, sentence by sentence, with the merge of main it actually booted. A walk that booted
# the merge this booking claims as its own used to mean the certificate is not fresh; now there is a second honest
# shape, because a walk can go stale on something this unit itself moved inside the read set rather than on a further
# landing. So the two cases are separated by measurement: if the last superseded walk sits under the same merge, the
# paths between its head and this one have to reach the inset, which is the only thing a new dispatch can prove. A
# walk older than the window simply has no sentence, which is the correct outcome.
_inwin = {mf["merge"] for mf in MERGE_LIST}
_walkmerge = {t[0]: newest_merge(t[1]) for t in WALKS}
_same = [r for r, m in _walkmerge.items() if m == MERGE["merge"]]
_between_walks = [p for p in sh("git", "diff", "--name-only", LAST_HEAD, HEAD)[1]
                  .replace("\r\n", "\n").split("\n") if p]
if _same:
    assert _same == [LAST_RUN], ("a walk older than the last superseded one already booted this merge", _same,
                                 _walkmerge)
    assert HEAD != LAST_HEAD and inset(_between_walks), (
        "the last superseded walk booted this same merge and nothing in the read set moved since, so this dispatch "
        "proves nothing new", LAST_HEAD, HEAD, _between_walks)
    print("measured: run %s booted the same merge `%s`; what owed a further walk is this unit's own %d read-set path"
          "(s) between `%s` and `%s`: %s"
          % (LAST_RUN, MERGE["merge"][:9], len(inset(_between_walks)), LAST_HEAD[:9], HEAD[:9],
             inset(_between_walks)))
else:
    assert MERGE["merge"] not in _walkmerge.values(), \
        ("a superseded walk already booted the merge this head is filed under", _walkmerge)
print("measured: the %s superseded walks booted %s; %d of them landed inside this window"
      % (word(len(WALKS)), {r: (m[:9] if m else None) for r, m in _walkmerge.items()},
         len([m for m in _walkmerge.values() if m in _inwin])))
print("measured: the last superseded walk (run %s) booted %s, whose merge %s in this window and took %d main commits "
      "over %d read-set paths"
      % (LAST_RUN, LAST_HEAD, "is" if M5["merge"] in _inwin else "is older than", ncommits5, nread5))
assert sh("git", "merge-base", "--is-ancestor", MERGED_PARENT, BASE_SHA)[0] == 0, "the walked merge has no main parent"

# Every id this entry has been filed under, in the order its own commits filed it, read out of the register blob at
# each commit under the walked head that touched the ledger. The entry's sentence about the unit's earlier moves and
# the acceptance row's move count are both built from this list: retyping the chain is how a ledger starts stating
# numbers nobody measured, and the chain is the one thing a reader can check commit by commit. Merge commits carry an
# id forward rather than moving it, so consecutive repeats collapse to one step.
CHAIN, _idfirst = [], {}
for _c in [x for x in sh("git", "log", "--reverse", "--format=%H", HEAD, "--", DECP)[1].split() if x]:
    _m = re.findall(r"^### (D-\d+) [—-] ADM-004p:", show("%s:%s" % (_c, DECP)), re.M)
    assert len(_m) <= 1, ("the register files this unit twice at one commit", _c[:9], _m)
    if _m and (not CHAIN or CHAIN[-1] != _m[0]):
        CHAIN.append(_m[0])
        _idfirst.setdefault(_m[0], _c)
assert CHAIN[-1] == NEW_ID, ("the walked head does not file this entry under the id being booked", CHAIN)
assert OLD_ID in CHAIN and CHAIN[-2] == OLD_ID, ("the id this unit moved off is not the previous one it held", CHAIN)
# The acceptance row counts the moves that came after the walk it is replacing, which is not every move the entry has
# had: the booked walk is itself the product of the first one. So each step is placed at the commit that first filed
# the new id, and main's ancestry decides whether that commit was already behind the booked head.
_steps = list(zip(CHAIN, CHAIN[1:]))
_after = [p for p in _steps if sh("git", "merge-base", "--is-ancestor", _idfirst[p[1]], BOOKED_HEAD)[0] != 0]
_prev_moves = ["%s to %s" % (a, b) for a, b in _steps[:-1]]
MOVES = elist(_prev_moves) if _prev_moves else "no earlier move"
MOWORD = "move" if len(_prev_moves) == 1 else "moves"
ID_MOVES = len(_after)
print("measured: this entry has held %s, first filed as D-%s, in %d step(s); %s of them came after the booked walk "
      "%s; the earlier %s the entry must keep naming are %s"
      % (elist(CHAIN), CHAIN[0][2:], len(_steps), ID_MOVES, BOOKED_HEAD, MOWORD, MOVES))

# Which script moved the id, found by the pair it declares rather than by this booking's memory of its own filename:
# the entry names the tool a reader can open, so naming one that does not exist would be worse than naming none.
def renumber_script(old, new):
    hits = [p.name for p in sorted(EVID.glob("renumber_*.py"))
            if re.search(r'^OLD_ID,\s*NEW_ID = "%s", "%s"' % (old, new),
                         p.read_bytes().decode("utf-8", "replace"), re.M)]
    assert len(hits) == 1, ("the evidence folder does not hold exactly one script for this move", old, new, hits)
    return hits[0]


RENUM_SCRIPT = renumber_script(OLD_ID, NEW_ID)
# Which merge of main carried which of main's own colliding entries onto this branch, grouped so two entries landing
# through one merge are named once.
_by = collections.OrderedDict()
for _c, _i in zip(_adders, _intro):
    _by.setdefault(MERGES[_i], []).append(_c)
ROAD = ("%s is also the road main's colliding `### %s ` entr%s reached this branch by: %s, filed by %s. "
        % ("That oldest merge" if NMERGE > 1 else "That merge", OLD_ID, "y" if len(_adders) == 1 else "ies",
           elist(["%s through `%s`" % (elist([x[:9] for x in cs]), m[:9]) for m, cs in _by.items()], quote="%s"),
           elist(sorted({n for cs in _by.values() for c in cs for n in ID_OWNERS[c]}))))
print("measured: %s" % ROAD)

HEADTXT = {OLD_ID: 0, NEW_ID: 0}
for _k in HEADTXT:
    HEADTXT[_k] = len([l for l in show("HEAD:" + DECP).split("\n") if l.startswith("### %s " % _k)])
BASETXT = {k: len([l for l in show(BASE_SHA + ":" + DECP).split("\n") if l.startswith("### %s " % k)])
           for k in HEADTXT}
assert HEADTXT[NEW_ID] == 1 and BASETXT[NEW_ID] == 0, (HEADTXT, BASETXT)
assert HEADTXT[OLD_ID] == BASETXT[OLD_ID] >= 1, ("this unit's renumber left a %s heading it did not account for"
                                                 % OLD_ID, HEADTXT, BASETXT)
print("measured: on this head the register carries %s once and %s %d time(s), which is %d on main's tip too - %s"
      % (NEW_ID, OLD_ID, HEADTXT[OLD_ID], BASETXT[OLD_ID],
         "the duplicate this unit renumbered away was main's own and main has since moved one of the two rows, so this "
         "booking leaves both blocks alone"
         if HEADTXT[OLD_ID] == BASETXT[OLD_ID] == 1 and _vacators else
         "the duplicate is main's own and this booking leaves both blocks alone"))
print("measured: main's %s heading%s %s filed by %s, %s reaching this branch through %s"
      % (OLD_ID, "" if len(_adders) == 1 else "s", "was" if len(_adders) == 1 else "were",
         ", ".join("`%s` (%s)" % (c[:9], "/".join(ID_OWNERS[c])) for c in _adders),
         "all of it" if len(_adders) == 1 else "all of them",
         "the merge this walk boots" if _anchor == 0 else
         "the oldest of the %s merges under it (`%s`)" % (WORDM, MERGES[-1][:9])))
renum = [l.split(":")[0] for l in sh("git", "grep", "-l", NEW_ID, "--", "src", "apps", "tests")[1].split("\n") if l]
print("measured: %d files under src/, apps/ and tests/ carry a live %s citation, %d of them under src/ or apps/"
      % (len(renum), NEW_ID, len([p for p in renum if not p.startswith("tests/")])))
print("merge commits inside the walked tree: %s | branch head %s | the walk %s it"
      % (" then ".join("`%s` (parents %s)" % (mf["merge"][:9], [p[:9] for p in mf["parents"]]) for mf in MERGE_LIST),
         BH[:9], "descends from" if rc_walk == 0 else "is UNRELATED to"))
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
_range_from = MERGES[1] if NMERGE >= 2 else MERGE["base"]
_range_commits = [c for c in sh("git", "rev-list", "--no-merges", "%s..%s" % (_range_from, HEAD))[1].split() if c]
_rng_lines, _rng_files = prod_lines(_range_commits)
print("measured: %d commit(s) move %s under the product paths: %s | the rev range from %s (%s) to the walked head "
      "holds %d commit(s) and %d product lines across %d files, which is NOT the renumber's own figure"
      % (len(ren_commits), NEW_ID, [c[:9] for c in ren_commits], _range_from[:9],
         "the older merge of main" if NMERGE >= 2 else "the merge base under the only merge in the window",
         len(_range_commits), _rng_lines, _rng_files))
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
# What separates the walked head from the branch head - its commits, main's landing, the path counts and both guards -
# is measured once, above the merge facts, because tipmove's sentence about the same span needs the same numbers.
print("measured: merge base %s | main landed %d commits into the walked merge | %d of its edited paths sit inside the "
      "walked read set" % (MERGE_BASE[:9], ncommits, len(main_edits)))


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
# What owed the dispatch is a property of the window, not of its newest member: main's newest landing under this head
# can be a docs-only one - `362795e8b` took `c709e45a1`, which moved the decision register and nothing else - while an
# older merge in the same window moved four read-set paths, or while this unit's own work moved one. Either of those is
# a reason to boot a fresh walk; the newest merge alone is not.
_moved = [mf["merge"][:9] for mf in MERGE_LIST if mf["read_paths"]]
_why = []
if _moved:
    _why.append("%s merge%s of main in this window moved the read set (%s)"
                % (word(len(_moved)), "" if len(_moved) == 1 else "s", ", ".join("`%s`" % m for m in _moved)))
if inset(_between_walks):
    _why.append("this unit's own %s moved inside it between `%s` and `%s`"
                % (elist(["`%s`" % p.split("/")[-1] for p in inset(_between_walks)]), LAST_HEAD[:9], HEAD[:9]))
assert _why, (
    "nothing in the read set moved under this head since the superseded walk, so the dispatch this entry books proves "
    "nothing that run 52040488286 did not already prove", _moved, _between_walks)
print("measured: what owed a further walk: %s" % "; and ".join(_why))
assert NMERGE >= 1, "the window this booking writes sentences about is empty"


def merge_sentence(i, mf):
    """One merge of main, stated the same way whatever position it holds: what came in, what it moved, who booted it."""
    n, ed = mf["ncommits"], mf["read_paths"]
    assert (mf["merge"] == MERGE["merge"]) == (mf is MERGE), \
        ("exactly one merge in the window may be the one this booking calls its own", mf["merge"], MERGE["merge"])
    s = ("`%s`%s took main's %d commit%s - %s - and %s"
         % (mf["merge"][:9], " (the newest merge under the head this walk booted)" if mf is MERGE else "", n,
            "" if n == 1 else "s", main_subjects(mf),
            ("%d read-set path%s with it (%s)" % (len(ed), "" if len(ed) == 1 else "s", by_directory(ed)))
            if ed else "no read-set path with it, being a landing under docs/ alone"))
    w = next((t for t in WALKS if newest_merge(t[1]) == mf["merge"]), None)
    if w is not None:
        s += "; the superseded walk that booted it is run %s on `%s`, %s" % (w[0], w[1], w[4])
    return s


HEADREL = ("which is also the branch head this booking is committed onto" if HEAD == BH else
           "while the branch head this booking is committed onto, `%s`, is past it by %s: %s, and none of it reaches "
           "the read set or the two tables this unit holds"
           % (BH[:9], word(len(_ahead)) + (" commit" if len(_ahead) == 1 else " commits"),
              ("this unit's own %s under `docs/`"
               % (word(len(_own_work)) + (" commit" if len(_own_work) == 1 else "s"))
               if own_only else
               "this unit's own %s under `docs/` plus %s"
               % (word(len(_own_work)) + (" commit" if len(_own_work) == 1 else "s"), landing_clause()))))
# Which of main's colliding entries came in through the merge the window stops on, named by the heading itself rather
# than by this script's memory of who was claiming what.
_anchor_adders = [c for c, i in zip(_adders, _intro) if i == _anchor]
_anchor_names = elist(sorted({n for c in _anchor_adders for n in ID_OWNERS[c]}))
if NMERGE == 1:
    merge_prose = ("One merge of main sits under the head this walk boots, and it is also the merge that carried main's "
                   "`### %s ` entry filed by %s onto this branch; it is measured rather than remembered: "
                   % (OLD_ID, _anchor_names))
else:
    merge_prose = ("%s merges of main sit under the head this walk boots, counted back to `%s` - the oldest of them, "
                   "which is where main's `### %s ` entry filed by %s reached this branch - and each of them is "
                   "measured rather than remembered: " % (WORDM.capitalize(), MERGES[-1][:9], OLD_ID, _anchor_names))
merge_prose += ". ".join(merge_sentence(i, mf) for i, mf in enumerate(reversed(MERGE_LIST)))
merge_prose += (". So the head the browser booted, `%s`, %s the newest of them, `%s`, %s."
                % (HEAD[:9], "is" if HEAD == MERGE["merge"] else "sits on top of", MERGE["merge"][:9], HEADREL))
print("measured: the merge paragraph this booking writes: %s" % re.sub(r"\s+", " ", merge_prose)[:400])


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
    per, legs = {}, {}
    for s in SUITES:
        cp = subprocess.run(["node", "--test", "%s.test.mjs" % s], cwd=str(REPO / "apps/web/e2e"),
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        o = (cp.stdout or "") + (cp.stderr or "")
        p = re.search(r"^.{0,4}pass (\d+)\s*$", o, re.M)
        f = re.search(r"^.{0,4}fail (\d+)\s*$", o, re.M)
        assert p and f, (s, cp.returncode, o[-400:])
        per[s] = (int(p.group(1)), int(f.group(1)))
        legs[s] = sorted({l[1:].strip().split(" (")[0] for l in o.replace("\r\n", "\n").split("\n")
                          if l.startswith("✖") and "failing tests" not in l})
    return per, legs


TD_TEST, TD_MODULE = "apps/web/e2e/witness-teardown.test.mjs", "apps/web/e2e/witness-teardown.mjs"
NODE_V = sh("node", "-v")[1].strip()
retried = ""
per, red_legs = suite_tallies()
if any(f for _, f in per.values()):
    first = [s for s in SUITES if per[s][1]]
    print("node suites red on pass 1: %s - rerunning the set once" % ", ".join(first))
    per, red_legs = suite_tallies()
    red = {s: l for s, l in red_legs.items() if l}
    # A rerun is the flake filter, not a verdict. What survives it is a standing measurement of this host, and the
    # booking has to carry it as one: a number rewritten to look green is the defect this contract exists to refuse.
    # One shape is allowed through, and only because every part of it is read here: a single leg of a single suite,
    # whose hard assertion sits inside a win32 guard, in two files this branch has not touched since they landed.
    print("measured: the rerun names %d leg(s) red across %s: %s"
          % (sum(len(v) for v in red.values()), " ".join("%s %d/%d" % (s, *per[s]) for s in SUITES), red))
    assert list(red) in ([], ["witness-teardown"]), ("a suite other than the teardown leg is red on this host", red)
    _win32_only = None
    if red:
        _names = red["witness-teardown"]
        assert len(_names) == 1, ("more than one teardown leg is red, so this is not one guarded assertion", _names)
        _t = (REPO / TD_TEST).read_bytes().decode("utf-8")
        _at = _t.index('test("%s"' % _names[0]) if ('test("%s"' % _names[0]) in _t else -1
        assert _at >= 0, ("the red leg is not in the file the runner just ran", _names)
        _body = _t[_at:_t.find("\ntest(", _at) + 1 or len(_t)]
        assert 'process.platform === "win32"' in _body, \
            ("the red leg carries no platform guard, so CI cannot disagree with this host about it", _names)
        _touch = {p: sh("git", "log", "-1", "--format=%h %ad", "--date=short", "--", p)[1].strip() for p in
                  (TD_TEST, TD_MODULE)}
        _dirty = [p for p in (TD_TEST, TD_MODULE) if sh("git", "status", "--porcelain", "--", p)[1].strip()]
        assert not _dirty, ("this branch has the teardown files dirty, so its red is its own", _dirty)
        assert len({v.split()[0] for v in _touch.values()}) == 1, ("the two teardown files moved apart", _touch)
        _last = list(_touch.values())[0].split()[0]
        print("measured: the red leg `%s` is win32-guarded; both files last moved in `%s`; node %s"
              % (_names[0], _last, NODE_V))
        _win32_only = (_names[0], _last)
    if not _win32_only:
        assert not any(f for _, f in per.values()), "still red on pass 2: %s" % [s for s in SUITES if per[s][1]]
    retried = (
        "; %s (%s) needed a rerun on this Windows box and the rerun came back clean"
        % ("one leg was red on the first pass" if len(first) == 1 else "%d legs were red on the first pass" % len(first),
           ", ".join(first))
        if not _win32_only else
        "; one leg of `witness-teardown` is red on this Windows host on node %s and stayed red through a rerun of the "
        "whole set: `%s`. Its hard assertion sits inside `process.platform === \"win32\"`, so the leg that runs on "
        "every platform - that the report agrees with the bytes on disk - passed, and the two files it exercises "
        "(`%s`, `%s`) last moved in `%s`, which this branch has not touched: the held-profile premise belongs to that "
        "unit's own re-derivation, and this booking reports the number instead of rounding it up"
        % (NODE_V, _win32_only[0], TD_TEST.split("/")[-1], TD_MODULE.split("/")[-1], _win32_only[1]))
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
    _oi = _p.read_bytes().decode("utf-8").count("%s:%s" % (LEGF, LEG_OLD))
    _ni = _p.read_bytes().decode("utf-8").count("%s:%s" % (LEGF, LEG_NEW))
    print("measured: %s carries the stale leg %s:%s %d time(s) and the re-pinned %s:%s %d time(s) -> %s"
          % (_p.name, LEGF, LEG_OLD, _oi, LEGF, LEG_NEW, _ni,
             "applying the re-pin" if _oi else "already re-pinned by the booking this run supersedes"))
    if _oi:
        sub(_p, [("%s:%s" % (LEGF, LEG_OLD), "%s:%s" % (LEGF, LEG_NEW), _oi)])
    else:
        assert _ni == 1, ("neither leg form is in %s" % _p.name, _ni)
    _txt = _p.read_bytes().decode("utf-8")
    assert ("%s:%s" % (LEGF, LEG_OLD)) not in _txt, "the stale leg survived the re-pin"
    assert ("%s:%s" % (LEGF, LEG_NEW)) in _txt, "the re-pinned leg is absent after the write"



# The witness paragraph is spliced by its own anchors rather than retyped, so a rewrap cannot misdirect the write.
rl = REG.read_bytes().decode("utf-8").split("\r\n")
i0 = next(n for n, l in enumerate(rl) if l.startswith("The served walk is `apps/web/e2e/"))
i1 = next(n for n, l in enumerate(rl) if l.endswith("asserted. It shows"))
assert i0 < i1, (i0, i1)
OLD_WALK = "\r\n".join(rl[i0:i1 + 1])
greens = [t[0] for t in WALKS] + [RUN]
suplist = "; ".join("run %s on `%s` %s" % (t[0], t[1], t[3]) for t in WALKS)
supshort = ", ".join("run %s on `%s` (%s)" % (t[0], t[1], t[4]) for t in WALKS)
# The dispatches this contract asked for and booked nowhere. Their ids are pointers, like the walk table's; their
# standing is read off Actions, because a ledger should not have to assert that a cancelled run was cancelled. Naming
# them is the honest half of the count: a paragraph that enumerates only the greens hides the runs that were left.
ABANDON = ["51942582323", "52035731757"]
_ab, cstat = [], []
for _r in ABANDON:
    _rc, _out = sh("gh", "api", "repos/%s/actions/runs/%s" % (OWNER_REPO, _r))
    _c = json.loads(_out or "{}")
    assert _rc == 0 and _c.get("status") == "completed", (_r, _rc, (_out or "")[-200:])
    _ab.append((_r, "%s/%s" % (_c.get("status"), _c.get("conclusion")), (_c.get("head_sha") or "")[:9],
                _c.get("head_branch")))
    cstat.append("run %s is %s" % (_r, _ab[-1][1]))
    print("measured: the unbooked dispatch %s is %s; Actions read its head as %s on ref %s, which is that ref's tip "
          "and not a tested commit" % (_r, _ab[-1][1], _ab[-1][2], _ab[-1][3]))
# The refused one is worth its cause rather than a guess at one, and the cause is in its own log.
_rcd, _logd = sh("gh", "run", "view", "52035731757", "--log")
_refuse_cause = next((re.sub(r"\s+", " ", l).strip() for l in _logd.split("\n") if "HARNESS_NOT_ON_TARGET" in l), None)
assert _rcd == 0 and _refuse_cause, "the refused dispatch no longer says why it refused: %s" % _logd[-200:]
print("measured: the refusal line in that log: %s" % _refuse_cause[-110:])
_REFUSED = [r for r, sc, _h, _b in _ab if not sc.endswith("cancelled")]
ABANDON_TXT = ("The %s dispatches this unit asked for and booked nowhere are named here rather than left out of the "
               "count: %s. All of them were dispatched against %s, so the `head_sha` Actions records for them is that "
               "ref's tip and not a commit the browser ever booted - the field this instrument once mistook for the "
               "walked sha, which is why the claim above rests on the artifact's own pair instead. %s"
               % (word(len(_ab)), ", ".join(cstat), elist(sorted({b for *_x, b in _ab})),
                  ("Run %s refused before booting a browser, and its own log says why: the harness name was passed "
                   "without its `.mjs` extension, so the plan step's `git cat-file -e` found no such file on the "
                   "target and the job exited non-zero." % elist(_REFUSED)) if _REFUSED else ""))
AB_SHORT = ", ".join("run %s, which Actions reports %s" % (r, sc) for r, sc, _h, _b in _ab)
walklead = ("It is the %s green walk of this contract rather than the first, and the %s it superseded went stale for "
            "different reasons: %s. %s"
            % (ORD[len(greens)], word(len(greens) - 1), suplist, ABANDON_TXT))
walkstate = (
    "The head the browser booted, `%s`, is also the head this booking is committed onto, so it carries every landing "
    "the branch has merged." % HEAD[:9]
) if not after else (
    "What follows the walk is this booking's own %s commit%s: `git diff --name-only %s %s` names %s path%s, every one "
    "under docs/ and none inside the read set the harness boots or imports."
    % (word(len(_ahead)), "" if len(_ahead) == 1 else "s", HEAD[:9], BH[:9], word(len(after)),
       "" if len(after) == 1 else "s")
) if own_only else (
    "A landing of main followed the walk, and it is measured rather than argued: `git diff --name-only %s %s` names %s "
    "paths between the head the browser booted and this one, none of them inside the read set the harness boots or "
    "imports or inside the two tables this unit holds."
    % (HEAD[:9], BH[:9], word(len(after)))
) + " " + tipmove + "."

NEW_WALK = " ".join([
    "The served walk is `apps/web/e2e/adm004p-global-activity-codes-v26.mjs`, and the ledger now rests on it: run "
    "%(run)s (capturedAt %(stamp)s, `gitHead == testedCodeSha == %(head)s`, 6 scenarios / 6 pass / 0 fail, 0 exceptions, "
    "0 consoleErrors, 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / unusedClaims 0, witness.json %(size)s "
    "bytes and %(shots)s screenshots).",
    "%(walklead)s",
    "%(mergeprose)s",
    "%(road)sA duplicated id cannot be resolved by a reader following a shipped section citation, so "
    "`%(renscript)s` moved this unit to %(newid)s in "
    "`%(rencommit)s` - blame-scoped, %(renlines)d changed lines across %(renfiles)d files under `src/`, `apps/` and "
    "`tests/`, every line that also exists on main left byte-for-byte, and the entry's own sentences about the earlier "
    "%(moves)s %(moword)s left true - and a renumber rewrites the comments of the very files the "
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
            walklead=walklead, suplist=suplist, orun=LAST_RUN, ohead=LAST_HEAD, mergeprose=merge_prose,
            newid=NEW_ID, renlines=ren_add + ren_del, renfiles=len(ren_files), walkstate=walkstate,
            gate=", ".join(green) or "none", nmain=ncommits, nedited=len(main_edits), edlist=edlist,
            oldid=OLD_ID, road=ROAD, renscript=RENUM_SCRIPT, moves=MOVES, moword=MOWORD,
            rencommit=ren_commits[0][:9],
            nmain5=ncommits5, nedited5=nread5, edlist5=edlist5, subj5=subj5, subjnow=subj_now,
            ndrift=len(drift), qas="" if len(qa) == 1 else "s", wss="" if len(ws) == 1 else "s",
            bh=BH[:9], n2=len(after), nafter=len(after_tip), aftps="" if len(after_tip) == 1 else "s",
            afters="`%s`" % (after_tip[0][10:].strip()[:96] if after_tip else "nothing"), nafterp=len(after_paths),
            postwalk=(("Nothing of this unit's own follows the walk: `%s` is both the head the browser booted and the "
                       "head this booking is committed onto" % HEAD[:9]
                      if not after else
                      "The %s commit%s after the walk are this booking's own and moved nothing there either: "
                      "`git diff --name-only %s %s` names %d paths, every one under docs/"
                      % (word(len(_ahead)), "" if len(_ahead) == 1 else "s", HEAD[:9], BH[:9], len(after))
                      if own_only else
                      "A landing of main followed the walk and moved nothing there either: `git diff --name-only %s %s` "
                      "names %d paths between the head the browser booted and this one, none of them inside the read "
                      "set the harness boots or imports or inside the two tables this unit holds"
                      % (HEAD[:9], BH[:9], len(after)))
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
# A superseded run is named once by the paragraph that enumerates the walks (`suplist`), and a second time by the
# sentence of the merge it booted, because the window measures which walk booted each merge. That second naming is a
# position in the prose, not a stale citation, so the probe's expected count is read out of the same table and the
# merges rather than typed as 1.
_named = [t for t in WALKS if t[1] and newest_merge(t[1]) in MERGES]
assert len({newest_merge(t[1]) for t in _named}) == len(_named), \
    ("two superseded walks booted the same merge, so merge_sentence would name only one of them",
     [t[0] for t in _named])
_exp = {t[0]: 1 + (1 if t in _named else 0) for t in WALKS}
_exp.update({r: 1 + (1 if r in _REFUSED else 0) for r in ABANDON})
_exp[RUN] = _exp[CAP] = 1
print("measured: %s of the %s superseded walks %s named twice, by the enumeration and by the merge %s booted: %s"
      % (word(len(_named)), word(len(WALKS)), "is" if len(_named) == 1 else "are",
         "it" if len(_named) == 1 else "they", ", ".join("run %s on `%s`" % (t[0], t[1]) for t in _named)))
print("measured: %s of the %s unbooked dispatches %s named twice, by the census and by the refusal clause: %s"
      % (word(len(_REFUSED)), word(len(ABANDON)), "is" if len(_REFUSED) == 1 else "are",
         ", ".join("run %s" % r for r in _REFUSED)))
assert reg_text.count(NEW_WALK) == 1, "the paragraph this booking wrote is not the paragraph the file carries"
_outside = reg_text.replace(NEW_WALK, "")
_stray = {p: _outside.count(p) for p in list(_exp) + [t[2] for t in WALKS if t[2]] if p and _outside.count(p)}
assert not _stray, ("a walk id or stamp survives outside the paragraph this booking wrote", _stray)
for _probe, _want in _exp.items():
    assert NEW_WALK.count(_probe) == _want, ("the paragraph does not name the walk it means to", _probe,
                                             NEW_WALK.count(_probe), _want)
for _probe, _want in [(t[2], 0) for t in WALKS if t[2]]:
    assert reg_text.count(_probe) == _want, ("a superseded stamp survived", _probe, reg_text.count(_probe))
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
print("measured: %d merges of main and %d decision-id moves sit between the booked walk %s and this head %s (the "
      "chain measured above: %s)"
      % (MERGE_SINCE, ID_MOVES, BOOKED_HEAD, HEAD[:9], CHAIN))
vals.update(dl3=dl_base, dl4=dl_walked, retrial=retried, dlnew=dl_says, supshort=supshort, abshort=AB_SHORT,
            nmoves="main merged %s times since that walk and this unit moved its own decision id %s more "
            "time%s after it" % (word(MERGE_SINCE), word(ID_MOVES), "" if ID_MOVES == 1 else "s"),
            nmrg=word(MERGE_SINCE))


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
     "No product file moved in the booking commits: measured against the branch head %(bh)s, `git diff --name-only %(bh)s` together with the untracked files this booking adds under its own evidence directory is @@NQA@@ docs/qa path@@QAS@@ and @@NWS@@ docs/workspace path@@WSS@@ - @@QAPATHS@@, and nothing under src/ or apps/web/. %(postwalk)s. The hold survived every one of the %(nmrg)s merges of main since that walk, measured on the walked tree: %(ndrift)d default_visible cells differ from %(mb)s, the only ids the base lacks are the two rows this unit adds, and icon-first-run.tsv is byte-identical to %(mb)s's blob", 1),
    (r"witness\.json 19,906 bytes and seven screenshots in the artifact",
     "witness.json %(size)s bytes and %(shots)s screenshots in the artifact", 1),
    (re.escape("including that the head moved after it was already green so the booked walk is run %s on %s while the "
               "superseded green is run %s on %s" % (BOOKED_RUN, BOOKED_HEAD, WALKS[0][0], WALKS[0][1])),
     "including that the head moved %(nsup)s times after a walk was already green, so the booked walk is the run cited "
     "above, on %(head)s (%(nmoves)s), while the superseded greens are %(supshort)s and the dispatches booked nowhere "
     "are %(abshort)s", 1),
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
assert _old_pin == _pin, ("the surface proof moved its pin between this run's two reads", _pin[:9], _old_pin[:9])
assert _old_pin[:9] in [t[1] for t in WALKS], ("the surface proof is pinned somewhere other than a recorded walk",
                                              _old_pin[:9], [t[1] for t in WALKS])
# What made the old pin stale is the read-set diff between the head it names and the head being booked now: across
# several superseded walks that set is wider than any single merge's, and naming only the last merge's paths would
# understate the distance the pin is closing.
_pin_stale = [p for p in sh("git", "diff", "--name-only", _pin, HEAD)[1].replace("\r\n", "\n").split("\n")
              if p and any(p == r or p.startswith(r + "/") for r in READ_SET)]
assert _pin_stale, "the pin is not stale in the read set, so this booking has nothing to re-pin"
# Which side of the branch moved each stale path: the pin's note has to say so, because a comment that credits all of
# the distance to main would be the same kind of claim this unit spent four renumbers learning not to make. A path is
# main's if a commit reachable from main touched it in that range, and this unit's if only commits main lacks did.
_own_stale = [p for p in _pin_stale
              if sh("git", "rev-list", "%s..%s" % (_old_pin, HEAD), "^%s" % BASE_SHA, "--", p)[1].strip()]
_main_stale = [p for p in _pin_stale if p not in _own_stale]
assert len(_own_stale) + len(_main_stale) == len(_pin_stale), "the blame split dropped a path"
print("measured: %d read-set paths separate the proof's pin `%s` (run %s) from the head being booked - %d of main's "
      "(%s), %d of this unit's (%s)"
      % (len(_pin_stale), _old_pin[:9], PIN_RUN, len(_main_stale),
         ", ".join(p.split("/")[-1] for p in _main_stale[:8]), len(_own_stale),
         ", ".join(p.split("/")[-1] for p in _own_stale[:8])))


def _namelist(paths):
    return (", ".join("`%s`" % p.split("/")[-1] for p in paths[:6])
            + ("" if len(paths) <= 6 else " and %d more" % (len(paths) - 6))) if paths else "none"


_new = ('WITNESSED_HEAD = "%s"   # run %s\'s own gitHead/testedCodeSha\n'
        '# Re-pinned from %s (run %s) by rebook_merged_witness.py: main landed commits that edited %s inside this read\n'
        '# set, and this unit\'s own work edited %s in it, so the older certificate went stale against the tree this\n'
        '# branch ships now and this dispatch booted the head that carries both. The note below is the previous re-pin,\n'
        '# kept as history.'
        % (HEAD, RUN, _old_pin, PIN_RUN, _namelist(_main_stale), _namelist(_own_stale)))
# Replace the whole physical pin line, inline comment included. Matching only the assignment would leave the old
# comment ("# run 51933002275's own gitHead/testedCodeSha") sitting on the last line of the new block, naming a run
# that no longer has anything to do with the sha above it.
_pinline = re.search(r'^WITNESSED_HEAD = "%s".*$' % _old_pin, _pw, re.M)
assert _pinline, "the pin line this booking is about to move is not where the head of the file says it is"
_pw = _pw[:_pinline.start()] + _new + _pw[_pinline.end():]
assert _pw.count('WITNESSED_HEAD = "%s"' % _old_pin) == 0
_pw = re.sub(r"the exact surface run \d+ booted", "the exact surface run %s booted" % RUN, _pw, count=1)
assert _pw.count("the exact surface run %s booted" % RUN) == 1, \
    "the proof's first line does not cite the walk this booking books"
# The proof's own preamble counted the superseded walks back when there were three of them, and it wraps the sentence
# across two docstring lines. Two things are wrong with the way this booking used to reach it: a stale count in a file
# whose whole job is refusing stale claims is worse than no count, and a literal remembered from an earlier draft -
# unwrapped, from before the reflow - is the same remembered-claim trap the rest of the instrument was built to
# refuse. So the clause is matched in whichever shape the file carries it, counted from the walk table this run
# enumerates, and re-emitted at the file's own wrap width.
_stale_re = re.compile(r"the reason(?: two of this\s+unit's three greens are superseded rather than booked"
                       r"| this pin trails \d+ recorded green walks and moves again for run \d+)")
_found_stale = _stale_re.findall(_pw)
assert len(_found_stale) == 1, ("the proof's preamble carries neither the hand count nor a booking's clause, or "
                                "carries it twice", _found_stale)
_pw_ids = [t[0] for t in WALKS]
assert PIN_RUN in _pw_ids, ("the run the file pins is not a walk this booking enumerates", PIN_RUN, _pw_ids)
assert _pw_ids == [t[0] for t in sorted(WALKS, key=lambda t: t[2] or "0")], \
    ("the walk table is not oldest first, so counting what trails the pin would be a guess", _pw_ids)
_pw_trail = len(_pw_ids) - _pw_ids.index(PIN_RUN) - 1     # green walks recorded after the pinned one
_pw_clause = ("the reason this pin trails %d recorded green walks and moves again for run %s" % (_pw_trail, RUN))
_pw_m = _stale_re.search(_pw)
_pw_col = len(_pw[:_pw_m.start()].split("\n")[-1])        # the docstring wraps near 120 columns
if _pw_col + len(_pw_clause) > 120:
    _pw_cut = _pw_clause.rfind(" ", 0, 121 - _pw_col)
    if _pw_cut > 0:
        _pw_clause = _pw_clause[:_pw_cut] + "\n" + _pw_clause[_pw_cut + 1:]
_pw = _pw[:_pw_m.start()] + _pw_clause + _pw[_pw_m.end():]
assert len(_stale_re.findall(_pw.replace("\n", " "))) == 1, "the rewrite left more than one such clause"
print("measured: the proof's preamble clause moves from %r to %r, %d green walks recorded after the pin %s"
      % (_found_stale[0][:58], _pw_clause[:58], _pw_trail, PIN_RUN))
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
# read off the labels it printed rather than from a shape remembered from the last booking. The merges the sentence
# counts are the window the ledger paragraph books, whatever length the measurement made it.
assert len({p for p, _n, _w in _found}) == 1, _found
_lab = sorted({m.strip() for m in re.findall(r"^   (.{14}) \S+:\d+ -> ", out_cd0 or "", re.M)})
assert _rows == len(_ends) * len(_lab) and 1 <= len(_lab) <= 3, (_rows, _ends, _lab)
_rpaths = sorted({p for mf in MERGE_LIST for p in mf["read_paths"]})
_rdirs = sorted({p.rsplit("/", 1)[0] + "/" for p in _rpaths})
# If git's HEAD is past the walked sha, the two blobs the audit compares differ by whatever moved. What has to hold is
# not that the span is docs-only - it no longer is, because the merges that followed the walk carried main's PWRC-20
# harness and KB-03's keyboard tests in - but that nothing the audit actually quotes moved: no path in the harness read
# set and neither of the two tables this unit holds. That is the same predicate the span block proves above, restated
# here against the file this step is about to rewrite, because a base pin is only honest on the surface it reads.
assert not inset(after), ("the audit's HEAD-side blobs are not the walked tree's bytes on the surface its legs quote",
                          [p for p in after if p in inset(after)])
_new_cmt = textwrap.fill(
    "The head this unit's two ledger cells were *written against*, which is the comparison that has meaning: it asks "
    "whether anything since has moved the lines they quote. Re-arming this pin is part of a booking: run %s booted "
    "`%s` and both cells now cite that walk, so it is the head later merges get measured from. `--base=<ref>` audits "
    "against an older head without touching this file, which is how the re-booking instrument proves the legs it "
    "carried across %s merges: run against `%s`, the head those cells cited before this write%s, the audit came back "
    "rc=1 with %d rows - the %d endpoints of the one harness leg, quoted by %d of the three cells the audit reads - "
    "and %d line whose only difference was this unit's own decision-id renumber."
    % (RUN, HEAD[:9], WORDM, BOOKED_HEAD[:9],
       "" if _old_base == BOOKED_HEAD else " while this file still stood based on `%s`, which that abandoned booking "
                                           "re-armed it to" % _old_base[:9],
       _rows, len(_ends), len(_lab), int(_rn.group(1))), 116, break_long_words=False, break_on_hyphens=False)
_new_cmt = "\n".join("# " + l for l in _new_cmt.split("\n"))
_cm = re.search(r"^# The head this unit's two ledger cells were.*?decision-id renumber\.$", _ac, re.S | re.M)
assert _cm, "the audit's base comment is not the paragraph this booking expects to rewrite"
_ac = _ac[:_cm.start()] + _new_cmt + _ac[_cm.end():]
# The docstring's account of what main did inside the walked tree names the merges, the commit counts and the
# directories - all of them the previous walk's. Rewritten from the same merge_facts the ledger paragraph cites, oldest
# first as that paragraph states them, with the trailing judgement kept byte-for-byte from the file rather than retyped.
_dm = re.search(r"The \w+ merges? of main inside the walked tree.*?it reads\s+like\s+evidence\.", _ac, re.S)
assert _dm, "the audit's docstring no longer carries the merges paragraph this booking re-arms"
_body = _dm.group(0)
_p0 = _ac.rindex("\n\n", 0, _dm.start()) + 2      # the docstring paragraph holding the sentence begins here
_tail = re.sub(r"\s+", " ", _body[_body.index("Every leg into"):])
_order = list(reversed(MERGE_LIST))               # oldest first, which is the order the sentence enumerates them in
_full = ("The %s merge%s of main inside the walked tree (%s) took %s of main's commits and edited %d paths inside the "
         "harness read set, under %s. "
         % (WORDM, "" if NMERGE == 1 else "s", elist([mf["merge"][:9] for mf in _order]),
            elist([str(mf["ncommits"]) for mf in _order], "%s"), len(_rpaths), elist(_rdirs))) + _tail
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
# What this booking proves it replaced is read off the file, not remembered from the last time the window happened to
# be a different length: the sentence it writes opens "The two merges of main inside the walked tree" whenever the
# measured window is two wide, which is also how the paragraph being replaced opened, so a literal naming the old
# wording is a claim about this instrument's own draft rather than about the tree.
assert _ac.count('BASE = "%s"' % HEAD) == 1 and _old_base not in _ac \
    and re.sub(r"\s+", " ", _old_sent) not in re.sub(r"\s+", " ", _ac), \
    "the audit still carries its old base, or the merges sentence this booking means to have replaced"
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
# Every sentinel is spelled in its full `@@NAME@@` form here, and the probes below repeat that list rather than a
# shorter one: a pattern missing its trailing `@` matches the first seven characters of an eight-character sentinel
# and leaves one behind, and the old probe - looking only for the full form - then reported "sentinels 0" on a row
# that read `two docs/qa paths@ and one@ docs/workspace path@`. That is what runs 23 and 24 booked; the row is prose,
# so the surviving character is now convicted directly instead of being inferred from a sentinel census.
sub(MD, [("@@NQA@@", word(len(qa3)), 1), ("@@QAS@@", "" if len(qa3) == 1 else "s", 1),
         ("@@NWS@@", word(len(ws3)), 1), ("@@WSS@@", "" if len(ws3) == 1 else "s", 1),
         ("@@QAPATHS@@", "; ".join("`" + p + "`" for p in qa3 + ws3), 1)])
assert booking_set()[0] == booking3, "counting the booking set changed it"

back = MD.read_bytes().decode("utf-8")
bl = back.split("\r\n")
row = next(l for l in bl if l.startswith("| 2026-12-26 | ADM-004p ("))
# The row is prose, so an `@` that is not doubled has no legitimate way to be in it: it means a sentinel was matched by
# a pattern one character shorter than the sentinel, which is exactly how runs 23 and 24 booked `two docs/qa paths@ and
# one@ docs/workspace path@` while the sentinel census below read zero. Judged on the row, not inferred from the list.
_lone = [m.start() for m in re.finditer(r"(?<![@])@(?![@])", row)]
assert not _lone, ("a lone @ survives in the booked row: %s" % [row[max(0, i - 45):i + 45] for i in _lone[:3]])
dl_now = sum(1 for l in bl if l.startswith("| 2026-"))
print("matrix row at file line:", bl.index(row) + 1, "| fields:", len(row.split("|")) - 2,
      "| cell lengths:", [len(c.strip()) for c in row.split("|")])
print("date-led rows now: %d | leftovers: booked stamp %d | new run %d | sentinels %d | 124/124 %d | cited run "
      "counts %s | %s in row %d" % (dl_now, back.count(BOOKED_STAMP), back.count(RUN),
                                    sum(back.count(s) for s in ("@@PYTEST@@", "@@RCCENSUS@@", "@@NQA@@", "@@NWS@@",
                                                                "@@QAS@@", "@@WSS@@", "@@QAPATHS@@")),
                                    back.count("124/124"),
                                    {**{t[0]: back.count(t[0]) for t in WALKS},
                                     **{r: back.count(r) for r in ABANDON}},
                                    OLD_ID, row.count(OLD_ID)))
assert len(row.split("|")) - 2 == 4 and row.split("|")[0] == "" and row.split("|")[-1] == ""
assert back.count(BOOKED_STAMP) == 0, "the row still cites the superseded artifact"
# The row is allowed to name the id it moved off - it has to, because the move is the reason the entry sits at D-731 -
# but only inside the phrase that states the move. A bare old id elsewhere would be the row claiming an entry this
# unit no longer owns, so what is proved is the company each mention keeps, not the number of mentions.
assert all(NEW_ID in row[max(0, m.start() - 16):m.end() + 16] for m in re.finditer(OLD_ID, row)), \
    ("the row names the superseded id somewhere other than the move that records it",
     [row[max(0, m.start() - 40):m.end() + 40] for m in re.finditer(OLD_ID, row)])
assert back.count(RUN) == 1 and all(back.count(t[0]) == 1 for t in WALKS) \
    and all(back.count(r) == 1 for r in ABANDON)
assert not any(s in back for s in ("@@PYTEST@@", "@@RCCENSUS@@", "@@NQA@@", "@@NWS@@", "@@QAS@@", "@@WSS@@",
                                   "@@QAPATHS@@")), "sentinel left"
assert dl_now == dl_walked, "the row count moved under the write"
assert "%(" not in row, "a format placeholder survived into the row"
assert LEG_NEW in REG.read_bytes().decode("utf-8") and LEG_NEW in MD.read_bytes().decode("utf-8")
sys.exit(0)
