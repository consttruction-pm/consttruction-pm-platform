"""Every witness harness the CI can run must have a row in the e2e register.

Measured on `803dbd60a` while closing PUB-001w: `apps/web/e2e/` carried 127 files matching the pattern the
witness workflow itself discovers harnesses with (`.github/workflows/line5-browser-witness.yml:159` filters
`apps/web/e2e/*-v26.mjs`), while `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` carried 84 rows. 45 of
those files have no row at all, and two rows name a file the pattern does not match. Neither direction is
cosmetic: the register is what the next reader trusts as "what has been witnessed", and PUB-001 sat at
`WIRED_WRITE` with a live harness nobody had run for three weeks precisely because no instrument compared
the two lists. The matrix even cites a row that does not exist - ADM-004k's cell says
`code-separator-ceilings-v26.mjs, line 4's register row 84`, while line 84 of that file is
`ws011-tab-groups-v26`. This unit closes one of the unregistered files by witnessing it (run 51048871541), so
the pinned set below is 44 names, not 45.

The gate then paid for itself the same afternoon, in both directions, which is the reason the pinned set is
a set and not a count. Merging `origin/main` for the ADM-004l work brought in a 128th harness,
`admin-preferences-three-tabs-v26.mjs`, landed by #2711 with a matrix row and no register row, and this test
named it rather than letting the total move quietly; it is registered the same way as the first one - a CI
witness (run 51054979471, 6 scenarios, 6 pass / 0 fail on `9cf7f5c04`) scored into the row by
`scenario-register-row-sync.mjs`. Merging PUB-001w into the same branch fired the other direction: the
harness `project-website-v26` had gained its row in that unit, so the pin had to shrink in this PR too. The
landed state is 129 harness files, 88 register rows, 43 unregistered, 2 phantom.

HS-002 moved 23 of those 43 names out of the pin without spending a dispatch. Enumerating every artifact
GitHub still retains for the workflow (1,507 artifacts back to 2026-09-30) showed 26 of the 43 had already
been witnessed in CI; the register was simply missing their rows. 23 had a green newest artifact and were
scored from it on their own tested head, so the row is the witness's own numbers rather than a typed claim.
The landed state after that harvest is 130 harness files, 112 register rows, 20 unregistered, 2 phantom - 129 and
111 on the commit this unit was cut from, plus line 5's project-delete-refusal-v26 (#2715), which landed on main
with its own register row while this unit was open and so never entered the pin. Of the
twenty that stayed pinned then, one had a red newest witness that an older green run would have buried -
`page-setup-v26`, whose refusal CB-67 proved and CB-67b spent, so it left this pin in #2813 -; `edit-replace-v26` was the second until
CB-66 repaired that harness and it left this pin with its CI row; one (`help-online-preference-
v26`) keeps its artifact under a name the witness job cannot find and is pinned as unwitnessable below; the
remaining seventeen have no retained artifact at all and need a dispatch, which is what this pin now means.

So this is a ratchet, not a to-do list. The unregistered set is pinned by name: a new `*-v26.mjs` harness
without a register row makes the gate red, and a harness that gains a row makes it red until this file
shrinks, which is what keeps the baseline honest instead of letting it drift into a permission slip. The
phantom set is pinned for the same reason in the other direction.

The universe rule is read from the workflow rather than restated from memory, and the test fails if that
file stops naming the glob - if the CI's discovery changes, the set this gate is over changes with it, and
a green run here would otherwise certify a list nobody matches any more.

What is deliberately NOT asserted here: the `scenarios` column as a triple of the `passed`/`failed`
counters. Measured on the same tree, 27 of 84 rows disagree with that rule for recorded reasons - an old
row that counts a `cost-capture-aborted` sentinel, or a pre-convention row whose `passed` column counts
spec files rather than scenarios. Inventing the rule now would rewrite 27 claims that are evidence of
something else, so the row-writing instrument (`scenario-register-row-sync.mjs`) owns that shape going
forward and this gate leaves history alone. Nor does this gate score anything: it compares two lists and
never states that a harness passed.

HS-027 (row 101b) closes that refusal, and the numbers say why it is safe now. Measured on `152042083ac`, the
head WB-04 landed on: 140 rows, none whose triple totals a different sum than its counters, none unparsable, and
exactly seventeen whose `passed`/`failed` cells disagree with their own `scenarios` triple. All seventeen carried
evidence `spec re-run (isolated runtime)` - the 2026-12-02/03 local transcripts whose own notes state the
worktree they ran in held 147 to 381 files dirty - so nothing on trunk could re-open them, which is the same
defect row 99 and row 100 retired one row at a time, not the pre-convention shape this paragraph was written for.
That shape had already gone: HS-002's artifact harvest and HS-020 re-scored the `cost-capture-aborted` and
spec-file-counting rows, leaving the seventeen as the residue. Row 101b re-scores all seventeen from WB-04's
witness dispatches on `152042083ac`: run 51858102549 dispatched the seventeen and returned sixteen artifacts,
fourteen clean and two recording the assertion failures this unit books PARTIAL; run 51862043303 produced the
seventeenth, because the first run cancelled `activity-wbs-collapse-v26` before its harness step ran, so that leg
was re-dispatched rather than booked from a job that never executed; run 51866060963 then re-witnessed the
fourteen clean legs and reproduced twelve of them tally-for-tally while losing two (`layout-selector-v26` at
13/1, and `progress-history-v26` aborted with three of its eight scenarios recorded), which run 51867366648
brought back 15/0 and 8/0. A batch carries one conclusion for every leg in it, so 51858102549 concludes failure
on the two reds this unit books, and the twelve VERIFIED rows that stay on it carry the disclosure HS-016 asks
for - run named, harvest stated, and a byte-identity claim the gate verifies against the run's head rather than
trusting - instead of being re-dispatched until the dice come up green. Fifteen of the seventeen now read
VERIFIED, two PARTIAL on assertion failures the witness itself recorded - so the rule is
asserted register-wide below with no baseline and no exemption, and `scenario-register-row-sync.mjs` stays the
only thing that may write a row, at the shape it writes (`${pass}+${fail}-${pass + fail}`). This gate still
scores nothing: it reads the ledger's own arithmetic and compares two lists.

HS-005 measured a third census over the same directory, because a missing row is not the only way a harness ends up
unwitnessable. The witness workflow starts no preview, so a harness can only be scored on CI if it opens a server
itself - through `apps/web/e2e/witness-boot.mjs` (`ensurePreview`) or through the older direct route
`startManagedRuntime` from `preview-e2e.mjs`. Measured on `5302fffe8`, thirteen harnesses do
neither, and the twelve that remain after this unit's own conversion are pinned by name in `UNBOOTABLE_BASELINE`
below for the same reason the other two sets are: converting one is a unit on the line that authored it, and a
harness written the old way must be caught by a green test rather than by a red CI run nobody reads. This unit
converts one of the thirteen (`localization-rtl-v26`) and books the other twelve.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
E2E_DIR = REPO / "apps" / "web" / "e2e"
REGISTER = REPO / "docs" / "qa" / "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
WORKFLOW = REPO / ".github" / "workflows" / "line5-browser-witness.yml"
HARNESS_SUFFIX = "-v26.mjs"

# Pinned at `803dbd60a`, generated by the census rather than hand-typed, and shrunk by this unit's own row for
# `code-separator-ceilings-v26` (run 51048871541). Every name here is a harness the witness workflow could run
# and the register does not mention. When one gains a row, delete it here in the same PR - that is the whole
# point of the ratchet. `admin-preferences-three-tabs-v26` arrived from main after the pin was written and is
# deliberately absent here: this unit registered it (run 51054979471) rather than pinning it, which is what the
# failing comparison was asking for. `project-website-v26` is absent for the opposite reason: PUB-001w (#2709)
# gave it a row while this branch was open, so the pin had to lose it - the direction that stops a baseline
# being quietly re-inflated by whoever appends next. HS-002 removed twenty-three further names, the ones whose
# green CI witness already existed and only needed a row: each is listed with its run id and tested head under
# docs/workspace/evidence/line3-hs002-artifact-harvest-2026-12-22/. Twenty-six of the forty-three names had a
# retained witness artifact at all. Three of those twenty-six stayed in this pin: `edit-replace-v26` and
# `page-setup-v26` because their newest retained witness was then RED, and an older green run would have buried that
# failure in the register; `help-online-preference-v26` because it writes its evidence under another name and
# is pinned in UNWITNESSABLE_BASELINE below. Those seventeen names, plus the three just described, were the
# honest residue at HS-002: they needed a dispatch or a harness fix, not a row. CB-66 is the dispatch that spent
# the harness fix on `edit-replace-v26`, so that name no longer sits in this pin, and the CI witness CB-67b
# dispatched on the head that shipped its harness (`a3b25caa0`, run 51573673805) took `page-setup-v26` out beside it.
# HS-006 spent the two dispatches that inference was asking for: `workflow_dispatch` on `line5-browser-witness`,
# `--ref main`, sha `6d67e483a`, runs 51170493961 and 51171149475. Both came back RED, so neither name gained a row
# and the pin keeps sixteen entries; what the unit bought is the cause, which no longer reads as an inference.
#
# HS-003 (line 3, witness governance) spent the dispatches this residue was asking for: thirteen of the names
# below - every one except the three HS-002 refused above and the four that UNWITNESSABLE_BASELINE also names,
# whose reports the shared verdict step cannot locate at all - were run through `line5-browser-witness` on
# `c2667181f`, and each artifact was judged with the repository's own
# `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs` rather than a rule written inside this script.
# Three came back GREEN and left the pin with their rows (runs 51086174054, 51086922477, 51087613295), leaving
# Measured on `5302fffe8` this pin held seventeen names, none of which stayed for the reason "untested". HS-005b,
# HS-007, HS-008, HS-009, HS-011, HS-012, HS-013 and HS-014 have spent fifteen of them between them; CB-66 spent
# the sixteenth on `edit-replace-v26`, which leaves the one below.
#   * `edit-replace-v26` - HS-006 re-ran it on `6d67e483a` (run 51170493961, job `witness (edit-replace-v26.mjs)`).
#     WB-02 (#2727) is an ancestor of that head and it did retire the flake: the retained artifact went from 978 B
#     of logs to 2312 B carrying `apps/web/e2e/artifacts/edit-replace-v26/report.json`, where the older run could
#     only print `VERDICT refused reason=no_evidence_json`. What the report says is that Chrome came up and the
#     document never did: `WAIT_TIMEOUT: first load document` at `preview-e2e.mjs:2160` through `Page.navigate`
#     from `edit-replace-v26.mjs:348` - 1 recorded leg (the teardown), 0 pass, 1 exception, out of the 8 the file
#     declares. The cause was this harness's own boot order rather than a fixture question, and CB-66 is the unit
#     that spent it: two further dispatches failed under the same reading (run 51301455792 at
#     `WAIT_TIMEOUT: first load document`, run 51307016330 at `ASSERTION_FAILED: the Edit > Replace menu row is
#     missing or disabled`), and the served run behind them found the product defect - the shipped dialog posted the
#     find/replace pair in a sibling key where `src/construction_pm/global_change_api.py:532-534` validates it as
#     `value`, so every Replace preview answered 400. CB-66 repaired the boot order, the popup, the unpinned boot
#     locale, the invented needle and a fixed-sleep race, put the pair on `value` (`4a37680e4`), and was witnessed
#     in CI on the head it carried - run 51322411837 on `e6338947e`, 8 scenarios / 8 pass / 0 fail, 0 apiFailures,
#     0 unclaimed noise - with that artifact committed at
#     `docs/workspace/evidence/edit-replace-v26-ci-51322411837/` and the register row scored from it by
#     `scenario-register-row-sync.mjs`;
#   * `page-setup-v26` - same head, run 51171149475: 13 legs, 12 pass, 1 fail, and the failure is
#     `ASSERTION_FAILED: cb30-header-all-pages: the printed document has 1 sheet(s); fewer than 2 cannot
#     distinguish a repeated band from a single one`, raised in `printSheets` at `page-setup-v26.mjs:880` from the
#     scenario at its line 1687. Identical message on `0c5991f4b` (run 51168544884) with the same noise counters -
#     exceptions, consoleErrors and apiFailures all empty in both - and the local witness of 2026-12-14
#     (`f03b9526e`) recorded 14 legs, 0 failures, the band on two sheets, so CI's viewport is not printing the
#     fixture the scenario was written against even though the harness argues at its lines 1675-1680 that the
#     at-least-two requirement sits safely on this repeated print. Booked in
#     `docs/workspace/evidence/line3-hs006-red-refusals-rewitness-2026-12-23/witness.md` and not repaired there:
#     repairing it means rebuilding another unit's fixture and re-dispatching, and a pin comment is not where a
#     harness gets rewritten. CB-67 (#2809, `58b0d9ce2`) is the unit that read the refusal as a finding: the
#     document reached two sheets only because the runner's window overflowed the shipped page. CB-67b (#2813,
#     `a3b25caa0`) is the unit that turned the claim into a condition the leg produces - `lengthenSheet` borrows
#     the dialog's own Margins control to shorten the sheet until an in-memory `Page.printToPDF` probe says it
#     paginates, from the edge the counted band does not live in, and `handBackSheet` returns the page byte for
#     byte; `countOnPaper` and `paperTokens` stop S17 crediting a group with a token its sheet draws twice; and
#     `pinWorkspaceLanguage` fixes the locale the sheets are measured in (contract `cubi-page-setup-v26.v5`).
#     The name left this pin on that certificate, not on a local walk: CI run 51573673805 on `a3b25caa0` came
#     back 19 scenarios, 19 pass / 0 fail, captured 2026-12-24T11:19:04.214Z with `gitHead` and `testedCodeSha`
#     both the landed commit, and its report plus the thirteen printed PDFs it names - sha256 and byte count
#     re-verified against the record before the copy - sit at
#     `docs/workspace/evidence/page-setup-v26-ci-51573673805/`. `scenario-register-row-sync.mjs --apply` wrote the
#     row from that artifact after its dry run and its nine planted falsifications, and
#     `page-setup-v26-evidence-summary.mjs` refuses any v5 run that cannot name the edge it shortened, the sheet
#     the band actually landed on, or how many times the paper draws each credited token.
#   * `tools005b-baseline-source-v26` - 9 scenarios all pass, but `status` absent;
#   * `auto-reorg-v26` - 7 scenarios all pass, but `status` absent; `testedCodeSha` empty;
#   * `account-password-v26` - no report JSON; the harness log raises: Error: CONSTRUCTION_PM_POSTGRES_DSN is required: this witness rotates a real credential;
#   * `print-letters-v26` - no report JSON; the harness log raises: Error: PREVIEW_DID_NOT_START: fetch failed;
#   * `portfolio-v26` - no report JSON; the harness log raises: Error: PREVIEW_DID_NOT_START: fetch failed;
#   * `localization-rtl-v26` - left this pin in HS-005b: it boots through `witness-boot.mjs` now (#2726), was
#     witnessed on CI run 51141562646, and its row is scored from that artifact rather than typed.
#   * `publish-layouts-v26`, `remote-exchange-v26` - dispatched, but no artifact was retained yet when this
#     comment was written; the pin keeps them so the register cannot claim a run it has not read.
#   * `portfolio-v26`, `print-letters-v26`, `publish-layouts-v26` - left this pin in HS-012: all three were
#     converted onto `witness-boot.mjs` and witnessed on CI (portfolio run 51280613521, publish-layouts run
#     51280648445, print-letters run 51281458996), and their rows are scored from those artifacts rather than typed.
#     Two came back green; print-letters came back red on `a scaling control exists: 1 hit(s)`, which is the harness
#     asserting a pre-CB-29 world rather than a product defect, and its row says so instead of being repaired here.
#     The three dispatches went out together and the middle one (51280627116) was cancelled before its jobs started,
#     so `concurrency: line5-browser-witness-${{ github.ref }}` serialises a ref's witness runs - one dispatch per
#     ref at a time is the shape that actually retains an artifact.
#   * `remote-exchange-v26` - left this pin in HS-013: UTIL-002c's walk was the one the two pins both held that
#     HS-012 named as next. It carried the same two defects in a third shape - `|| "http://127.0.0.1:4377"`, and no
#     stamp - plus one HS-011/HS-012 did not have: its `main()` had no `try` at all, so its teardown lived on the
#     success tail of main and in a module-level `main().catch` that wrote the JSON before anything released the
#     runtime. Converting it re-indented nothing: the ordered teardown moved into one `witnessRun()` wrapper around
#     main, whose catch carries HS-007's crash record and whose finally releases, stamps, then writes. Re-measured
#     on the rebased head the census walks 137 `*-v26.mjs` files, 113 importing `./witness-boot.mjs`, 22 calling
#     `startManagedRuntime`, and 5 doing neither - the 5 pinned below. The harness also stopped writing its
#     committed `docs/workspace/evidence/util-002c-remote-exchange-<date>/` copy under CI: that directory is dated
#     by the run whose numbers it carries, and a witness job runs inside a checkout where the file is tracked, so
#     the old code would have overwritten 2026-12-11's evidence with today's walk. The gate covers both writers it
#     shipped with - the report copy and the frame copy in `capture()` - which is why the count below is four.
#     Witnessed on CI (run 51289530764 on `f559b451a`: 9 scenarios, 9 pass, 0 fail) and scored from that artifact,
#     so the row's numbers are the witness's own. The first local walk on this Windows host read 6/9, S7 timing out
#     on `admin project open`; the same head then walked 9/9 in CI and 9/9 again locally on a quiet host, both times
#     120 exchange calls and 18 frames / 16 distinct - the fingerprint UTIL-002c's archived 2026-12-11 green run
#     carries - so the red measured a loaded machine rather than the conversion, and no other unit's assertions moved.
#     Scoring that row also exposed a defect in the instrument itself: `CONTROL` mode printed
#     `CONTROL PASS: all 8 planted falsifications were refused` and exited 1, because HS-012 raised the sentence to
#     eight and left the exit comparing to seven. A lane reading the status would abort on a passing control; a lane
#     reading the line would sail through a failing one. Both numbers now come from one counter that each
#     falsification increments through a shared helper, with a floor of eight so a lost falsification fails, and the
#     agreement between message and exit code is pinned behaviourally below.
#   * `activity-udf-values-v26`, `external-applications-v26`, `formula-columns-v26` - left this pin in HS-014: the
#     three shared one shape and two leaks. Each resolved `|| "http://127.0.0.1:<port>"`, polled `/preview/health` as
#     the first statement of `main()`, built its `report` literal inside main, and ended in a module-level
#     `main().catch` that exited without a stamped artifact. Each also hard-codes a default `CUBI_EVIDENCE_DATE` that
#     matches a directory committed to this repository - `activity-udf-values-v26-2026-11-12` (7 tracked files),
#     `line3-tools003-external-applications-2026-12-15` (103), `formula-columns-v26-2026-11-13` (12) - and writes both
#     its frames and its JSON into it, so an unconverted witness run overwrites the evidence its own row cites. The
#     conversion hoists `report` to module scope, moves the serialisation into a `witnessRun()` wrapper (the only
#     shape that covers a throw before main's `try` without re-indenting 300-500 walked lines), and puts
#     `writesCommittedEvidence` on the mkdir, the frame copy and the committed JSON copy - four occurrences each, the
#     count the test below pins. Re-measured on the converted head: 137 `*-v26.mjs`, 116 importing
#     `./witness-boot.mjs`, 22 calling `startManagedRuntime`, and 2 doing neither - the two pinned below.
#   * `report-organizations-v26`, `report-wizard-v26` - left this pin in HS-011: both were converted onto
#     `witness-boot.mjs`, both were then witnessed on CI (wizard 51260815813 on `9db9492b8`, 9/0; organizations
#     51265905565 on `2d74d8eb6`, 13/0), and their rows are scored from those artifacts by
#     `scenario-register-row-sync.mjs` rather than typed - the route `localization-rtl-v26` and
#     `adm006-industry-tab-v26` took above.
#   * admin-time-abbreviations-v26, comparisons-window-v26,
#     schedule-population-v26 - not dispatched, because they are already booked below as writing their
#     evidence outside the directory the verdict step reads; a dispatch would spend CI minutes to learn
#     what that booking already says.
#   * adm006-industry-tab-v26 - left this pin in HS-009: the harness writes under its own stem now, so the CI
#     witness can see it, and its row is authored with the same commit and scored from the Actions artifact
#     rather than typed - the route `localization-rtl-v26` took above.
# The two refusals whose scenario lists are all-pass are harness reporting defects (the shared verdict step
# needs a `status` field and, for auto-reorg, a non-empty `testedCodeSha`), booked against their owning
# matrix rows and not laundered into VERIFIED by editing this file or theirs.
#   * dissolve-v26 - left this pin in ENG-KEY-K023b (line 2) once the owner approved the dispatch:
#     `line5-browser-witness` ran the harness on the head it landed on (`0bef0fc1d`, run 52977935628) and the
#     artifact GitHub retained reports 8 scenarios, 8 pass / 0 fail, `gitHead` equal to `testedCodeSha`, and
#     empty `exceptions`, `consoleErrors`, `apiFailures` and every unclaimed-noise list.
#     `scenario-register-row-sync.mjs --apply` wrote the row from that pack - committed at
#     `docs/workspace/evidence/dissolve-v26-ci-52977935628/` - so the ledger's numbers are the witness's own,
#     and `tests/test_dissolve_register_booking.py` re-scores the committed artifact to keep them that way.
#     The local walk stays in the tree at `docs/workspace/evidence/dissolve-v26-2026-12-31/` as the rehearsal
#     it was: its report names `3aefe9b1c`, the main tip this branch carried, which is how a reader tells the
#     two apart. What the pin was written for is still true - a local Chromium run is not a CI witness, and
#     typing numbers into the register would make the row exactly the claim this file exists to refuse - the
#     dispatch is simply no longer unspent.
UNREGISTERED_BASELINE = [
    "account-password-v26",
    "comparisons-window-v26",
    "schedule-population-v26",
]

# Rows whose `spec` value is not a `*-v26.mjs` file. Both are real harnesses with a different suffix
# (`activities-v26-scenarios.mjs`, `launcher-reference-project.mjs`), so the finding is that the witness
# workflow's own glob cannot discover them: a change to either runs no browser leg, and the row can only be
# re-scored by an explicit `harness=` dispatch. Booked against this row rather than fixed here, because the
# workflow is shared by every line and silently widening its matrix would change what other lines' PRs run.
PHANTOM_BASELINE = ["activities-v26-scenarios", "launcher-reference-project"]

HEADER = [
    "spec", "status", "passed", "failed", "scenarios", "evidence_source",
    "batch", "isolated", "root_cause", "note", "first_failure",
]

# Harnesses whose own source writes its witness report into a directory that is not its file name. The
# witness workflow judges `apps/web/e2e/artifacts/<harness>` (`.github/workflows/line5-browser-witness.yml:376`
# passes exactly that path with `base="${{ matrix.harness }}"` then `base="${base%.mjs}"` on the next line), so for either name here the browser may run
# perfectly and the run still ends `VERDICT refused reason=no_evidence_json`: measured on run 51046911795 for
# help-online-preference-v26, whose gate step printed `no_evidence_json path=apps/web/e2e/artifacts/help-online-preference-v26`
# on top of an artifact holding 6 scenarios, 6 pass, `status=passed` and no noise, because the file wrote to
# `artifactsDir/help-online-preference` (`:57` of that harness's blob before this unit).
#
# HS-008 fixed the two names whose only defect was that path - `admin-time-abbreviations-v26` and
# `help-online-preference-v26`, both authored by ADM-004b/ADM-004c (`f2064a310`), both already importing
# `witness-boot.mjs` and stamping their report, so `violations()` in `tests/test_witness_ci_boot_contract.py`
# measured empty for them before and after. Each now builds its directory from its own file stem, and its
# `capture()` prefix moved with it because line 5's guard (`witness-boot.test.mjs:780`) refuses a harness that
# screenshots into a directory nothing creates. No document cited the old paths, so the rename moved the evidence
# rather than breaking a pointer to it.
#
# HS-009 took the third name, and it was more than a rename: `adm006-industry-tab-v26` wrote
# `artifactsDir/adm-006-industry-tab` and stamped nothing, booting through its own `startManagedRuntime` and
# publishing its own `status`, so it needed the conversion `localization-rtl-v26` went through in #2726 - the
# shared boot, `stampWitnessReport`, the harness's own stem - before a CI dispatch could score it at all.
#
# What stays here is not a path problem alone, and the fix belongs to the unit that authored each harness:
# `comparisons-window-v26` writes `artifactsDir/cubi-003-comparisons` (`:42`) and came from CUBI-003
# (`8e070fb38`); `schedule-population-v26` came from SCH-006 (`14f229382`), a row family line 2 holds. For those
# two the directory rename is the smaller half of the work.
#
# This is a ratchet in the same direction as the row baseline, and for the same reason: a future unit that renames
# an output directory is caught here rather than discovered by a red CI run. It is not a claim that the names left
# here are untested - only that they are un-witnessable through the shared CI leg as written.
UNWITNESSABLE_BASELINE = [
    "comparisons-window-v26",
    "schedule-population-v26",
]

# Harnesses that neither attach to a preview the CI starts nor start one of their own, so the shared browser-witness
# leg cannot score them however well the browser walks. Measured on `5302fffe8` by the census itself (`unbootable`
# below), over the 131 `*-v26.mjs` files the workflow discovers. On `5302fffe8`: 97 import `./witness-boot.mjs`,
# 21 call `startManagedRuntime`, and 13 do neither - this unit converts one of them, so the pinned twelve are what
# the same walk returns on the converted head `28124aae9` (98 / 21 / 12; 99 / 21 / 12 once #2729's harness is counted). Ten of the twelve resolve a literal
# `http://127.0.0.1:<port>` fallback, which is the `PREVIEW_DID_NOT_START` death HS-003 recorded on runs
# 51093235469, 51109016430, 51084644286 and 51109703421; `schedule-population-v26` falls back to `null` instead.
# The twelfth is not that shape and is booked separately: `account-password-v26` does start a server, but its own
# `production-login-server.py` on a port it probes (`:296`, `:309`, `:607` of its `5302fffe8` blob) rather than the
# preview either boot route provides, and it throws before any browser unless
# `CONSTRUCTION_PM_POSTGRES_DSN` is set (`:63-64`) - which is HS-003's stated blocker for it, not a missing boot.
#
# The same set carries HS-003's other half: ten of the twelve assemble their `report` literal with no `status` key
# and never assign one later, so the verdict would still refuse them with `[status_absent]` even with a preview
# booted. The two exceptions are named rather than smoothed over - `admin-currencies-rail-v26` does assign
# `report.status`, and `schedule-population-v26` builds its report in a shape this census deliberately does not
# read, because brace-matching a JS object literal across 131 harnesses is the kind of rule that starts failing on
# formatting rather than on substance.
#
# Conversion is five lines - `ensurePreview` before `launchChrome`, `witness?.stop` as the first statement of the
# finally, `stampWitnessReport` before the artifact is serialised - and it belongs to whichever line authored the
# harness, which is why this is a pinned set and not a fix list. The release order is not a style point:
# `apps/web/e2e/witness-boot.test.mjs` pins the six harnesses that serialise before they release and refuses a
# seventh, because a write that throws between the two lines leaves the runner holding the port it booted.
# `localization-rtl-v26` left this set in #2726 and `admin-currencies-rail-v26` left it here, because
# CB-62b needs a CI witness of that rail and the harness could not boot what it measured. Delete a
# name here in the same PR that boots it.
#
# HS-011 took the CB-15 pair - `report-wizard-v26` and `report-organizations-v26` - the last two names here that
# died the plain `PREVIEW_DID_NOT_START` death: both resolved `process.env.CUBI_PREVIEW_URL` with a
# `|| "http://127.0.0.1:4198"` fallback, so a dispatch launched Chrome, polled a closed port and never reached
# scenario one. Re-measured on that head (`a752fa223`) the census walks 134 `*-v26.mjs` files, 106 importing
# `./witness-boot.mjs`, 22 calling `startManagedRuntime`, and 9 doing neither - the nine pinned below. Both files
# also stamped nothing, so they were in `UNREGISTERED_BASELINE` at the same time; each leaves that pin with this
# unit too, with a CI witness behind its row. The pairing is the point: a harness that boots nothing cannot be
# scored, and a harness with no row cannot be cited.
#
# HS-012 took `portfolio-v26`, `print-letters-v26` and `publish-layouts-v26`, the three that carried the same two
# defects on `02d48e2e1`. Re-measured on the converted head the census walks 136 `*-v26.mjs` files, 111 importing
# `./witness-boot.mjs`, 22 calling `startManagedRuntime`, and 6 doing neither - the six pinned below. What the
# walks proved is asymmetric, and the pin does not hide it: portfolio finished 8/8 and publish-layouts 10/10, while
# print-letters fails its S3 on `a scaling control exists: 1 hit(s)`. That leg asserts four absences the app has
# since filled - CB-29 (scaling), CB-30 (header/footer bands) and CB-31 (Options tab) - against an artifact of its
# own (`docs/workspace/evidence/line5-print-letters-v26-2026-12-11/print-letters-v26.json`, head `edcd33637`) that
# recorded `scaling: 0, header: 0, footer: 0, options: 0, tabs: []`. CB-42 corrected the *register row* for that
# drift and left the harness asserting the old reading, and the reason nobody noticed is this pin: the harness could
# not run in CI because it booted nothing. The assertion refresh is booked as CB-42's harness-side half, so this
# unit ships the trio booted and scores print-letters red rather than quietly rewriting what its row will claim.
# HS-017 later did that refresh: S3 asserts the shipped control set and S4 the shipped apply-and-close, the leg is
# run 51490654980 on 089a315d3 (8 pass / 0 fail), and the row reads VERIFIED 8+0-8. Everything above is how the row
# got there, not what it now says - see docs/workspace/evidence/line3-hs017-print-letters-s3-2026-12-24/witness.md.
UNBOOTABLE_BASELINE = [
    "account-password-v26",
    "schedule-population-v26",
]

_LIT_JOIN = re.compile(r"join\(\s*artifactsDir\s*,\s*[\"']([^\"']+)[\"']")
_VAR_JOIN = re.compile(r"join\(\s*artifactsDir\s*,\s*([A-Za-z_$][A-Za-z0-9_$]*)\s*\)")
_CONST_STR = re.compile(r"const\s+([A-Za-z0-9_$]+)\s*=\s*[\"']([^\"']+)[\"']")
_BOOT_IMPORT = re.compile(r"from\s+[\"']\./witness-boot\.mjs[\"']")
_DIRECT_BOOT = re.compile(r"\bstartManagedRuntime\b")


def evidence_dirs(source):
    """Directory names this harness writes under `artifactsDir`, resolving a `suiteName`-style constant."""
    consts = dict(_CONST_STR.findall(source))
    names = set(_LIT_JOIN.findall(source))
    for match in _VAR_JOIN.finditer(source):
        if match.group(1) in consts:
            names.add(consts[match.group(1)])
    return names


def unwitnessable(pairs):
    """Harness names that write their report somewhere the CI verdict step cannot find.

    A harness with no literal `artifactsDir` join at all is excluded: it takes the shared default from
    `preview-e2e.mjs`, which is its own name, and `project-website-v26` proves that shape witnesses fine
    (run 51040820389).
    """
    out = []
    for name, source in pairs:
        candidates = {d for d in evidence_dirs(source) if d not in (".", "..")}
        if candidates and name not in candidates:
            out.append(name)
    return sorted(out)


def unbootable(pairs):
    """Harness names that cannot open a preview on CI, read from their own source.

    Two facts, and a harness has to fail both to be listed: no import of the shared boot module, and no reference to
    `startManagedRuntime`, the direct route the CB-53 harnesses use. Either one alone makes it scorable, because
    either one means something is listening before the harness polls `/preview/health`. A harness that attaches to a
    developer's running preview *and* imports the boot still counts as bootable: `ensurePreview` is what makes the
    attach-or-boot choice, so the import is the fact that matters, not the default in the literal.
    """
    return sorted(
        name
        for name, source in pairs
        if not _BOOT_IMPORT.search(source) and not _DIRECT_BOOT.search(source)
    )


def harness_names(dir_names):
    """The names the witness workflow would consider a harness: `*-v26.mjs`, minus the `.mjs` it appends.

    The register's `spec` column is a file name without its extension, `-v26` included, so only `.mjs` comes
    off here. Stripping the whole suffix would compare `cost-capture` against a row named `cost-capture-v26`
    and report every harness as unregistered.
    """
    return sorted(n[: -len(".mjs")] for n in dir_names if n.endswith(HARNESS_SUFFIX))


def register_specs(text):
    """Column 1 of every non-header row, in file order."""
    rows = [line.split("\t") for line in text.split("\n")[1:] if line.strip()]
    return [r[0] for r in rows], rows


def census(files, specs):
    """(unregistered, phantom): harnesses with no row, and rows with no harness."""
    file_set = set(files)
    spec_set = set(specs)
    unregistered = sorted(f for f in file_set if f not in spec_set)
    phantom = sorted(s for s in spec_set if s not in file_set)
    return unregistered, phantom


def read_files():
    assert E2E_DIR.is_dir(), "apps/web/e2e is missing from this checkout, so the census would prove nothing"
    return harness_names(p.name for p in E2E_DIR.iterdir() if p.is_file())


def read_register():
    assert REGISTER.is_file(), "the e2e register is missing from this checkout"
    text = REGISTER.read_bytes().decode("utf-8").replace("\r\n", "\n")
    specs, rows = register_specs(text)
    return text, specs, rows


def test_the_universe_rule_is_still_the_workflows_own_glob() -> None:
    """The set this gate is over is defined by the CI, so the test reads the CI's filter."""
    assert WORKFLOW.is_file(), "line5-browser-witness.yml is gone; the harness universe is undefined"
    body = WORKFLOW.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert "apps/web/e2e/*%s" % HARNESS_SUFFIX in body, (
        "the witness workflow no longer discovers harnesses as apps/web/e2e/*%s, so this gate's universe"
        " must be re-derived from whatever it does discover instead" % HARNESS_SUFFIX
    )


def test_register_keeps_its_header_and_column_count() -> None:
    _text, specs, rows = read_register()
    assert specs, "the register has no data rows"
    wrong = [(i + 2, len(r)) for i, r in enumerate(rows) if len(r) != len(HEADER)]
    assert not wrong, "%d row(s) do not carry the header's %d columns: %s" % (len(wrong), len(HEADER), wrong[:5])
    dupes = sorted({s for s in specs if specs.count(s) > 1})
    assert not dupes, "two rows score the same harness, so the register no longer says one thing per harness: %s" % dupes


def test_harness_register_census_matches_its_pinned_baseline() -> None:
    files = read_files()
    _text, specs, _rows = read_register()
    unregistered, phantom = census(files, specs)
    assert unregistered == sorted(UNREGISTERED_BASELINE), (
        "%d harness(es) differ from the pinned unregistered set - newly added without a register row: %s; "
        "now registered, so delete them from UNREGISTERED_BASELINE in this PR: %s"
        % (
            len(set(unregistered) ^ set(UNREGISTERED_BASELINE)),
            [u for u in unregistered if u not in set(UNREGISTERED_BASELINE)],
            [u for u in UNREGISTERED_BASELINE if u not in set(unregistered)],
        )
    )
    assert phantom == sorted(PHANTOM_BASELINE), (
        "%d row(s) name no %s file beyond the pinned pair - a row whose harness was renamed or deleted is a"
        " claim about a file that does not exist: %s" % (len(phantom), HARNESS_SUFFIX, phantom)
    )
    assert len(files) == len(UNREGISTERED_BASELINE) + sum(1 for f in files if f in set(specs)), (
        "the two directions of the census do not add up to the harness list: %d files, %d unregistered"
        % (len(files), len(unregistered))
    )


def test_census_reports_a_harness_landed_without_a_row() -> None:
    """Negative control: the defect this gate exists for is a new harness nobody registered."""
    unregistered, phantom = census(["alpha-v26", "beta-v26"], ["alpha-v26"])
    assert (unregistered, phantom) == (["beta-v26"], []), (unregistered, phantom)


def test_census_reports_a_row_whose_harness_is_gone() -> None:
    """Negative control, other direction: a row that certifies a deleted file must not pass silently."""
    unregistered, phantom = census(["alpha-v26"], ["alpha-v26", "gamma-v26"])
    assert (unregistered, phantom) == ([], ["gamma-v26"]), (unregistered, phantom)


def test_census_moves_when_a_harness_is_registered() -> None:
    """The ratchet runs both ways: scoring a harness shrinks the baseline, and this test proves the set is recomputed."""
    before = census(["alpha-v26", "beta-v26"], ["alpha-v26"])[0]
    after = census(["alpha-v26", "beta-v26"], ["alpha-v26", "beta-v26"])[0]
    assert before == ["beta-v26"] and after == [], (before, after)


def test_harness_names_come_from_file_names_not_from_a_hand_list() -> None:
    """The universe is derived from the directory, so renaming a harness cannot hide it from the gate."""
    assert harness_names(["alpha-v26.mjs", "beta-v26.mjs", "helper.mjs", "alpha-v26.log"]) == ["alpha-v26", "beta-v26"]


def citation_problems(text, rows):
    """Check every `register row N` claim made beside a harness name against the register's own order."""
    cited = sorted(set(re.findall(r"`([A-Za-z0-9._/-]+\.mjs)`[^|]{0,140}?register row (\d+)", text)))
    problems = []
    for path, number in cited:
        harness = path.rsplit("/", 1)[-1][: -len(".mjs")]
        index = int(number) - 1
        if index >= len(rows):
            problems.append("%s cites row %s, the register has %d rows" % (harness, number, len(rows)))
        elif rows[index][0] != harness:
            problems.append("%s cites row %s, which is %s" % (harness, number, rows[index][0]))
    return len(cited), problems


def test_matrix_register_row_citations_point_at_the_harness_they_name() -> None:
    """A row index is a claim about a file. The one on this tree was measured false.

    ADM-004k's cell says the General and Data Limits tabs were walked in
    "`apps/web/e2e/code-separator-ceilings-v26.mjs`, line 4's register row 84", while row 84 of the register on
    `803dbd60a` is `ws011-tab-groups-v26` and `code-separator-ceilings-v26` had no row at all. This unit gives
    the harness a row and rewrites the citation to a CI run id, because a row index moves every time another
    line appends; the assertion covers whatever citations remain, so it does not depend on a pinned count.
    """
    matrix = REPO / "docs" / "workspace" / "architecture" / "v26-window-traceability-and-acceptance-matrix.md"
    text = matrix.read_bytes().decode("utf-8").replace("\r\n", "\n")
    _specs, rows = register_specs(REGISTER.read_bytes().decode("utf-8").replace("\r\n", "\n"))
    _found, problems = citation_problems(text, rows)
    assert not problems, problems


def test_a_citation_to_the_wrong_row_is_reported() -> None:
    """Negative control: the check must fail on the exact shape measured above, and pass when corrected."""
    rows = [["row-%03d-v26" % i] for i in range(1, 100)]
    rows[83][0] = "ws011-tab-groups-v26"
    planted = "walked for the tabs (`apps/web/e2e/code-separator-ceilings-v26.mjs`, register row 84)"
    found, problems = citation_problems(planted, rows)
    assert found == 1 and len(problems) == 1, (found, problems)
    assert problems[0].endswith("which is ws011-tab-groups-v26"), problems
    corrected = planted.replace("code-separator-ceilings-v26.mjs", "ws011-tab-groups-v26.mjs")
    assert citation_problems(corrected, rows) == (1, []), citation_problems(corrected, rows)


def test_a_citation_past_the_end_of_the_register_is_reported() -> None:
    """Negative control: a row number can also stop existing, which is a different failure to a wrong one."""
    found, problems = citation_problems("`x-v26.mjs`, register row 90", [["only-v26"]])
    assert found == 1 and problems == ["x-v26 cites row 90, the register has 1 rows"], (found, problems)


def test_a_citation_in_another_cells_clause_is_not_mistaken_for_this_one() -> None:
    """Precision control: the 140-character window stops at the cell boundary, so a citation cannot pair
    with a harness named in a different cell of the same row."""
    rows = [["only-v26"], ["ws011-tab-groups-v26"]]
    text = "| a | `code-separator-ceilings-v26.mjs` is mentioned here | register row 2 names something else |\n"
    found, _problems = citation_problems(text, rows)
    assert found == 0, (found, text)


def test_the_unwitnessable_set_matches_what_was_measured() -> None:
    """Four harnesses write their report where the CI verdict step cannot look, so they can never be scored there."""
    pairs = []
    for name in read_files():
        path = E2E_DIR / (name + ".mjs")
        pairs.append((name, path.read_bytes().decode("utf-8", "replace")))
    found = unwitnessable(pairs)
    assert found == sorted(UNWITNESSABLE_BASELINE), (
        "%d harness(es) differ from the pinned set - newly renamed away from its own artifact directory, so a CI"
        " witness of it would end no_evidence_json: %s; fixed (or removed), so shrink UNWITNESSABLE_BASELINE in"
        " the same PR: %s"
        % (len(set(found) ^ set(UNWITNESSABLE_BASELINE)), [f for f in found if f not in set(UNWITNESSABLE_BASELINE)],
           [f for f in UNWITNESSABLE_BASELINE if f not in set(found)])
    )


def test_a_harness_that_writes_under_another_name_is_reported() -> None:
    """Negative control: the shape measured on help-online-preference-v26 must be catchable from source alone."""
    planted = 'const outDir = join(artifactsDir, "some-other-name");'
    assert unwitnessable([("help-online-preference-v26", planted)]) == ["help-online-preference-v26"]


def test_a_harness_that_uses_its_own_name_or_the_default_is_not_reported() -> None:
    """Precision control: the shared default and a resolved `suiteName` constant are both witnessable."""
    own = 'const outDir = join(artifactsDir, "project-website-v26");'
    via_const = "const suiteName = \"alpha-v26\";" + chr(10) + "const outDir = join(artifactsDir, suiteName);"
    default = "const outDir = join(scratch, \"frames\");"
    assert unwitnessable([("project-website-v26", own), ("alpha-v26", via_const), ("beta-v26", default)]) == []


def test_a_harness_writing_upwards_is_not_mistaken_for_a_renamed_one() -> None:
    """Precision control: `join(artifactsDir, "..", ...)` builds an evidence bundle path, not a report directory."""
    up = 'const evidenceDir = join(artifactsDir, "..", "..", "docs", "workspace", "evidence", suite);'
    assert unwitnessable([("gamma-v26", up)]) == []


def read_sources(names):
    """(name, source) pairs for harness names, so a gate can read the thing it is deciding about."""
    return [(name, (E2E_DIR / (name + ".mjs")).read_bytes().decode("utf-8", "replace")) for name in names]


def test_the_unbootable_set_matches_what_was_measured() -> None:
    """Thirteen boot no preview and reference no boot route on `5302fffe8`; the nine left here are what this head
    measures, after `localization-rtl-v26` was converted in #2726 (measured with `git show` over both heads by
    `docs/workspace/evidence/line3-hs005-rtl-witness-boot-2026-12-22/boot-census.md`), `admin-currencies-rail-v26`
    in HS-008, and the CB-15 pair `report-wizard-v26` and `report-organizations-v26` in HS-011 - which is the shape
    the two runs of `PREVIEW_DID_NOT_START: fetch failed` on CB-34 turned out to be.

    The nine that stay are not one defect: `account-password-v26` throws before any browser without
    `CONSTRUCTION_PM_POSTGRES_DSN`, `schedule-population-v26` is a line-2 row family whose report never reaches the
    judged directory either, and the seven others still resolve a localhost fallback and are named in the pin above."""
    found = unbootable(read_sources(read_files()))
    assert found == sorted(UNBOOTABLE_BASELINE), (
        "%d harness(es) differ from the pinned set - new, or written without either boot route, so a CI witness of"
        " it ends at PREVIEW_DID_NOT_START: %s; converted to one of the boot routes, so delete it from"
        " UNBOOTABLE_BASELINE in the same PR: %s"
        % (
            len(set(found) ^ set(UNBOOTABLE_BASELINE)),
            [f for f in found if f not in set(UNBOOTABLE_BASELINE)],
            [f for f in UNBOOTABLE_BASELINE if f not in set(found)],
        )
    )


def test_localization_rtl_v26_boots_before_it_launches_and_stamps_before_it_writes() -> None:
    """HS-005's own conversion, asserted as a shape rather than as a diff somebody has to eyeball.

    Order is the substance here: a boot that comes after `launchChrome` still leaves the browser pointing at nothing,
    and a stamp that comes after `writeReport` leaves the artifact the gate reads without a `status` - which is the
    exact pair of failures HS-003 booked this harness for.
    """
    source = (E2E_DIR / "localization-rtl-v26.mjs").read_bytes().decode("utf-8")
    assert unbootable([("localization-rtl-v26", source)]) == []
    assert _BOOT_IMPORT.search(source), "the harness no longer imports the shared boot this unit converted it to"
    assert not re.search(
        r"(?:const|let)\s+baseUrl\s*=\s*process\.env\.CUBI_PREVIEW_URL\s*\|\|\s*[\"']http", source
    ), "a localhost default is back, which is the line that made a CI run poll a port nobody had opened"
    assert source.index("ensurePreview(") < source.index("launchChrome()"), (
        "the preview has to be booted before Chrome starts, or the browser launches against a port that is closed"
    )
    assert source.index("stampWitnessReport(report, scenarios);") < source.rindex("writeReport();"), (
        "the report must carry `status` before it is written, or the verdict step reads a file that never says"
        " whether the walk passed"
    )
    assert "witness?.stop" in source, "a runtime this harness booted has to be stopped on the way out"
    teardown = source[source.rindex("} finally {"):]
    assert teardown.index("witness.stop()") < teardown.index("stampWitnessReport("), (
        "the preview has to be released before the artifact is serialised: a write that throws between the two lines"
        " skips the release and leaves the runner holding the port, which is why line 5's guard pins the six"
        " harnesses that already write first and refuses a seventh"
    )


HS007_CONVERTED = ("auto-reorg-v26", "tools005b-baseline-source-v26")
HS011_CONVERTED = ("report-wizard-v26", "report-organizations-v26")
_CRASH_RECORD = re.compile(r"scenarios\.push\(|\brecord\(|\bscenario\(")


def _hs007_teardown(source: str) -> str:
    return source[source.rindex("} finally {") :]


def _hs007_crash_catch(source: str) -> str:
    """The body of the catch that owns the teardown.

    Sliced backwards from the release block rather than matched with one regex: a lazy `catch ... finally` pattern can
    start at an inner catch several hundred lines earlier and read a passing leg's `record(` as the crash record, which
    would make the assertion below true on a harness that never logs its fatal.
    """
    cut = source.rindex("} finally {")
    start = source.rindex("  } catch (", 0, cut)
    end = source.index("{", start) + 1
    assert end < cut, "the owning catch is not closed before the teardown opens"
    return source[end:cut]


def _hs007_source(name: str) -> str:
    """The harness text with the checkout's carriage returns removed.

    A worktree under `core.autocrlf=true` hands these files back CRLF, and the ordering below compares literal lines.
    `apps/web/e2e/witness-boot.test.mjs` normalises for the same reason and its first test is about that trap.
    """
    return chr(10).join((E2E_DIR / ("%s.mjs" % name)).read_bytes().decode("utf-8").splitlines())


def test_hs007_harnesses_boot_release_and_stamp_in_the_order_the_verdict_needs() -> None:
    """HS-007's own conversions, asserted the way HS-005 asserted its one file.

    Both harnesses were refused for the same reason: every scenario passed and the artifact said nothing the gate could
    judge - `problems=[status_absent]`, and for `auto-reorg-v26` also `testedCodeSha_absent` (HS-003's booking, and
    HS-002's `no_evidence_json` shape one step earlier). The stamp, the bound sha, and the release order are what turn a
    walk into a witness, so the shape is asserted here rather than eyeballed in a diff.
    """
    for name in HS007_CONVERTED:
        source = _hs007_source(name)
        assert _BOOT_IMPORT.search(source), name + ": the shared boot import this unit added is gone"
        assert not _DIRECT_BOOT.search(source), name + ": the direct route survives, so the boot census counts it twice"
        defaults = [ln for ln in source.splitlines() if "baseUrl = process.env.CUBI_PREVIEW_URL" in ln]
        assert defaults and not any("http" in ln for ln in defaults), (
            name + ": the preview target carries a default address again, which is the line that made a CI run poll a"
            " port nobody had opened"
        )
        assert source.index("ensurePreview(") < source.index("launchChrome()"), (
            name + ": the browser starts before any preview exists"
        )
        teardown = _hs007_teardown(source)
        assert teardown.index("witness.stop()") < teardown.index("stampWitnessReport("), (
            name + ": the preview is released after the artifact is serialised, so a write that throws between the two"
            " lines leaves the runner holding the port it booted"
        )
        assert teardown.index("stampWitnessReport(") < teardown.index("writeFileSync("), (
            name + ": the bytes on disk are taken before the verdict is stamped in, which is exactly what the verdict"
            " step reads as status_absent on a run where every scenario passed"
        )
        assert "CUBI_TESTED_CODE_SHA || gitHead()" in source, (
            name + ": clause 4 of the witness rule needs the artifact to name the code state it proves, and an empty"
            " testedCodeSha is what HS-003 measured on auto-reorg-v26"
        )
        crash = _hs007_crash_catch(source)
        assert _CRASH_RECORD.search(crash), (
            name + ": the owning catch records the crash somewhere other than the scenario list, so a run that threw"
            " after its legs passed would still serialise status=passed - the shape round 7 found in edit-replace"
        )


def test_those_two_orders_are_the_kind_of_claim_a_mutation_can_break() -> None:
    """The assertions above compare indices, and a comparison that cannot flip proves nothing.

    Each planted mutation moves exactly one line of the real teardown to the other side of its pair and must break the
    claim about that pair and no other. This is how the census falsifies its own sets: the gate is tested against the
    defect it exists to catch, not only against the tree it currently reads.
    """
    name = HS007_CONVERTED[0]
    source = _hs007_source(name)
    cut = source.rindex("} finally {")
    head, teardown = source[:cut], source[cut:]
    stop_line = "    if (witness?.stop) await witness.stop();" + chr(10)
    stamp_line = "    stampWitnessReport(report, scenarios);" + chr(10)
    assert stop_line in teardown and stamp_line in teardown, "the harness shape moved away from the assertions above"
    late_release = teardown.replace(stop_line, "", 1) + stop_line
    unstamped = teardown.replace(stamp_line, "", 1) + stamp_line
    for label, mutated, breaks_release, breaks_stamp in (
        ("release", late_release, True, False),
        ("stamp", unstamped, False, True),
    ):
        tail = _hs007_teardown(head + mutated)
        assert tail.count("witness.stop()") == 1 and tail.count("stampWitnessReport(") == 1, (
            label + ": the mutation duplicated a line instead of moving it"
        )
        release_flipped = tail.index("witness.stop()") > tail.index("stampWitnessReport(")
        stamp_flipped = tail.index("stampWitnessReport(") > tail.index("writeFileSync(")
        assert release_flipped is breaks_release and stamp_flipped is breaks_stamp, (
            "moving the %s line did not break exactly the order the gate asserts about it, so that assertion is"
            " vacuous on this tree" % label
        )


def test_the_crash_claim_breaks_when_the_recording_line_is_removed() -> None:
    """The catch slice above is worth nothing if the shape it accepts is not the shape HS-007 had to create.

    The mutation deletes the scenario-list line from the owning catch and keeps the rest, which is exactly the
    pre-HS-007 harness: the fatal was captured onto `report.fatal`, so the artifact described the crash, while the
    list the stamp scores stayed clean and the run serialised status=passed over a dead process.
    """
    for name in HS007_CONVERTED + HS011_CONVERTED:
        crash = _hs007_crash_catch(_hs007_source(name))
        kept = [ln for ln in crash.splitlines() if not _CRASH_RECORD.search(ln)]
        assert len(crash.splitlines()) - len(kept) == 1, (
            name + ": the owning catch reaches the scenario list through %d lines, so deleting one does not model the"
            " defect the assertion above exists to catch" % (len(crash.splitlines()) - len(kept))
        )
        assert re.search(r"report\.fatal\s*=", chr(10).join(kept)), (
            name + ": without the recording line the crash stops being captured at all, so the mutation tests a"
            " different shape than the one HS-007 refused"
        )
        assert not _CRASH_RECORD.search(chr(10).join(kept)), (
            name + ": a fragment of the deleted call still matches on its own line, so the search above can be"
            " satisfied by an artefact of the formatting rather than by a real record"
        )


def _hs011_source(name: str) -> str:
    """HS-011's pair, read the way HS-007's helper reads its files.

    The carriage returns come off because the ordering below compares literal lines, and a worktree under
    `core.autocrlf=true` hands these harnesses back CRLF.
    """
    return chr(10).join((E2E_DIR / ("%s.mjs" % name)).read_bytes().decode("utf-8").splitlines())


def _hs011_module_tail(source: str) -> str:
    """The module-level `main().catch` - the clause that owns a fatal raised before the teardown opens."""
    return source[source.index("main().catch(") :]


# The teardown window is sliced from `} finally {` to end-of-file, which also covers the module-level catch and the
# evidence copy written below the judged one, so the comparisons use the longest spelling of each line - the one that
# occurs exactly once in that window. A bare `witness.stop()` matches the module release too (which is the line
# HS-011 added on purpose), `finalCleanup(page)` matches its own definition, and a bare `writeFileSync(` matches the
# `docs/workspace/evidence` copy. Comparing a token the tail uses twice would score the wrong pair of lines.
_HS011_CLEANUP = "const cleanup = await finalCleanup(page)"
_HS011_RELEASE = "witness.stop();"
_HS011_STAMP = "stampWitnessReport(report, scenarios);"
_HS011_WRITE = 'writeFileSync(join(outDir,'


def _hs011_window(source: str) -> str:
    """The teardown slice, run to end-of-file so a mutant moved past the write is still inside what is compared."""
    return source[source.rindex("} finally {") :]


def test_hs011_pair_boots_before_the_health_check_and_releases_before_the_verdict() -> None:
    """HS-011's own conversions, asserted as a shape rather than as a diff somebody has to eyeball.

    Both files resolved their target as `process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4198"` and stamped no
    `status`, so they sat in two pins at once: a CI dispatch booted Chrome, polled a port nobody had opened and
    died before scenario one, while a local run produced an artifact the verdict step refused with
    `[status_absent]`. The order asserted below is what turns a walk into a witness - the boot before the browser
    and before the health check, the cleanup before the release (those DELETE calls are the witness talking to the
    preview it booted), the release before the stamp, the stamp before the bytes.
    """
    for name in HS011_CONVERTED:
        source = _hs011_source(name)
        assert unbootable([(name, source)]) == [], (
            name + ": the boot census still counts this harness as opening no server"
        )
        assert unwitnessable([(name, source)]) == [], (
            name + ": the report does not land in the directory the CI verdict step reads"
        )
        assert _BOOT_IMPORT.search(source), name + ": the shared boot import this unit added is gone"
        assert not _DIRECT_BOOT.search(source), name + ": the direct route survives, so the boot census counts it twice"
        defaults = [ln for ln in source.splitlines() if "baseUrl = process.env.CUBI_PREVIEW_URL" in ln]
        assert defaults and not any("http" in ln for ln in defaults), (
            name + ": a localhost default is back, which is the line that made a CI run boot Chrome against a"
            " closed port"
        )
        boot = source.index("witness = await ensurePreview(baseUrl, log);")
        assert boot < source.index("launchChrome("), name + ": the browser starts before any preview exists"
        assert boot < source.index("waitForHttp(`${baseUrl}/preview/health`"), (
            name + ": the health check runs against a baseUrl no boot has established"
        )
        assert "baseUrl = witness.baseUrl;" in source, (
            name + ": the walk still addresses the environment default instead of the runtime it booted"
        )
        window = _hs011_window(source)
        for token in (_HS011_CLEANUP, _HS011_RELEASE, _HS011_STAMP, _HS011_WRITE):
            assert window.count(token) == 1, "%s: %r is not unique in the teardown window this test compares" % (name, token)
        assert window.index(_HS011_CLEANUP) < window.index(_HS011_RELEASE), (
            name + ": the preview is stopped while the cleanup DELETEs still need it, so the teardown talks to a"
            " server that is already gone"
        )
        assert window.index(_HS011_RELEASE) < window.index(_HS011_STAMP), (
            name + ": a write that throws between the stamp and the release leaves the runner holding the port it"
            " booted - the ordering line 5's guard pins six harnesses for and refuses a seventh"
        )
        assert window.index(_HS011_STAMP) < window.index(_HS011_WRITE), (
            name + ": the bytes on disk are taken before the verdict is stamped in, which is what the verdict step"
            " read as status_absent on both of these files"
        )
        crash = _hs007_crash_catch(source)
        assert _CRASH_RECORD.search(crash), (
            name + ": a fatal raised outside the recorded legs never reaches the scenario list the stamp scores,"
            " so the artifact of a crashed run serialises status=passed - the round-7 shape HS-007 booked for"
            " edit-replace-v26"
        )
        assert "witness?.stop" in _hs011_module_tail(source), (
            name + ": a boot that throws, or a Chrome that will not start, leaves the runner holding a booted"
            " preview because no module-level clause releases it"
        )


def test_hs011_orders_break_on_the_mutations_they_describe() -> None:
    """Three index comparisons above; each has to be able to flip, or it certifies nothing.

    Every mutant moves exactly one real teardown line past its pair and must break the claim about that pair and no
    other. The cleanup mutant is the one nobody would notice by reading: the report stays complete, the stamp stays
    in place, and the teardown silently addresses a server that has already stopped.
    """
    name = HS011_CONVERTED[0]
    source = _hs011_source(name)
    cut = source.rindex("} finally {")
    head, teardown = source[:cut], source[cut:]
    cleanup_line = "    const cleanup = await finalCleanup(page).catch((error) => ({ error: String(error) }));" + chr(10)
    stop_line = "    if (witness?.stop) await witness.stop();" + chr(10)
    stamp_line = "    " + _HS011_STAMP + chr(10)
    for label, line in (("cleanup", cleanup_line), ("release", stop_line), ("stamp", stamp_line)):
        assert line in teardown, "%s: the harness shape moved away from the assertions above" % label
    clean = _hs011_window(source)
    assert (
        clean.index(_HS011_CLEANUP)
        < clean.index(_HS011_RELEASE)
        < clean.index(_HS011_STAMP)
        < clean.index(_HS011_WRITE)
    ), "the unmutated teardown already breaks the order, so this pair is not the shape HS-011 shipped"
    for label, mutated, pair in (
        ("release", teardown.replace(stop_line, "", 1) + stop_line, (_HS011_RELEASE, _HS011_STAMP)),
        ("stamp", teardown.replace(stamp_line, "", 1) + stamp_line, (_HS011_STAMP, _HS011_WRITE)),
        ("cleanup", teardown.replace(cleanup_line, "", 1) + cleanup_line, (_HS011_CLEANUP, _HS011_RELEASE)),
    ):
        window = _hs011_window(head + mutated)
        for token in pair:
            assert window.count(token) == 1, "%s: the mutation duplicated %r instead of moving it" % (label, token)
        assert window.index(pair[0]) > window.index(pair[1]), (
            "moving the %s line did not break exactly the order the gate asserts about it, so that assertion is"
            " vacuous on this tree" % label
        )
    module_line = "  if (witness?.stop) await witness.stop().catch(() => {});" + chr(10)
    no_module_release = source.replace(module_line, "", 1)
    assert no_module_release != source, "the module-level release line this control deletes is not the shape above"
    assert "witness?.stop" not in _hs011_module_tail(no_module_release), (
        "deleting the module-level release left another stop in that clause, so the claim above is not about the"
        " line this unit added"
    )


def test_a_harness_that_neither_boots_nor_imports_the_boot_is_reported() -> None:
    """Negative control: the shape HS-003 booked must be catchable from source, with no CI run spent to learn it."""
    planted = 'const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4309";\n'
    assert unbootable([("some-new-harness-v26", planted)]) == ["some-new-harness-v26"]


def test_either_boot_route_counts_as_a_boot() -> None:
    """Precision control: a harness with either real route is bootable, and only the one with neither is named.

    Written the other way round at first - the direct route was listed as unbootable - and the assertion caught it,
    which is the reason this control exists separately from the negative one above.
    """
    shared = 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";\n'
    direct = 'import { startManagedRuntime } from "./preview-e2e.mjs";\n'
    assert unbootable([("alpha-v26", shared), ("beta-v26", direct), ("gamma-v26", "")]) == ["gamma-v26"]


def test_the_two_boot_routes_the_census_counts_still_exist() -> None:
    """The pin is a claim about two modules. If either stops exporting what it names, the census counts a ghost."""
    boot = (E2E_DIR / "witness-boot.mjs").read_bytes().decode("utf-8", "replace")
    legacy = (E2E_DIR / "preview-e2e.mjs").read_bytes().decode("utf-8", "replace")
    for token in ("export async function ensurePreview", "export function stampWitnessReport"):
        assert token in boot, "witness-boot.mjs no longer has %s, so this gate's criterion needs re-deriving" % token
    assert "export function startManagedRuntime" in legacy or "startManagedRuntime," in legacy, (
        "preview-e2e.mjs no longer exports startManagedRuntime, so 21 harnesses would be miscounted as bootable"
    )


HS012_CONVERTED = ("portfolio-v26", "print-letters-v26", "publish-layouts-v26")

# Same slicing rule as HS-011: the window runs from the last `} finally {` to end-of-file, so it also covers the
# module-level catch. `witness.stop();` is spelled with its semicolon because the module release is
# `witness.stop().catch(() => {})`, and `writeReport();` is the call rather than the `writeFileSync(` it wraps
# because these three define `writeReport` above the teardown, outside the window.
_HS012_RELEASE = "witness.stop();"
_HS012_STAMP = "stampWitnessReport(report, scenarios);"
_HS012_WRITE = "writeReport();"


def _hs012_window(source: str) -> str:
    return source[source.rindex("} finally {") :]


def test_hs012_trio_boots_before_the_health_check_and_stamps_before_the_bytes() -> None:
    """HS-012's three conversions, as a shape rather than as a diff somebody has to eyeball.

    All three resolved `process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4216"` and stamped no `status`, so they sat
    in the unbootable pin and the unregistered one at once: a CI dispatch launched Chrome at a port nobody had
    opened, and a green local walk still serialised an artifact the verdict step refused with `[status_absent]`.
    The order below is what turns a walk into a witness - the boot before the browser and before the health check,
    the release before the stamp, the stamp before the bytes.
    """
    for name in HS012_CONVERTED:
        source = _hs011_source(name)
        assert unbootable([(name, source)]) == [], (
            name + ": the boot census still counts this harness as opening no server"
        )
        assert unwitnessable([(name, source)]) == [], (
            name + ": the report does not land in the directory the CI verdict step reads"
        )
        assert _BOOT_IMPORT.search(source), name + ": the shared boot import this unit added is gone"
        assert not _DIRECT_BOOT.search(source), name + ": the direct route survives, so the boot census counts it twice"
        defaults = [ln for ln in source.splitlines() if "baseUrl = process.env.CUBI_PREVIEW_URL" in ln]
        assert defaults and not any("http" in ln for ln in defaults), (
            name + ": a localhost default is back, which is the line that made a CI run boot Chrome against a"
            " closed port"
        )
        boot = source.index("witness = await ensurePreview(baseUrl, log);")
        assert boot < source.index("launchChrome("), name + ": the browser starts before any preview exists"
        assert boot < source.index("waitForHttp(`${baseUrl}/preview/health`"), (
            name + ": the health check runs against a baseUrl no boot has established"
        )
        assert "baseUrl = witness.baseUrl;" in source, (
            name + ": the walk still addresses the environment default instead of the runtime it booted"
        )
        window = _hs012_window(source)
        for token in (_HS012_RELEASE, _HS012_STAMP, _HS012_WRITE):
            assert window.count(token) == 1, "%s: %r is not unique in the teardown window this test compares" % (name, token)
        assert window.index(_HS012_RELEASE) < window.index(_HS012_STAMP), (
            name + ": a write that throws between the stamp and the release leaves the runner holding the port it"
            " booted - the ordering apps/web/e2e/witness-boot.test.mjs pins six harnesses for and refuses a seventh"
        )
        assert window.index(_HS012_STAMP) < window.index(_HS012_WRITE), (
            name + ": the bytes on disk are taken before the verdict is stamped in, which is what the verdict step"
            " reads as status_absent"
        )
        assert source.count("await chrome.stop()") == 1, (
            name + ": Chrome is stopped on more than one path again, which is the pair of tails this unit folded into"
            " the single finally the assertions above are made against"
        )
        crash = _hs007_crash_catch(source)
        assert _CRASH_RECORD.search(crash), (
            name + ": a fatal raised outside the recorded legs never reaches the scenario list the stamp scores,"
            " so the artifact of a crashed run serialises status=passed"
        )
        assert "witness?.stop" in _hs011_module_tail(source), (
            name + ": a boot that throws, or a Chrome that will not start, leaves the runner holding a booted"
            " preview because no module-level clause releases it"
        )


def test_hs012_orders_break_on_the_mutations_they_describe() -> None:
    """Two index comparisons above; each has to be able to flip, or it certifies nothing.

    The release mutant is the one a reader would miss: the artifact stays complete and stamped, the walk stays green,
    and the runner simply keeps the port it booted. The stamp mutant is the defect these three were pinned for.
    """
    name = HS012_CONVERTED[0]
    source = _hs011_source(name)
    cut = source.rindex("} finally {")
    head, teardown = source[:cut], source[cut:]
    release_line = "    if (witness?.stop) await witness.stop();" + chr(10)
    stamp_line = "    " + _HS012_STAMP + chr(10)
    for label, line in (("release", release_line), ("stamp", stamp_line)):
        assert line in teardown, "%s: the harness shape moved away from the assertions above" % label
    clean = _hs012_window(source)
    assert (
        clean.index(_HS012_RELEASE) < clean.index(_HS012_STAMP) < clean.index(_HS012_WRITE)
    ), "the unmutated teardown already breaks the order, so this is not the shape HS-012 shipped"
    for label, mutated, pair in (
        ("release", teardown.replace(release_line, "", 1) + release_line, (_HS012_RELEASE, _HS012_STAMP)),
        ("stamp", teardown.replace(stamp_line, "", 1) + stamp_line, (_HS012_STAMP, _HS012_WRITE)),
    ):
        window = _hs012_window(head + mutated)
        for token in pair:
            assert window.count(token) == 1, "%s: the mutation duplicated %r instead of moving it" % (label, token)
        assert window.index(pair[0]) > window.index(pair[1]), (
            "moving the %s line did not break exactly the order the gate asserts about it, so that assertion is"
            " vacuous on this tree" % label
        )
    module_line = "  if (witness?.stop) await witness.stop().catch(() => {});" + chr(10)
    no_module_release = source.replace(module_line, "", 1)
    assert "witness?.stop" not in _hs011_module_tail(no_module_release), (
        "deleting the module release did not empty the tail the gate reads, so that assertion scores the finally"
    )
    assert "witness?.stop" in _hs012_window(no_module_release), (
        "the mutant also removed the release inside the teardown, so the pair above is not independent"
    )


HS013_CONVERTED = "remote-exchange-v26"

# `main()` in this harness has no try, so the ordered teardown lives in `witnessRun()`, the wrapper that awaits it.
# That is still one `} finally {`, and it is still the last one in the file, so the window is sliced the way
# HS-011 and HS-012 slice theirs: from that brace to end-of-file. The write token is `writeReports();` because this
# file names its serialiser in the plural and calls it from three places, only one of which is inside the window.
_HS013_RELEASE = "witness.stop();"
_HS013_STAMP = "stampWitnessReport(report, scenarios);"
_HS013_WRITE = "writeReports();"


def _hs013_window(source: str) -> str:
    return source[source.rindex("} finally {") :]


def test_hs013_remote_exchange_boots_before_the_health_check_and_stamps_before_the_bytes() -> None:
    """HS-013's conversion, asserted as a shape.

    `remote-exchange-v26` sat in the unbootable pin and the unregistered one at once, and it carried a third defect
    the trio above did not: no try around its walk at all. So the release, the stamp and the write had to move to a
    block that did not exist before this unit, and the assertions below are about that block - a CI dispatch used to
    launch Chrome against port 4377, poll `/preview/health` into nothing, and leave the runner holding a booted
    runtime that only main's success tail knew how to stop.
    """
    source = _hs011_source(HS013_CONVERTED)
    assert unbootable([(HS013_CONVERTED, source)]) == [], "the boot census still counts this harness as opening no server"
    assert unwitnessable([(HS013_CONVERTED, source)]) == [], (
        HS013_CONVERTED + ": the report does not land in the directory the CI verdict step reads"
    )
    assert _BOOT_IMPORT.search(source), "the shared boot import this unit added is gone"
    assert not _DIRECT_BOOT.search(source), "the direct route survives, so the boot census counts it twice"
    defaults = [ln for ln in source.splitlines() if "baseUrl = process.env.CUBI_PREVIEW_URL" in ln]
    assert defaults and not any("http" in ln for ln in defaults), (
        "a localhost default is back, which is the line that made a CI run boot Chrome against a closed port"
    )
    boot = source.index("witness = await ensurePreview(baseUrl, log);")
    assert boot < source.index("launchChrome("), "the browser starts before any preview exists"
    assert boot < source.index("waitForHttp(`${baseUrl}/preview/health`"), (
        "the health check runs against a baseUrl no boot has established"
    )
    assert "baseUrl = witness.baseUrl;" in source, "the walk still addresses the environment default it resolved"
    # This harness fills `url: baseUrl` in its module-scope report literal, which on the boot path is the empty
    # string. An artifact whose url is "" cannot be reproduced by the reader, so the adoption has to reach it too.
    assert "report.url = baseUrl;" in source[source.index("async function main(") :], (
        "the address the runtime returned never reaches the artifact, which still names the empty default"
    )
    window = _hs013_window(source)
    for token in (_HS013_RELEASE, _HS013_STAMP, _HS013_WRITE):
        assert window.count(token) == 1, "%r is not unique in the teardown window this test compares" % token
    assert window.index(_HS013_RELEASE) < window.index(_HS013_STAMP), (
        "a write that throws between the stamp and the release leaves the runner holding the port it booted - the"
        " ordering apps/web/e2e/witness-boot.test.mjs pins six harnesses for and refuses a seventh"
    )
    assert window.index(_HS013_STAMP) < window.index(_HS013_WRITE), (
        "the bytes on disk are taken before the verdict is stamped in, which is what the verdict step reads as"
        " status_absent"
    )
    assert source.count("chrome.stop()") == 1, (
        "Chrome is stopped on more than one path again, which is the shape this unit folded into the wrapper"
    )
    crash = _hs007_crash_catch(source)
    assert _CRASH_RECORD.search(crash), (
        "a fatal raised outside the recorded legs never reaches the scenario list the stamp scores, so the artifact"
        " of a run that never finished serialises status=passed"
    )
    # The wrapper is this file's module-level release: nothing runs after the walk but `witnessRun()`, so a boot that
    # throws still passes through the finally that stops the runtime.
    assert "witness?.stop" in source[source.index("async function witnessRun(") :], (
        "no clause releases a boot that throws before main's own teardown opens"
    )
    assert source.count("writesCommittedEvidence") == 4, (
        "the gate that keeps a CI walk out of the dated committed evidence directory is no longer the one statement"
        " and three uses this unit shipped - and a frame written there is the defect HS-013's own local walk caught"
    )
    assert "if (!writesCommittedEvidence) return;" in source[source.index("function writeReports(") :], (
        "the committed evidence copy is written again, so a witness job overwrites the run its directory name dates"
    )


def test_hs013_teardown_order_breaks_on_the_mutations_it_describes() -> None:
    """Each index comparison above has to be able to flip, or it certifies nothing.

    The release mutant is the one a reader misses: the artifact stays complete and stamped and the runner simply
    keeps its port. The stamp mutant is the defect this harness was pinned for. The third mutant is the one this
    conversion existed to remove - a second stop site on the success tail - so the single-site count above is shown
    to be load-bearing rather than a description of how the file happens to read today.
    """
    source = _hs011_source(HS013_CONVERTED)
    cut = source.rindex("} finally {")
    head, teardown = source[:cut], source[cut:]
    release_line = "    if (witness?.stop) await witness.stop();" + chr(10)
    stamp_line = "    " + _HS013_STAMP + chr(10)
    for label, line in (("release", release_line), ("stamp", stamp_line)):
        assert line in teardown, "the harness shape moved away from the assertions above (%s)" % label
    clean = _hs013_window(source)
    assert (
        clean.index(_HS013_RELEASE) < clean.index(_HS013_STAMP) < clean.index(_HS013_WRITE)
    ), "the unmutated teardown already breaks the order, so this is not the shape HS-013 shipped"
    for label, mutated, pair in (
        ("release", teardown.replace(release_line, "", 1) + release_line, (_HS013_RELEASE, _HS013_STAMP)),
        ("stamp", teardown.replace(stamp_line, "", 1) + stamp_line, (_HS013_STAMP, _HS013_WRITE)),
    ):
        window = _hs013_window(head + mutated)
        for token in pair:
            assert window.count(token) == 1, "%s: the mutation duplicated %r instead of moving it" % (label, token)
        assert window.index(pair[0]) > window.index(pair[1]), (
            "moving the %s line did not break exactly the order the gate asserts about it, so that assertion is"
            " vacuous on this tree" % label
        )
    assert source.count("chrome.stop()") == 1, "the clean file does not have the one stop site this unit shipped"
    marker = "  console.log(JSON.stringify({ ...report, scenarios:"
    extra_stop = source.replace(marker, "  await harness.chrome.stop();" + chr(10) + marker, 1)
    assert extra_stop != source, "the success-tail stop this unit deleted is not the shape the assertion above reads"
    assert extra_stop.count("chrome.stop()") == 2, (
        "the mutant added no second stop site, so it says nothing about the count the gate asserts"
    )
    assert unbootable([(HS013_CONVERTED, extra_stop)]) == [], (
        "the mutant stops being a witness for some reason other than the stop site, so the control above is not"
        " isolating the claim it makes"
    )


# --- HS-013: the row-writing instrument's own control mode -------------------------------
#
# A witness unit is only as trustworthy as the tool that turns its artifact into a register row, and that tool has
# a control mode (CB53_SYNC_CONTROL=1) whose whole job is to refuse every falsification it ships - eight since
# HS-012, nine since HS-020 added the shadowed scenario id, ten since HS-022 added the shadowed scenario status and the mid-sentence `(fixed)` cause,
# fourteen since HS-025 guarded the verified side of that hold, nineteen since HS-027 composed HS-016's
# disclosure and let a red row book with the cause its witness measured, twenty since WT-002 moved a run's own death out of the scenario list and had to keep refusing the walk that never
# reached its teardown, and twenty-three since HS-028 measured the dispatch attribution and scoped the leg list to
# the rows this booking writes.
# HS-013 ran it over the CI artifact of `remote-exchange-v26` and got two different answers at once: stdout said
# `CONTROL PASS: all 8 planted falsifications were refused` and the process exited 1, because HS-012 raised the
# sentence from seven falsifications to eight and left the exit comparing to seven. Scoring the row then meant
# reading a message and ignoring a return code - the exact inversion this register exists to prevent, since a lane
# that trusts the exit would have aborted on a passing control and a lane that trusts the line would sail through a
# genuinely failing one.
#
# The instrument now counts its falsifications through one helper, so the two cannot disagree. Pinned
# behaviourally rather than textually: the fixture below is a scenario-bearing report the tool accepts, and the test
# runs the real node process, because the claim is about a process exit.
SYNC_TOOL = REPO / "docs" / "qa" / "tools" / "v26-help-parity-audit" / "scenario-register-row-sync.mjs"
SYNC_FIXTURE_HEAD = "1f5ce666c0990dd46b21e6e3370903c0823b8823"


def _sync_control(root: pathlib.Path, tool: pathlib.Path) -> subprocess.CompletedProcess:
    """Run the sync in control mode over a two-scenario fixture artifact it can call clean.

    The run id is `1` because control mode never writes a row - it exits inside its own block, above every code
    path that touches the register - so the number is an argument shape, not a claim about an Actions run.
    """
    artifacts = root / "artifacts" / HS013_CONVERTED
    artifacts.mkdir(parents=True)
    (artifacts / "report.json").write_text(
        json.dumps(
            {
                "scenarios": [{"id": "S1", "status": "pass"}, {"id": "S2", "status": "pass"}],
                "status": "passed",
                "passed": 2,
                "failed": 0,
                "gitHead": SYNC_FIXTURE_HEAD,
                "testedCodeSha": SYNC_FIXTURE_HEAD,
            }
        ),
        encoding="utf-8",
    )
    return subprocess.run(
        ["node", str(tool), "--artifacts=%s" % (root / "artifacts"), "--register=%s" % REGISTER,
         "--head=%s" % SYNC_FIXTURE_HEAD, "--run=1", "--only=%s" % HS013_CONVERTED],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(REPO),
        env={**os.environ, "CB53_SYNC_CONTROL": "1"},
    )


def test_hs013_sync_control_exit_agrees_with_its_control_pass_line() -> None:
    if shutil.which("node") is None:
        pytest.skip("the register sync is a node instrument")
    with tempfile.TemporaryDirectory() as tmp:
        done = _sync_control(pathlib.Path(tmp), SYNC_TOOL)
    lines = [l for l in done.stdout.splitlines() if l.startswith("CONTROL ")]
    verdicts = [l for l in lines if not l.startswith(("CONTROL PASS", "CONTROL FAIL"))]
    assert done.returncode == 0, "control mode exited %d on a clean fixture:\n%s" % (done.returncode, done.stdout[-700:])
    assert len(verdicts) >= 26, (
        "the control printed only %d falsification verdicts, so a passing run would not have measured the twenty-six"
        " this instrument ships: %s" % (len(verdicts), " | ".join(verdicts))
    )
    closing = [l for l in lines if l.startswith(("CONTROL PASS", "CONTROL FAIL"))]
    assert len(closing) == 1 and closing[0].startswith("CONTROL PASS: all "), (
        "the control closed with %s while exiting 0, so its message and its status are already telling different"
        " stories: %s" % (closing or "nothing", done.stdout[-500:])
    )
    claimed = int(closing[0].split("CONTROL PASS: all ")[1].split(" planted")[0])
    assert claimed == len(verdicts), (
        "the control says it refused %d falsifications but printed %d verdicts, which is how a count moves in one"
        " of the two places and stays put in the other" % (claimed, len(verdicts))
    )


def test_hs013_sync_control_guard_breaks_on_the_drift_it_describes() -> None:
    """Both ways the totals can separate have to end non-zero, or the pin above certifies nothing.

    The first mutant is the shipped defect itself: an exit comparing to one less than the sentence printed. The
    second removes a falsification, which leaves the message and the exit agreeing on twenty-five of twenty-six - above the
    count-only guard, below the floor, and the reason the helper keeps both.
    """
    if shutil.which("node") is None:
        pytest.skip("the register sync is a node instrument")
    source = SYNC_TOOL.read_text(encoding="utf-8")
    assert "const complete = planted >= 26 && caught === planted;" in source, (
        "the control no longer closes on the one comparison this unit shipped, so the mutants below edit nothing"
    )
    mutants = [
        ("exit below the sentence", "const complete = planted >= 26 && caught === planted;",
         "const complete = planted >= 26 && caught === planted - 1;"),
        ("a lost falsification", '  control("truncated_row", short);', ""),
    ]
    for label, old, new in mutants:
        assert source.count(old) == 1, "%s: the anchor is no longer unique in the instrument" % label
        mutated = source.replace(old, new, 1)
        assert mutated != source
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            # WT-003 made the sync import the witness boot by a path relative to its own file, so a mutant written to
            # scratch aborts at that import and never reaches a falsification - which reads as the exit the mutant is
            # supposed to produce. The mutant has to sit beside the shipped tool, the way HS-025's does.
            tool = SYNC_TOOL.parent / "sync-mutant-hs013.mjs"
            tool.write_text(mutated, encoding="utf-8")
            try:
                done = _sync_control(root, tool)
            finally:
                tool.unlink(missing_ok=True)
        closing = [l for l in done.stdout.splitlines() if l.startswith(("CONTROL PASS", "CONTROL FAIL"))]
        assert done.returncode != 0, (
            "%s left the control exiting 0, so the instrument can again print one thing and sign for another" % label
        )
        assert closing and closing[0].startswith("CONTROL FAIL"), (
            "%s ended with %s while exiting %d, so a reader of stdout and a reader of the status still get"
            " different answers: %s" % (label, closing or "no closing line", done.returncode, done.stdout[-400:])
        )
        verdicts = [l for l in done.stdout.splitlines() if l.startswith("CONTROL ")
                    and not l.startswith(("CONTROL PASS", "CONTROL FAIL"))]
        expected = 26 if label == "exit below the sentence" else 25
        assert len(verdicts) == expected, (
            "%s was meant to leave %d falsification verdicts on stdout and printed %d, so it no longer isolates the"
            " claim it makes: %s" % (label, expected, len(verdicts), " | ".join(verdicts))
        )


# --- HS-014: the trio that shared a shape, two evidence leaks, and one stale VERIFIED claim -------------
#
# All three files resolved a literal localhost preview address, polled `/preview/health` as the first statement of
# `main()` (so nothing had booted anything), built their `report` literal *inside* main, and finished with a
# module-level `main().catch` that wrote stderr and exited without a verdict. Worse than HS-013's case: each pins a
# default `CUBI_EVIDENCE_DATE` naming a directory that is committed to this repository, and each writes its frames
# and its JSON into it - an unconverted CI witness would have overwritten the archived evidence its own register row
# cites (7, 103 and 12 tracked files respectively). `writesCommittedEvidence` now gates the mkdir, the frame copy and
# the committed JSON copy in every one of them.
HS014_CONVERTED = ("activity-udf-values-v26", "external-applications-v26", "formula-columns-v26")
_HS014_RELEASE = "if (witness?.stop) await witness.stop();"
_HS014_STAMP = "stampWitnessReport(report, scenarios);"
_HS014_WRITE = "writeArtifacts();"


def _hs014_window(source: str) -> str:
    """The wrapper's own teardown: everything from the file's last `} finally {`."""
    return source[source.rindex("} finally {") :]


def test_hs014_trio_boots_before_the_health_check_and_gates_the_committed_copy() -> None:
    for name in HS014_CONVERTED:
        source = _hs011_source(name)
        assert _BOOT_IMPORT.search(source), name + ": the shared boot import this unit added is gone"
        defaults = [ln for ln in source.splitlines() if "baseUrl = process.env.CUBI_PREVIEW_URL" in ln]
        assert defaults and not any("http" in ln for ln in defaults), (
            name + ": the preview target carries a default address again, which is the line that made a CI run poll"
            " a port nothing was listening on"
        )
        assert "let witness = null;" in source, name + ": the witness handle the teardown releases is gone"
        assert source.count("writesCommittedEvidence") == 4, (
            name + ": the gate that keeps a CI walk out of the dated committed evidence directory is no longer the"
            " declaration, the mkdir, the frame copy and the JSON copy this unit shipped"
        )
        assert source.count("join(evidenceDir") == 2, (
            name + ": the harness reaches into the committed evidence directory %d times, and the gate above cannot"
            " cover a writer this test never counted" % source.count("join(evidenceDir")
        )
        assert "if (writesCommittedEvidence) mkdirSync(evidenceDir, { recursive: true });" in source, (
            name + ": the mkdir is unguarded again, so a CI run recreates a dated directory it must not touch"
        )
        assert "process.exit(" not in source, (
            name + ": a hard exit came back, and it can cut the teardown that stamps the artifact"
        )
        boot = source.index("witness = await ensurePreview(baseUrl, log);")
        health = source.index("const health = await waitForHttp(")
        assert boot < health, name + ": the health poll runs before anything boots a preview"
        assert "baseUrl = witness.baseUrl;" in source, name + ": the walk still reads its own literal target"
        assert "let report = null;" in source, (
            name + ": the report left module scope, so the wrapper cannot serialise the run that threw before main's"
            " try - which is the whole reason this unit is a wrapper and not an indent"
        )
        assert "  report = {" in source, name + ": the report literal is declared again instead of assigned"
        window = _hs014_window(source)
        for token in (_HS014_RELEASE, _HS014_STAMP, _HS014_WRITE):
            assert window.count(token) == 1, "%s: %r is not the single call the teardown makes" % (name, token)
        assert window.index(_HS014_RELEASE) < window.index(_HS014_STAMP) < window.index(_HS014_WRITE), (
            name + ": the teardown serialises before it releases, or stamps after it writes"
        )


def test_hs014_trio_teardown_order_breaks_on_the_mutation_it_describes() -> None:
    """Each order claim above has to be able to flip, and the committed-copy gate has to be load-bearing.

    The third mutant is HS-013's lesson: delete the gate on the JSON copy and the harness becomes something the
    verdict step can no longer certify without repainting dated evidence, so the unit proves the count it pins by
    breaking it once per file.
    """
    for name in HS014_CONVERTED:
        source = _hs011_source(name)
        cut = source.rindex("} finally {")
        head, teardown = source[:cut], source[cut:]
        release_line = "    " + _HS014_RELEASE + chr(10)
        stamp_line = "      " + _HS014_STAMP + chr(10)
        for label, line in (("release", release_line), ("stamp", stamp_line)):
            assert line in teardown, "%s: the teardown shape moved away from the assertions above (%s)" % (label, name)
        clean = _hs014_window(source)
        assert (
            clean.index(_HS014_RELEASE) < clean.index(_HS014_STAMP) < clean.index(_HS014_WRITE)
        ), name + ": the unmutated teardown already breaks the order, so this is not the shape HS-014 shipped"
        for label, mutated, pair in (
            ("release", teardown.replace(release_line, "", 1) + release_line, (_HS014_RELEASE, _HS014_STAMP)),
            ("stamp", teardown.replace(stamp_line, "", 1) + stamp_line, (_HS014_STAMP, _HS014_WRITE)),
        ):
            window = _hs014_window(head + mutated)
            for token in pair:
                assert window.count(token) == 1, "%s: the %s mutation duplicated %r" % (name, label, token)
            assert window.index(pair[0]) > window.index(pair[1]), (
                "moving the %s line in %s did not break exactly the order the gate asserts about it, so that"
                " assertion is vacuous on this tree" % (label, name)
            )
        ungated = source.replace(
            "  if (writesCommittedEvidence) {\n    writeFileSync(join(evidenceDir",
            "  {\n    writeFileSync(join(evidenceDir",
            1,
        )
        assert ungated != source, name + ": the committed JSON copy is not behind the gate this test counts"
        assert ungated.count("writesCommittedEvidence") == 3, (
            name + ": removing the gate did not leave three uses, so the count above is not the one that keeps a CI"
            " witness out of dated evidence"
        )
        assert unbootable([(name, ungated)]) == [], (
            name + ": dropping the committed-copy gate also made the harness unbootable, so the count above is"
            " entangled with the boot claim instead of standing on its own"
        )


# HS-014b put the Ch.14 entitlement precondition of the Tools dictionary walk inside the walk. What came before
# it granted the persona from an archived python driver outside apps/web/e2e (evidence dir
# line3-tools003-external-applications-2026-12-15/tools003-served-witness.py) while the .mjs header claimed the
# harness itself made the store call, and CI's line-5 leg spent matrix row 113 on that gap: run 51328485595,
# scenario 02 -> 403 EXTERNAL_APPLICATION_PRIVILEGE_DENIED. A green leg only proves the box was open, so the six
# claims below are the shape that keeps it open for the right reason.
HS014B_HARNESS = "external-applications-v26"


def _hs014b_problems(source: str) -> list[str]:
    """HS-014b's six shape claims, returned as the list of things that are wrong.

    A list rather than a run of asserts so the mutation test can break one claim, show that exactly its own
    entries flip, and leave the rest holding - the argument HS-014 made about teardown order.
    """
    problems: list[str] = []

    # 1. the grant goes through the product's store, and never through SQL this file wrote itself.
    if "from construction_pm.security_profiles import SecurityProfileStore" not in source:
        problems.append("store-import")
    if source.count("store.assign_profile(") != 1:
        problems.append("store-call")
    if "INSERT INTO user_security_profiles" in source:
        problems.append("raw-sql")
    if "from construction_pm.preview.storage import PREVIEW_TENANT_ID" not in source:
        problems.append("tenant-import")

    # 2. the persona is the id the served surface speaks for, read back rather than spelled out.
    if 'const persona = before.body?.user_id ?? "";' not in source:
        problems.append("persona-from-service")
    if 'user_id: "preview-admin"' in source or "users/preview-admin" in source:
        problems.append("persona-hardcoded")

    # 3. three rows, in the two project_id shapes the two gates each demand.
    if source.count('{ user_id: persona, scope: "') != 3:
        problems.append("row-count")
    if source.count('{ user_id: persona, scope: "global", project_id: ""') != 1:
        problems.append("global-row")
    if source.count('{ user_id: persona, scope: "project", project_id: PROJECT') != 1:
        problems.append("project-named-row")
    if source.count('{ user_id: persona, scope: "project", project_id: ""') != 1:
        problems.append("project-eps-row")

    # 4. the served route it stands in for is proved in the same run, including the shape it refuses.
    if "servedRoute.projectEps.status === 409" not in source or '"PROFILE_SCOPE_MISMATCH"' not in source:
        problems.append("served-route-eps")
    if 'servedRoute.global.status === 200' not in source or 'servedRoute.projectNamed.status === 200' not in source:
        problems.append("served-route-proof")
    if "login_name: \"tools003.e2e.dir\"" not in source:
        problems.append("directory-account")

    # 5. an attached preview is a refusal, not a silently skipped grant.
    window = source[source.index("async function grantChapter14(") : source.index("let report = null;")]
    if window.count("HS014B_ENTITLEMENT_UNAVAILABLE") != 1:
        problems.append("attached-preview")
    if "witness?.runtime?.database" not in window:
        problems.append("database-handle")

    # 6. the walk keeps its own order: empty register and refusal, then the grant, then the writes.
    #    Written as counts and an elif chain rather than three .index() calls, because a mutant below removes the
    #    grant line outright, and a guard that raises ValueError on its own mutation reports nothing at all.
    grant_call = "report.entitlement = await grantChapter14(page);"
    if source.count(grant_call) != 1:
        problems.append("grant-called-once")
    elif source.count('await scenario("01"') != 1 or source.count('await scenario("02"') != 1:
        problems.append("order")
    elif not source.index('await scenario("01"') < source.index(grant_call) < source.index('await scenario("02"'):
        problems.append("order")
    if source.count('await scenario("') != 11:
        problems.append("scenario-count")
    if "assert(preGrant.every((row) => row.status === 403 && row.code === DENIED)" not in source:
        problems.append("pre-grant-refusal")
    if "leftBehind.length === 0 && leftBehindProject.length === 0" not in source:
        problems.append("refusal-stores-nothing")

    # 7. the row-set comparison that a re-render can lose is read from an awaited popup. Two boots of this file on
    #      2026-12-24 differed only here: one painted both surviving rows at scenario 09, one painted none.
    if 'openToolsMenuWithRows(page, 2, "menu after the guarded delete")' not in source:
        problems.append("menu-row-read-awaited")
    if source.count("async function openToolsMenuWithRows(") != 1:
        problems.append("menu-row-helper")

    return problems


def test_hs014b_entitlement_precondition_runs_inside_the_walk_through_the_product_store() -> None:
    problems = _hs014b_problems(_hs011_source(HS014B_HARNESS))
    assert not problems, (
        "the Tools walk's Ch.14 precondition left the shape HS-014b shipped (%s). Each name is a claim in"
        " _hs014b_problems: the store route rather than hand-written SQL, the persona read back from the served"
        " effective read, the three assignment rows whose two project_id shapes the two gates each insist on,"
        " the served PATCH proved on a directory account, the refusal to grant against an attached preview, and"
        " the order refusal-grant-writes that makes the artifact mean something." % ", ".join(problems)
    )


def test_hs014b_entitlement_precondition_breaks_on_the_mutation_it_describes() -> None:
    """Every claim above has to be able to fail, on its own, for the reason it names.

    The fourth mutant is the one that matters most: the archived driver wrote one assignment row per project shape
    by accident of what the built-in superuser profile made unnecessary. A walk that drops either row still boots,
    still signs in, and dies inside scenario 02 on a 403 whose code names the other gate - which is precisely how
    the CI leg lost row 113 the first time.
    """
    source = _hs011_source(HS014B_HARNESS)
    assert _hs014b_problems(source) == [], "the unmutated harness already fails HS-014b's own claims"

    eps_row = '    { user_id: persona, scope: "project", project_id: "", profile_id: profiles.project },\n'
    assert eps_row in source, "the EPS-level project row moved, so the mutation below proves nothing"
    named_row = '    { user_id: persona, scope: "project", project_id: PROJECT, profile_id: profiles.project },\n'
    assert named_row in source, "the named project row moved, so the mutation below proves nothing"

    store_line = '"        store.assign_profile(",\n'
    assert store_line in source, "the store call moved out of the assignment script"

    for label, mutated, expected in (
        ("dropped the EPS project row", source.replace(eps_row, "", 1), {"row-count", "project-eps-row"}),
        ("dropped the named project row", source.replace(named_row, "", 1), {"row-count", "project-named-row"}),
        (
            "wrote the row as SQL instead of through the store",
            source.replace(store_line, '"        c.execute(\'INSERT INTO user_security_profiles\')",\n', 1),
            {"store-call", "raw-sql"},
        ),
        (
            "lost the grant call that sits between the refusal and the writes",
            source.replace(
                '    report.entitlement = await grantChapter14(page);',
                '    const deferredGrant = grantChapter14;',
                1,
            ),
            {"grant-called-once"},
        ),
        (
            "read the deleted-row menu straight off one click",
            source.replace(
                'const state = await openToolsMenuWithRows(page, 2, "menu after the guarded delete");',
                "const state = await openToolsMenu(page);",
                1,
            ),
            {"menu-row-read-awaited"},
        ),
        (
            "stopped proving the served route refuses the EPS shape",
            source.replace("servedRoute.projectEps.status === 409", "servedRoute.projectEps.status === 200", 1),
            {"served-route-eps"},
        ),
        (
            "granted against an attached preview too",
            # The header names the code as prose, so the mutant has to hit the throw inside the function window.
            source.replace('"HS014B_ENTITLEMENT_UNAVAILABLE: the Ch.14 precondition', '"GRANTED_ANYWAY: the Ch.14 precondition', 1),
            {"attached-preview"},
        ),
    ):
        found = set(_hs014b_problems(mutated))
        assert found == expected, "%s: expected %s, the gate said %s" % (label, sorted(expected), sorted(found))


# --- HS-027 (row 101b): the ledger has to mean one thing per row -------------------------------
#
# Every claim this file refuses to score is a claim the ledger still has to keep honest about. The scenario
# triple is the column the acceptance matrix and `register-evidence-resolve.mjs` both read, so a row that
# writes `0+1-1` beside counters `1`/`0` does not merely look untidy: the next reader counts a failure that
# never happened, or a scenario that the artifact does not list. Seventeen VERIFIED rows sat in exactly that
# state until the WB-04 dispatches re-scored them - run 51858102549 for twelve of them (disclosed, because that
# batch's conclusion is its two red legs), run 51867366648 for the two legs the 51866060963 re-witness lost,
# run 51862043303 for `activity-wbs-collapse-v26` after its leg in the first batch was cancelled - and the reason
# none of them was
# ever caught is the paragraph in this file's own docstring that declined the rule.

def triple_problems(rows):
    """(line, spec, problem) for every ledger row whose scenario triple is not its own counters.

    Three shapes are refused, in the order a reader would want them named: a row that does not carry the
    header's columns (its cell indexes would be read from the wrong place), a triple that is not the
    `p+f-t` tally (the ledger's prose summary of an older booking is that shape), and a tally whose numbers
    disagree with the row's own `passed`/`failed` cells - either the pair or the total, because the sync
    derives the total from the same scenario list it derives the pair from.
    """
    problems = []
    for i, r in enumerate(rows, start=2):
        spec = r[0] if r else "(blank)"
        if len(r) != len(HEADER):
            problems.append((i, spec, "row carries %d columns, not %d" % (len(r), len(HEADER))))
            continue
        passed, failed, scenarios = r[2], r[3], r[4]
        found = re.match(r"^(\d+)\+(\d+)-(\d+)$", scenarios.strip())
        if not found:
            problems.append((i, spec, "scenario cell '%s' is not a p+f-t tally" % scenarios))
            continue
        p, f, t = (int(x) for x in found.groups())
        if (p, f) != (int(passed), int(failed)):
            problems.append((i, spec, "triple %s disagrees with counters %s/%s" % (scenarios, passed, failed)))
        elif t != p + f:
            problems.append((i, spec, "triple %s totals %d while its counters sum to %d" % (scenarios, t, p + f)))
    return problems


def test_every_row_scores_its_own_counters() -> None:
    _text, _specs, rows = read_register()
    problems = triple_problems(rows)
    assert not problems, (
        "%d row(s) state a scenario count that is not their own arithmetic: %s. The row-writing instrument"
        " derives all four numbers from one artifact, so a disagreement means the row was typed - which is"
        " the state seventeen rows sat in until runs 51858102549, 51862043303 and 51867366648 re-scored them."
        % (len(problems), problems[:6])
    )


def test_the_counter_rule_breaks_on_the_shapes_it_refuses() -> None:
    """The rule above has to be able to fail, on each shape, for the reason it names.

    The first two mutants plant a measured defect class: `calendars-v26` sat at counters 7/0 under a `7+1-8`
    triple and `activity-scope-v26` at 8/0 under `8+1-9` until the sync re-scored them from the WB-04 batch,
    so the phantom leg is recomputed from whatever the booked row states now rather than quoted from the retired
    cell. The third is the prose summary the census's own `partial` bucket still tolerates,
    the fourth moves a counter without moving the tally, and the fifth keeps the pair truthful while inflating
    the total - the shape a re-score that lost a scenario would leave behind.
    """
    _text, _specs, rows = read_register()
    assert triple_problems(rows) == [], "the unmutated ledger already disagrees with itself, so nothing below proves anything"

    def with_row(spec, cells):
        mutated = []
        hit = False
        for r in rows:
            if r[0] == spec:
                mutated.append(list(cells))
                hit = True
            else:
                mutated.append(r)
        assert hit, "the register no longer carries %s, so this mutant reads on nothing" % spec
        return mutated

    truthful = next(r for r in rows if r[0] == "calendars-v26")
    def phantom_leg(row):
        # The retired shape, recomputed from the row's own live counters: a tally that carries one more
        # failure, and one more scenario, than the cell beside it admits.
        p, f = int(row[2]), int(row[3])
        mutated = list(row)
        mutated[4] = "%d+%d-%d" % (p, f + 1, p + f + 1)
        return mutated

    drifted = phantom_leg(truthful)
    assert triple_problems(with_row("calendars-v26", drifted)) == [
        (next(i for i, r in enumerate(rows, start=2) if r[0] == "calendars-v26"), "calendars-v26",
         "triple %s disagrees with counters %s/%s" % (drifted[4], truthful[2], truthful[3]))
    ], "the phantom-leg shape this unit retired no longer reads as a disagreement"

    scope = next(r for r in rows if r[0] == "activity-scope-v26")
    assert triple_problems(with_row("activity-scope-v26", phantom_leg(scope))), "the second retired shape slipped through"

    prose = list(truthful)
    prose[4] = "7 scenarios, 7 pass / 0 fail"
    prose_found = triple_problems(with_row("calendars-v26", prose))
    assert len(prose_found) == 1 and "not a p+f-t tally" in prose_found[0][2], (
        "a prose summary books as a tally, so the sync's arithmetic claim is unguarded")

    counter = list(truthful)
    counter[2] = str(int(truthful[2]) + 1)
    assert triple_problems(with_row("calendars-v26", counter)), "a counter moved without its triple and nothing said so"

    total = list(truthful)
    total[4] = "%d+0-%d" % (int(truthful[2]), int(truthful[2]) + 2)
    inflated = triple_problems(with_row("calendars-v26", total))
    assert len(inflated) == 1 and "sum to" in inflated[0][2], (
        "a triple whose total outruns its counters still reads as consistent")

    narrow = triple_problems(with_row("calendars-v26", truthful[:len(HEADER) - 1]))
    assert len(narrow) == 1 and "columns" in narrow[0][2], "a row that lost a column is not reported as one"


# --- HS-028: a disclosure's dispatch attribution is read, not typed --------------------------------
#
# HS-016's sentence opened "This unit dispatched run <id>" - prose stating a dispatch the scoring unit may never
# have made. Unit #5 re-booking unit #4's batch 52623691329 (the one PR #2894 dispatched) would have claimed
# another unit's dispatch as its own, and the same sentence listed every PARTIAL row in the register citing that
# run as "the legs this same unit books", which booked unit #4's `field-chooser-v26` among unit #5's legs. Both
# halves now read measured inputs: `dispatchAttributionOf` names the register's prior citation of the run outside
# this booking, or the run's own record (its dispatch head and event), and `bookingRedLegs` is scoped to the rows
# this invocation writes. Three planted falsifications (HS-028's, above HS-027's five) hold both halves, and the
# control floor is twenty-two.

def test_hs028_disclosure_reads_its_attribution_and_scopes_its_legs() -> None:
    """The typed dispatch claim is gone from the instrument, and both measured readers are in it."""

    source = SYNC_TOOL.read_text(encoding="utf-8")
    # Comments may quote the retired wording - HS-028's own paragraph does, to say what was replaced - so the
    # judgement is taken over the code, with both comment forms stripped, rather than over the file as a whole.
    code = re.sub(r"/\*[\s\S]*?\*/", "", re.sub(r"^\s*//.*$", "", source, flags=re.M))
    assert "This unit dispatched run " not in code, (
        "the instrument composes a dispatch claim again, which is the prose HS-028 replaced with a measurement")
    for reader in ("function dispatchAttributionOf(", "function bookingRedLegs(", "function citingRowsOf("):
        assert reader in source, source.count(reader)
    for plant in ("dispatch_attribution_is_measured_not_typed", "prior_citation_names_the_dispatching_batch",
                  "red_leg_list_is_scoped_to_this_booking"):
        assert 'control("' + plant + '"' in source, plant
    # The sentence's two measured halves stay visible in the composed text: the attribution clause names its
    # source, and the leg clause names the booking rather than the unit, so a reader can tell whose legs they are.
    assert "dispatched by the batch that booked " in code, "the prior-citation attribution is no longer composed"
    assert "this booking writes PARTIAL" in code, "the leg clause no longer names the booking it is scoped to"
    assert "this same unit books" not in code, "the old, unit-scoped leg wording is back"
