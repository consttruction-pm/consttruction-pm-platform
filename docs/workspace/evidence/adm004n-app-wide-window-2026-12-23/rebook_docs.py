"""ADM-004n: re-stamp the three documentary cells and the two decision blocks onto the tree being booked.

The booking has been restamped once for every rebase main forced under the branch, so the list of requests that
landed mid-unit is deliberately not quoted here: `rebook_facts.py` reads the ancestry out of the repository and
`drift_control.py` reads the citation census out of the generated matrix, which is where those names belong. Each
rebase moved the commit hashes the row names, and a re-measure moved the transcripts, so
the instrument reads every figure out of `rebook_facts.json` - which in turn reads the walk artifact, the
tsx logs, the plant log and the two documentary files - and writes prose rather than editing prose:

- the register row's cells 5 and 9 and the matrix row's cells 3 and 4 are rebuilt from templates, so a number that
  moved cannot survive the pass;
- D-722's item 2 and its instrument lesson are replaced **by section markers** rather than by an exact old string,
  because the old string is exactly what a restamp changes - `replace_block` could only ever match the head it was
  written at, and the fifth pass proved it: the carrier commit it named (`fb264fcfc`) stopped existing when the
  branch was rebased;
- the stale census then reads the section and the rows back, so a token left behind by a template that drifted
  fails the run instead of landing in the PR.

Row-shape discipline: the matrix row keeps its four cells and the register row its eleven, and only the cells whose
content moved are rewritten. Exact-string and cell-index replacement, in each file's CRLF.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from string import Template

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004n")
MATRIX = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
DECISIONS = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
BUNDLE = "docs/workspace/evidence/adm004n-app-wide-window-2026-12-23"
LEDGER = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv"
STEM = "adm004n-application-wide-prefs-v26"
f = json.loads((OUT / "rebook_facts.json").read_text(encoding="utf-8"))
c, r = f["commits"], f["roles"]
by_subject = {v: k for k, v in c.items()}
# the booking names a lane, and the lane decides how the witness is described: the row may not say "local" about
# a run that happened in Actions, nor "no CI run number yet" once the CI run is the booking itself
CI_BOOK = bool(f.get("booked_is_ci"))
f["build_reason"] = ("the lane runs npm run build before the harness" if CI_BOOK else "the bundle was rebuilt before the walk")
f["witness_log"] = f.get("booked_log", "witness_final.log")
f["witness_art"] = f.get("booked_art", f.get("booked_artifact", "witness_final.json"))
f["status_tail"] = (
    f"on the Actions lane's served witness of run {f['booked_ci']} at {f['short']}, stamped onto that run's artifact "
    "by the row-sync gate" if CI_BOOK else f"on a local served witness at {f['short']} with the CI stamp to follow")
f["no_claim_ci"] = (
    "a second served walk on this machine at the booked head (the lane carries it; the local legs stay "
    "measured on the checkout)" if CI_BOOK else "no CI witness run number yet, which the register row carries "
    "once the lane's Actions leg is green")

ledger_bytes = subprocess.run(["git", "show", f"HEAD:{LEDGER}"], cwd=REPO, capture_output=True).stdout
ledger_main = subprocess.run(["git", "show", f"origin/main:{LEDGER}"], cwd=REPO, capture_output=True).stdout
assert ledger_bytes == ledger_main, "the ledger is not one blob on both heads"
f["ledger_blob"] = subprocess.run(["git", "rev-parse", f"HEAD:{LEDGER}"], cwd=REPO, capture_output=True,
                                  text=True).stdout.strip()[:9]
f["ledger_sha"] = hashlib.sha256(ledger_bytes).hexdigest()[:16]
f["ledger_bytes"] = len(ledger_bytes)
f["bodies_json"] = json.dumps(f["bodies"])
f["side_json"] = "`%s` against `%s`" % (f["side"]["projectPaint"], f["side"]["applicationPaint"])
f["menu_json"] = "`{trigger: false, command: false}`"
f["noise_json"] = "`{claimed: %d, unclaimed: %d, unusedClaims: %d}`" % (
    f["noise"]["claimed"], f["noise"]["unclaimed"], f["noise"]["unusedClaims"])
f["dialog_legs"] = f["dialog_legs"][0]
f["selector_legs"] = f["selector_legs"][0]
f["dialog_legs_first"] = f["dialog_legs"]
f["selector_legs_first"] = f["selector_legs"]
f["rev"] = f["rev_after"]
# which head each of the two local transcripts measured is a fact the rebase moved, so the row says it twice rather
# than once: the audit was re-taken here, the contract legs are still cited by the transcript they were taken on.
f["selector_provenance"] = (
    # neither head is printed here: `3cab9f6da` is the head rebase #14 rewrote out of the branch and the tip this row
    # rides moves again if main is taken once more, so both transcripts are cited by their filenames, which is what
    # survives a push. The stale census at the bottom of this file is the rule this clause had to respect.
    f"re-taken on the tip this booking rides, after rebase #16 landed line 3's #2779 and took four audit legs with it "
    f"- `selectors_head16.log` prints that head beside the exit code, and `rebook_facts.py` proves the audit file is "
    f"unchanged between it and the head being merged. The contract legs stay measured on a checkout the earlier rebase "
    f"rewrote out of the branch, so the row cites `legs_head.log` for them rather than a sha this branch no longer "
    f"carries"
    if f.get("selectors_run_head") else
    "both measured on a checkout the last rebase rewrote: `legs_head.log` prints that head beside the two exit "
    "codes, so the row cites the transcript rather than a sha this branch no longer carries"
)
WORDS = {0: "no", 1: "one", 2: "two", 3: "three", 4: "four"}
f["conflicts_word"] = WORDS.get(f["conflicts"], str(f["conflicts"]))
f["project_writes_word"] = WORDS.get(f["project_writes"], str(f["project_writes"]))

# the drift clause is measured by drift_control.py, not remembered by this file
drift_text = (OUT / "drift_control.log").read_text(encoding="utf-8", errors="replace")


def grab(pat: str, cast=str):
    m = re.search(pat, drift_text, re.M)
    assert m, pat
    return cast(m.group(1))


f["drift_rows"] = grab(r"^rows that differ: (\d+)", int)
f["drift_total"] = grab(r"header \+ (\d+) topic rows", int)
def grab_or(pat: str, default):
    m = re.search(pat, drift_text, re.M)
    return default if m is None else m.group(1)


f["drift_cols"] = grab_or(r"^columns that differ: \[[\d, ]+\] \[(.+?)\]", "")
f["drift_ev"] = grab(r"^rows differing in the evidence column: (\d+) of", int)
f["drift_moved"] = grab(r"^rows also moving row_status or next_action: (\d+)", int)
status_row = re.search(r'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$', drift_text, re.M)
names = [s.strip().strip("'") for s in f["drift_cols"].split(",")]
f["drift_col_span"] = (f"`{names[0]}` column" if len(names) == 1 else
                       ", ".join(f"`{n}`" for n in names[:-1]) + f" and `{names[-1]}` columns")
f["drift_moved_word"] = {0: "none of them", 1: "one", 2: "two", 3: "three"}.get(f["drift_moved"], str(f["drift_moved"]))
f["drift_status_detail"] = (
    f"the topic `{status_row.group(1).rsplit(' / ', 1)[-1]}` closing `{status_row.group(2)}` as "
    f"`{status_row.group(3)}`" if status_row else "no row changing status"
)
f["drift_groups"] = grab(r"^differing rows belong to: (\d+) chapter/section groups", int)
f["drift_top"] = grab_or(r"^largest group label: (.+?) \(\d+ of \d+\)$", "no group").strip()
f["drift_top_rows"] = grab(r"^largest group label: .+? \((\d+) of \d+\)$", int)
f["drift_prs"] = grab(r"^merge requests the changed spans quote: (\d+) ", int)
f["drift_pr_list"] = grab_or(r"^merge requests the changed spans quote: \d+ \((.+?)\)$", "none")
f["drift_rails"] = grab(r"toolbar-rails-v26.mjs: (\d+) of", int)
f["buckets"] = grab(r"^buckets on this tree: (.+)$").strip()
f["topics"] = grab(r"matches its inputs: (\d+) Help topics", int)
# the booked sentence says the drift belongs to other lines' bookings, which is only carried by the control's own
# negative result: rows naming this unit must be zero in every column, and the only cells a differing row may
# move are the three the generator owns - evidence span, rollup status, and the next action that follows it.
# The drift clause reads one of two ways depending on whether the census found rows, so the invariants that only
# mean something for a drift that exists are guarded by its own count rather than dropped.
assert f["drift_rows"] < f["drift_total"], f
if f["drift_rows"]:
    assert 0 < f["drift_top_rows"] <= f["drift_rows"], f
    assert names[0] == "audit_evidence" and set(names) <= {"audit_evidence", "row_status", "next_action"}, names
    assert f["drift_ev"] == f["drift_rows"] and f["drift_moved"] <= 1, f
    assert (f["drift_moved"] == 1) == bool(status_row), (f["drift_moved"], status_row)
    assert 0 <= f["drift_rails"] <= f["drift_rows"] and f["drift_prs"] >= 1, f
else:
    assert f["drift_ev"] == f["drift_top_rows"] == f["drift_prs"] == f["drift_groups"] == 0, f
    assert not status_row and "byte-identical to the committed one" in drift_text, f
f["drift_clause"] = (
    # `string.Template.substitute` expands one pass, so the clause interpolates its own figures here rather than
    # leaving placeholder tokens that would survive into the booked sentence.
    f"for drift this unit did not cause: {f['drift_rows']} of its {f['drift_total']} topic rows differ from what the "
    f"generator prints on this tree, and every differing cell is bookkeeping: the moves sit in the "
    f"{f['drift_col_span']} only, {f['drift_ev']} of {f['drift_rows']} rewrite their evidence span and "
    f"{f['drift_moved_word']} also closes a rollup status ({f['drift_status_detail']}), spread over "
    f"{f['drift_groups']} chapter/section groups whose largest is {f['drift_top']} at {f['drift_top_rows']} rows, and "
    f"quoting {f['drift_prs']} merge requests ({f['drift_pr_list']}) whose source anchors moved under bookings "
    f"written before this one landed. None of the differing rows names ADM-004n, which is the control's point: the "
    f"repair is main's drift this branch carries rather than a claim this unit makes"
    if f["drift_rows"] else
    "for drift, and on the tree this row is booked on there is none left to carry: "
    f"build-help-coverage-matrix.mjs regenerates the committed matrix byte for byte over {f['drift_total']} topic "
    f"rows, so {f['drift_rows']} rows differ, no evidence span moves, and the census is a measurement of a closed "
    "drift rather than "
    "an assumption - the repairs other lines owed the matrix landed on main under this branch, and this unit's row "
    "and topics sit outside the comparison because they were never the drift's author"
)
assert "0; rows whose new span mentions adm004n: 0" in drift_text, "the control does not clear this unit"

# ---------------------------------------------------------------- register (11 columns, cells 5 and 9)
EVIDENCE = Template(
    ("Actions witness of run $booked_ci on $short, on a tree whose apps/web/ bytes are this row's: transcript "
     "$witness_log beside artifact $witness_art and the frames in " + BUNDLE + " (the lane runs npm run build "
     "before the harness, so gitHead and testedCodeSha are the same commit); the local walk that found this "
     "unit's defects ships beside it as witness_final.log with witness_final.json"
     if CI_BOOK else
     "local served witness on $short (bundle rebuilt at that head with npm run build; transcript witness_final.log "
     "and the witness.json artifact in " + BUNDLE + ")")
)
NOTE = Template(
    "New harness, six scenarios, $passed pass / $failed fail on one preview and one browser at gitHead $short with "
    "testedCodeSha $tested - the same commit, because $build_reason: the reserved tab "
    "paints an unwritten row (scope $tier01 at revision $revision01 behind a $read_keys-key reply, $tabs tabs, "
    "$controls app-prefixed inputs for eight settings, zero writes), one dialog Save moves that row $revision01 -> $rev as "
    "$author and never the project row (its guard held at $project_held), an unwritten project inherits its "
    "numbers behind its own guard, a written project beats the organization's row with both tabs on screen at "
    "once ($side_json), a second administrator's write conflicts the open tab ($conflicts_word 409, "
    "ADMIN_PREFERENCES_REVISION_CONFLICT) and the retry saves at revision $final_rev, and the viewer persona "
    "gets no Administration menu, reads 200 and is refused 403 ADMIN_PERMISSION_DENIED with the row unmoved. "
    "Noise $noise_json, apiFailures empty after attribution, $exceptions exceptions, $console_errors console "
    "errors, $app_writes reserved PUTs and $project_writes_word project PUT with every one a scenario's own, "
    "$app_reads reserved reads, $project_reads project reads, $other_writes other writes, and paintGapReads "
    "$gap_reads on the booked walk, $phrase_gap. The walk found three "
    "product defects the $dialog_legs fake-host legs could not - "
    "a view_currency key the reserved route refuses by name, a tab the second of two repaints dropped, and the "
    "organization's tab borrowing the project's banner - and one instrument defect it also fixed: a post-save "
    "read that sampled the remount's loading gap and reported the tab as lost (run 25), now a settled read that "
    "counts the gap instead. Register rule honoured: the harness never entered a GAP/PARTIAL/UNBOOTABLE "
    "baseline, it is listed for row sync in docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs, "
    "and its artifact directory is the gitignored apps/web/e2e/artifacts/" + STEM + "."
)

# ---------------------------------------------------------------- matrix row (4 columns, cells 3 and 4)
STATUS = Template(
    "section 2 line ADM-004 stays WIRED_WRITE and its residual narrows to the surfaces this walk did not enter, "
    "while the application-wide row now has a control, a tier on screen, and a six-scenario served witness of "
    "both; no Help-topic ledger row moves under this unit - the ledger's `$ledger_section` section is rows "
    "$ledger_family, $ledger_matches of them are MATCH on this tree and the one exception (row $ledger_partials) is "
    "ADM-005's served double-click rather than a window control - the ledger is one "
    "blob on both heads (git $ledger_blob, sha256 $ledger_sha, $ledger_bytes bytes) and no commit of this unit "
    "writes it, which is the testable form of the claim rather than a bucket copied from an earlier booking: the "
    "census read out of that blob at this head is $ledger_buckets of $ledger_rows scored rows, and $phrase_ledger "
    "(transcripts $BUNDLE_REF/ledgercensus.log and the SC-30 census taken twice); "
    "$stem registered VERIFIED $passed+$failed-$scenarios $status_tail"
).substitute(dict(f, BUNDLE_REF=BUNDLE, stem=STEM, scenarios=f["passed"] + f["failed"]))

EVIDENCE_CELL = Template(
    "Help basis, each sentence read from the chunk whose own footer prints it: G57535-02 ch. 12 printed p. 3 of "
    "49 (chunk 457) for \"a series of application-wide parameters and values that apply to all projects\", for "
    "\"While all users can view these settings, a user must have special security privileges to edit them\", and "
    "for \"Application administrators use the Admin Preferences dialog box to establish default settings\"; "
    "printed p. 5 of 49 (chunk 459) for three of the settings the tab carries - the code separator, the starting "
    "day of week, and the default activity duration with its note that a change reaches only activities added "
    "afterwards, the first booking's sentence having said that page lists all eight; the other five are settings "
    "the dialog carried before this tab existed and no page of ch. 12 is claimed for them here - and the same "
    "three sentences reprinted as G57530-01 §4 printed p. 1 of 7 (chunk 36), which is the page D-720 cites. Client "
    "change, on enterprise/adm-004n-app-wide-prefs-ui over base $base, in $carrying commits - $src_carrying of "
    "them changing an executable byte under apps/web/, $comment_carrying changing a header comment there only, and $prose_carrying documentary ($prose_shas), this booking "
    "sitting on top as prose only - named by short hash at the branch head, which the squash rewrites: "
    "$dto teaches the client DTO the tier "
    "(parsePreferences accepts project / application / defaults, reads an absent key as project, throws on a "
    "fourth value); $dialog adds the tab, loadApplicationPreferences, saveApplicationPreferences "
    "(apps/web/src/workspace-administration.ts:1399), the distinct data-admin-application-preferences-form "
    "marker (:6499), the app- field prefix, the separate applicationDraft, and ADMIN_TAB_KEYS learning "
    "application-preferences (apps/web/src/main.ts:875); $fix is the served walk's answer - the organization's "
    "Save drops view_currency (:1418), applicationScopeNotice (:6448) lets the organization's tab speak as the "
    "organization, and render() mirrors the open tab onto the window node (:7471) before its loading branch "
    "(:7472); $carrier is the reconciliation with main: HS-009 landed a tab carrier in #2748 while this unit was "
    "in review, and because it re-answers the question on every repaint instead of spending a one-shot "
    "hand-off, this unit's duplicate read in renderAppPreservingDrafts was deleted in favour of it (:2558) and "
    "the leg that pinned it now censures the seam rather than a second implementation; $harness adds the served "
    "witness, $booking booked this row, $sync names the carrier the walk measured and lists the harness for row "
    "sync, $recite and $anchors re-point the citations the rebases moved, $cites puts the citations the harness's "
    "own header printed where a reviewer can open them, $header books that header on the walk the bundle "
    "ships instead of on a head sha, $header_rules keeps it on the figures the scenarios assert after a later pass "
    "moved the two tallies it had quoted, $header_ci sets the Actions lane's witness of the same harness on the same "
    "product blobs beside the booked walk as the measurement that they move, $marks_reporter corrects the "
    "instrument that header cited as printing them, and $gap plus $tally repair the instrument (below). "
    "Contract legs: $dialog_legs_first in apps/web/src/workspace-administration.test.ts (`legs_final.log`) - "
    "$legs_before at the base this unit started from, so the unit's own commit added $legs_added, the same count "
    "on the earlier heads this booking was restamped through (`legs_run28.log`, "
    "`legs_run30.log`; both in $BUNDLE_REF) - and $selector_legs_first selector audits in "
    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`), $selector_provenance. $selector_legs_base selector audits at the "
    "base too because this unit adds no audit of its own, and the typecheck and the nine mutation plants ran "
    "the same way before that rebase, cited by transcript too: `typecheck_final.log` is `tsc --noEmit` printing no diagnostics, byte-identical "
    "to the $typecheck_twins earlier typecheck transcripts in $BUNDLE_REF, and `plants_final.log` prints the three "
    "product blobs it reddened ($plant_blob_line), which are the three this tree carries - `plants_run26.log` "
    "being the same nine reddening from the head the first walk served. Each plant reddened named legs with "
    "$still_green STILL GREEN and $skip SKIP, restored byte-identically ($phrase_after_walk: main.ts $blob_main, "
    "workspace-administration.ts $blob_prod, test blob "
    "$blob_test). Served "
    "evidence, one preview and one browser at gitHead $short with testedCodeSha $tested, the "
    "tree built first because witness-boot.mjs does not build (transcript $witness_log, artifact $witness_art and "
    "frames indexed in the evidence bundle): 01 the reserved tab paints an unwritten row - $tabs tabs, $controls "
    "app-prefixed inputs for the eight settings it holds, answering the shipped defaults, Revision 0 behind a "
    "$read_keys-key reply, zero writes "
    "on either path; 02 one dialog Save travels /administration/application-preferences, the reply names "
    "$tier, the row moves $revision01 -> $rev authored by $author, the project's own guard stays $project_held, "
    "and every one of the $paints tab-carrying paints the observer recorded held application-preferences, "
    "collapsing to $bodies_json - $phrase_hostmark, and the tally is what distinguishes that from a save that "
    "never remounted the window; 03 an unwritten project shows the organization's numbers behind its own Revision 0 guard with a "
    "banner naming the tier; 04 a project that saves its own tab wins, both tabs on screen at once ($side_json) "
    "and the organization's row untouched at revision $app_rev04; 05 a second administrator's write conflicts "
    "the open tab with ADMIN_PREFERENCES_REVISION_CONFLICT ($conflicts_word 409 on the wire), the tab reloads the number "
    "that landed and drops the one typed into it, and the retry saves at revision $final_rev; 06 the viewer "
    "persona is offered no Administration menu and no command $menu_json, reads the row the editor wrote "
    "($viewer_read), and the write comes back $viewer_write with the row still "
    "$viewer_row - $app_writes reserved PUTs and $project_writes_word project PUT, every one a scenario's own, "
    "$other_writes other writes, $app_reads reserved reads, $project_reads project reads, $exceptions exceptions, "
    "$console_errors console "
    "errors, noise $noise_json, and paintGapReads $gap_reads on this walk - $phrase_gap. Two instrument defects "
    "the reruns found in the "
    "walk rather than in the product, both repaired on the branch: a read taken straight after a save could "
    "land in the remount's loading gap and report the tab as lost (run 25 reddened scenario 02 this way, five "
    "samples after the settle loop had confirmed the form), so post-interaction reads now wait for either form "
    "before taking the same paintedState and the waits are reported as paintGapReads rather than swallowed; and "
    "the paint marks collapse consecutive identical values, so a save that remounted twice looked identical to "
    "one that never remounted, which is why the observer now tallies every tab-carrying node it saw added and "
    "asserts the tally against the sequence it collapses. Gates taken with this booking: "
    "build-help-coverage-matrix.mjs --check on the booked tree, after the generated coverage matrix was regenerated "
    "$drift_clause (drift_control.py and its log in $BUNDLE_REF; $topics Help topics: $buckets). "
    "Plus tests/test_matrix_row_shape.py, tests/test_help_quote_pairing.py, "
    "tests/test_e2e_harness_register_census.py and tests/test_witness_ci_boot_contract.py, and the SC-30 "
    "citation census taken twice on this tree - the unit's four documentary files reverted to origin/main, then "
    "booked at HEAD - byte-identical, with the ledger census read out of both commits (transcripts in "
    "$BUNDLE_REF). What this row does not claim: $no_claim_ci, and no VERIFIED status for line ADM-004, because Industry, Data "
    "Limits, Categories, Dictionaries, Currencies, User Defined Fields, the Options tab's online-help and "
    "exception-site controls and the audit pages still have no browser witness. Section 2.1 holds "
    "$matrix_rows_first date-led rows on this tree with this one topmost under the delimiter, and the scenario "
    "register holds $register_rows_first rows with this harness last."
).substitute(dict(
    f,
    BUNDLE_REF=BUNDLE,
    base=f["base"], short=f["short"], tested=f["tested"],
    dto=by_subject[r["dto"]], dialog=by_subject[r["dialog"]], fix=by_subject[r["fix"]],
    harness=by_subject[r["harness"]], booking=by_subject[r["booking"]], carrier=by_subject[r["carrier"]],
    header=by_subject[r["header"]], header_rules=by_subject[r["header_rules"]],
    header_ci=by_subject[r["header_ci"]],
    marks_reporter=by_subject[r["marks_reporter"]],
    comment_carrying=f["comment_commits"], phrase_after_walk=f["phrase_after_walk"],
    sync=by_subject[r["sync"]], recite=by_subject[r["recite"]], anchors=by_subject[r["anchors"]],
    cites=by_subject[r["cites"]],
    gap=by_subject[r["gap"]], tally=by_subject[r["tally"]],
    blob_main=f["blobs"]["main.ts"], blob_prod=f["blobs"]["workspace-administration.ts"],
    blob_test=f["blobs"]["workspace-administration.test.ts"], carrying=len(f["commits"]),
    src_carrying=f["src_commits"], prose_carrying=f["prose_commits"], prose_shas=f["prose_shas"],
    still_green=f["plants"]["still_green"], skip=f["plants"]["skip"],
    matrix_rows_first=f["matrix_rows"], register_rows_first=f["register_rows"],
))

# ---------------------------------------------------------------- D-722 item 2 and the instrument lesson
ITEM2 = Template(
    """2. *A rebuild that spends the tab twice.* A preferences write queues two independent background
   reads — `loadActiveActivityDurationDefault` (apps/web/src/main.ts:8621) and
   `loadActiveOnlineHelpPreference` (:8695) — because `onPreferencesSaved` nulls the caches they
   would otherwise answer from, and each repaints the workspace through
   `renderAppPreservingDrafts` (:2535), which rebuilds the window node (`workspace-view.ts:5763`)
   and main.ts consumes `pendingAdminTab` (:8268). The hand-off happened once, so the first repaint
   reopened the dialog on the administrator's tab and the second dropped them to Preferences with
   their own confirmation line gone with it. `$fix` records the bodies painted after one Save as
   `["application-preferences", "preferences"]`, which is the walk transcript behind that commit rather than a
   transcript this bundle carries. No fake-host leg renders the dialog twice, so no
   leg could see it. The answer this branch carries is main's rather than a second one of this
   unit's own: HS-009 found the same shape on the Industry tab and landed a carrier in #2748 while
   this unit was in review, and because `preserveAdminTabAcrossRender` (:2558) re-answers the
   question on every repaint instead of spending a one-shot hand-off, this unit's duplicate read
   was deleted in favour of it (`$carrier`). What is still ADM-004n's at that seam is what makes
   the carrier able to answer for this tab at all — `ADMIN_TAB_KEYS` (:875) learning
   `application-preferences`, without which the carrier refuses it — and the window node's mirror
   (`workspace-administration.ts:7471`), which stays because a served sampler can read a DOM fact
   and cannot read a module's memory. The census leg (`the repaint that rebuilds the window
   recaptures the tab it is about to lose`) therefore pins the seam instead of an implementation:
   every repaint must ask the carrier before it renders, the carrier must stay gated on the key
   set, and the mirror must stay ahead of the loading branch. `plants_final.log` measures that on
   the head this booking books: P1 deletes the key and reddens the tab census
   (`every tab the dialog paints is one the shell can carry across a rebuild`), P8 deletes the ask
   and P9 the mirror, and each of the two on its own reddens the seam census — and P8's reddening is
   the check that the seam is measured rather than assumed, because deleting the ask leaves this
   unit's own code untouched."""
)

LESSON = Template(
    """The instrument lesson is booked with the defects, and it has three parts. A sampler that polls the
painted tab cannot see a mount that begins and ends between two samples, which is what `witness_run17.log` —
kept in this bundle — recorded as `the save remounted the window without the observer seeing a single mount`;
the harness now observes added nodes with a
MutationObserver and marks `host:` and `body:` paints separately, which is also what showed the tab
is only knowable on the window node during the loading gap. That observer then lied by omission: its
mark list collapses consecutive identical values, so a save that remounted the window twice was
indistinguishable from one that never remounted it. The tally `paintedPaints` is what separates them
— $phrase_marks — and the leg asserts the tally against the length of the sequence it collapses. The
third lesson is the sampler's own timing: run 25 reddened scenario 02 at the read taken straight after
a save (`app=false project=false`, five samples after the settle loop had confirmed the form), because
the second of the two background reads above can resolve after that quiet, when the window is in its
loading branch (`workspace-administration.ts:7472`) and no `[data-admin-body]` exists.
Post-interaction reads now wait for *either* form before taking the same `paintedState`, and a read
that had to wait is counted in the report as `paintGapReads` rather than slept over: the transcripts
say which runs needed it — $gap_runs each printed a gap read, the booked walk printed $gap_reads — so
the tolerance is measured rather than assumed. Ordering is a"""
)

PROBE_FIXED = """   handed, so every payload leg passed. Measured with `view_currency_probe.py`, kept in the evidence
   bundle this row names: 400 `ADMIN_APPLICATION_VIEW_CURRENCY_UNSUPPORTED` with the key, 200 without it, and the
   project route accepting the identical body."""

# The booked generation is named for what it is, not for the pass that happened to write it: `witness_run30.log`
# became `legs_run32.log` became `*_final.log` across four restamps, which is churn the reader gains nothing from.
# The passes the text makes a historical claim about stay named as themselves (`plants_run26.log` at the head the
# first walk served, `legs_run28.log`/`legs_run30.log` as the heads this booking was restamped off).
SWEEP = [
    ("witness_run28.log", "witness_final.log"), ("witness_run30.log", "witness_final.log"),
    ("legs_run32.log", "legs_final.log"), ("selectors_run32.log", "selectors_final.log"),
    ("typecheck_run32.log", "typecheck_final.log"), ("plants_run32.log", "plants_final.log"),
    ("9fd11a16c", f["short"]), ("463e93c5f", f["short"]), ("fb264fcfc", by_subject[r["carrier"]]),
]


def replace_cell(path: Path, locate: str, indexes: dict[int, str]) -> None:
    text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    lines = text.split("\n")
    hit = [n for n, l in enumerate(lines) if l.startswith(locate)]
    assert len(hit) == 1, (path.name, len(hit))
    cells = lines[hit[0]].split("|")
    for i, new in indexes.items():
        assert i < len(cells), (i, len(cells))
        cells[i] = " " + new + " "
    lines[hit[0]] = "|".join(cells)
    path.write_bytes("\n".join(lines).replace("\n", "\r\n").encode("utf-8"))
    print(f"{path.name}: row {hit[0] + 1} cells {sorted(indexes)} restamped, {len(cells)} columns kept")


def replace_span(path: Path, start: str, stop: str, new: str, label: str) -> None:
    """Swap the text between two markers that the restamp cannot change, whatever the current prose says.

    The old text is the thing a rebase moves, so an exact-string replace can only ever work at the head it was
    written at. The markers here are the sentence openings the booking keeps: the item number and its first clause,
    and the next item's heading.
    """
    text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    a, b = text.find(start), text.find(stop, text.find(start) + 1)
    assert a >= 0 and b > a, (label, a, b)
    old = text[a:b]
    text = text[:a] + new.rstrip("\n") + "\n" + text[b:]
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{path.name}: {label} rewritten ({len(old)} -> {len(new)} chars)")


def stamp(path: Path, pairs: list[tuple[str, str]], label: str) -> None:
    text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    moved = []
    for old, new in pairs:
        # a nine-hex token is only this unit's citation when it stands alone, so neither side may sit inside a
        # longer hex run; the line-number tokens get the same guard against `:873` matching a `:8734`
        edge = r"(?<![0-9a-f])" + re.escape(old) + r"(?![0-9a-f])" if re.fullmatch(r"[0-9a-f]{9}", old) \
            else re.escape(old) + r"(?!\d)"
        hits = len(re.findall(edge, text))
        if not hits:
            continue
        text = re.sub(edge, new, text)
        moved.append(f"{old}->{new} x{hits}")
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    raw = path.read_bytes().decode("utf-8", "replace")
    assert raw.count("\n") == raw.count("\r\n"), path.name
    print(f"{path.name}: {label}: {'; '.join(moved) if moved else 'nothing to move'}")


STALE = (
    "e844fd95a", "9ff02d27a", "94197e823", "befdffd7b", "d7a3ea9da", "205 fake-host",
    "plants_run20", "dc8b048e87591f81", ":8521", ":8646", ":2494", ":8147", ":7430", ":7513", "main.ts:867",
    "42 selector", "eight General controls", "9fd11a16c", "463e93c5f", "fb264fcfc", "4c7481937",
    "witness_run28.log", "witness_run30.log", "legs_run32.log", "selectors_run32.log", "typecheck_run32.log",
    "plants_run32.log", "typecheck_run30.log", "selectors_run30.log", ":6443", ":6493", ":7465", ":7466",
    ":7515", ":8604", ":8678", ":8251", ":8231", ":8245", "booked run 30", ":5654",
    "run 18", "Run 18 recorded", "run 26 recorded", "run 19 measured", "seventy-seven", "sixteen reserved",
    "unchanged product code moved", "count_marks.py prints",
    # heads this branch carried before rebase #14 rewrote them out: resolvable in the local object store, not
    # from the PR, so the booked rows may name them only through a transcript that ships in the bundle
    "3cab9f6da", "ae7d81b07", "268094f02", "116c56c39",
)


def excerpt(path: Path, start: str, stop: str | None = None) -> str:
    """The part of a booked file this unit owns: from the line starting `start` to the line starting `stop`.

    Whole-file assertions on shared documents prove nothing about this unit's prose and false-trip on another
    line's row - `:2494` and `pendingAdminTab` are legal text in older units' entries - so the stale census is
    taken over the row or section being written, and over the strings themselves.
    """
    lines = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n").split("\n")
    first = next(n for n, l in enumerate(lines) if l.startswith(start))
    last = len(lines)
    if stop:
        last = next(n for n, l in enumerate(lines) if n > first and l.startswith(stop))
    return "\n".join(lines[first:last])


def main() -> int:
    for path in (DECISIONS, MATRIX, REGISTER):
        stamp(path, SWEEP, "generation and head names")

    reg = REGISTER.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    lines = [l for l in reg.split("\n") if l.strip()]
    row = next(l for l in lines if l.startswith(STEM + "\t"))
    cells = row.split("\t")
    assert len(cells) == 11, len(cells)
    cells[5] = EVIDENCE.substitute(f)
    cells[9] = NOTE.substitute(f)
    for i in (5, 9):
        assert "\t" not in cells[i] and "\n" not in cells[i] and "|" not in cells[i], i
    REGISTER.write_bytes(reg.replace(row, "\t".join(cells)).replace("\n", "\r\n").encode("utf-8"))
    print(f"{REGISTER.name}: cells 5 and 9 restamped ({len(cells[5])} + {len(cells[9])} chars)")

    for label, cell in (("status", STATUS), ("evidence", EVIDENCE_CELL)):
        assert "|" not in cell and "\n" not in cell, label
    replace_cell(MATRIX, "| 2026-12-23 | ADM-004n (", {3: STATUS, 4: EVIDENCE_CELL})

    stamp(DECISIONS, [("### D-722 — ADM-004n: 207 fake-host legs",
                       f"### D-722 — ADM-004n: {f['dialog_legs']} fake-host legs"),
                      # the earliest red walk is booked by name so the bundle has to carry it: run 20's transcript
                      # is the only record of the conflict scenario passing for the wrong reason before it was fixed
                      ("for the wrong reason. Scenario 05 opens the tab",
                       "for the wrong reason (`witness_run20.log`, kept in this unit's evidence bundle). "
                       "Scenario 05 opens the tab")], "D-722 heading leg count and the run-20 transcript")
    assert "witness_run20.log" in DECISIONS.read_text(encoding="utf-8", errors="replace"), \
        "the run-20 citation did not land, so the bundle would ship a transcript nothing cites"
    replace_span(DECISIONS, "2. *A rebuild that spends the tab twice.*", "3. *A banner speaking as the wrong",
                 ITEM2.substitute(f, carrier=by_subject[r["carrier"]], fix=by_subject[r["fix"]]), "D-722 item 2 (the tab carrier)")
    replace_span(DECISIONS, "The instrument lesson is booked with the defects",
                 "measurement too: arriving on the organization's tab",
                 LESSON.substitute(f), "D-722 instrument lesson")
    if PROBE_FIXED.split("\n")[0].strip() not in DECISIONS.read_text(encoding="utf-8", errors="replace"):
        raise AssertionError("the probe citation moved out from under this instrument")

    written = [cells[5], cells[9], STATUS, EVIDENCE_CELL, ITEM2.substitute(f, carrier=by_subject[r["carrier"]], fix=by_subject[r["fix"]]),
               LESSON.substitute(f)]
    for s in written:
        for stale in STALE:
            assert stale not in s, stale
    scoped = [
        (REGISTER, STEM + "\t", None),
        (MATRIX, "| 2026-12-23 | ADM-004n (", "| 2026-"),
        (DECISIONS, "### D-721", None),  # D-722 is the register's last entry, so the excerpt runs to EOF
    ]
    for path, start, stop in scoped:
        text = excerpt(path, start, stop)
        for stale in STALE:
            assert stale not in text, (path.name, stale)
        print(f"{path.name}: scoped excerpt ({len(text)} chars) carries none of {len(STALE)} stale strings")

    for path in (MATRIX, REGISTER, DECISIONS):
        raw = path.read_bytes().decode("utf-8", "replace")
        lone = raw.count("\n") - raw.count("\r\n")
        print(f"{path.name}: lone-LF lines after the write: {lone}")
        assert lone == 0, path.name
    print("REBOOK ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
